#!/usr/bin/env python3
"""기록을 다룬다. session-start.py(시작글)와 handoff-check.py(검사)가 부른다.
  records.py start <머리글>   새 세션에 보여 줄 시작글 1/3(비교표·인계·사용자 말·기록 지도)을 만든다(9,000자 아래)
  records.py conds 2|3        시작글 2/3, 3/3: 조건과 실패를 글자 그대로(9,000자씩). session-conds.py 훅이 따로 부른다
  records.py conds a1|a2      같은 조건과 실패를 서브에이전트용 머리글로(SubagentStart 훅이 부른다)
  records.py check            쌓는 기록의 말머리, 거둔 줄, 사용자 말의 인용, 하던 일, 인계 길이, 10절 링크를 검사한다. 걸리면 이유를 한 줄씩 쓰고 exit 1
  records.py topic <주제>     그 주제의 기록을 줄 번호와 함께 모두 보여 준다. "미분류"면 종류나 주제가 없는 옛 기록
  records.py compare          앞 세션이 새로 쓴 인용·거둔 줄·긴 말을 원문과 나란히 모두 보여 준다(시작글에는 일부만 나온다)
왜 9,000자인가: Claude Code는 훅이 넣는 글이 10,000자를 넘으면 앞 2,000자만 보여 준다(공식 문서, 바꿀 수 없음).
한도는 훅 하나마다 따로다(공식 문서, 2026-12-04에 시험함). 그래서 조건과 실패는 훅 두 개로 나눠 보여 준다.
줄이지 않는 것: 비교표·승인·상태, 인계, 아직 반영 안 한 사용자 말, 기록 지도의 모든 주제, [조건]·[실패] 줄. 나머지는 자리가 남는 만큼 보여 주고 위치를 적는다.
줄 번호(L12)는 decisions.md의 줄 번호다. 더하기만 하는 파일이라 바뀌지 않는다.
  (거둠 L12)      [끝남]·[취소] 줄에서만. 그 줄은 시작글에서 빠진다. 조건·실패이거나 사용자가 정한 줄이면 그 뒤에 사용자가 한 말의 인용이 있어야 한다.
                  인용이 없으면 교대를 막고, 그 조건·실패는 시작글에 계속 나온다
  (다시 적음 L12) 말머리를 붙여 다시 적었다는 표시. (L12)나 "L12 참고"는 참고일 뿐 아무것도 바꾸지 않는다
말머리 없는 옛 기록은 decisions-index.tsv(줄 번호·종류·주제)로 주제를 붙인다. 원본은 고치지 않는다.
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib
import json, os, re, subprocess, sys, time, unicodedata
root = ROOT
mode, head, extra = (sys.argv[1:4] + ["", "", ""])[:3]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
LIMIT, HARD, MUST, HAND, HANDMAX, PAGES = 9000, 9500, 7500, 3500, 4500, 2
IDX = ".claude/state/decisions-index.tsv"
H, U, D = ".claude/handoff/인계.md", ".claude/handoff/사용자지시.md", ".claude/state/decisions.md"
nfc = lambda s: unicodedata.normalize("NFC", s)
size = lambda s: len(s.encode("utf-16-le", "surrogatepass")) // 2   # Claude Code가 세는 방식
def read(p):
    try:
        with open(os.path.join(root, p), encoding="utf-8", errors="replace") as f: return nfc(f.read())
    except (FileNotFoundError, IsADirectoryError): return None
def git(*a): return subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", *a], capture_output=True, text=True, errors="replace").stdout
def run(name):
    try: r = harness_lib.run_py(root, ".claude/scripts/" + name, timeout=20)
    except Exception as e: return f"({name} 실행 못 함: {type(e).__name__})"
    return (r.stdout + r.stderr).strip()
try: TOPICS = json.loads(read(".claude/harness.json") or "{}").get("topics") or []
except Exception: TOPICS = []
TOPICS = [nfc(str(x)).replace(" ", "") for x in TOPICS] or ["요구사항", "데이터", "화면", "서버", "권한", "환경", "외부도구", "진행"]

# --- 쌓는 기록 ---
dtext = read(D) or ""
dlines = dtext.splitlines()
first = next((i for i, x in enumerate(dlines) if re.match(r"^\|\s*:?-{3,}", x)), -1)
class Row: pass
rows = []
for i, x in enumerate(dlines, 1):
    if i <= first + 1 or not x.strip(): continue
    r = Row(); r.n, r.raw = i, x.strip()
    m = re.match(r"^\|\s*[^|]*?\s*\|\s*(.*?)\s*\|?\s*$", r.raw)
    r.table = bool(m); r.body = m.group(1) if m else r.raw
    k = re.match(r"\[(정함|조건|실패|끝남|취소)(?:\s*[:：][^\]]*)?\]\s*(?:\[([^\]]+)\])?", r.body)
    r.kind = r.own = k.group(1) if k else None
    t = k.group(2).replace(" ", "") if k and k.group(2) else None
    r.topic = r.ownt = t if t and len(t) <= 8 else None
    r.away, r.redo, r.see = set(), set(), set()
    for p in re.findall(r"\(([^()]*L\d+[^()]*)\)", r.body):
        where = r.away if re.match(r"\s*거둠\b", p) else r.redo if re.match(r"\s*다시 적음\b", p) or re.search(r"L?\d+\s*다시 적음\s*$", p) else r.see if re.fullmatch(r"[\sL\d,·~\-–]+", p) else None
        if where is None: continue
        for a, b in re.findall(r"L(\d+)(?:\s*[~\-–]\s*L?(\d+))?", p):
            a, b = int(a), int(b or a)
            where |= set(range(a, b + 1)) if a <= b <= a + 500 else {a}
    rows.append(r)
numbers = {r.n for r in rows}
byn = {r.n: r for r in rows}
# 말머리 없는 옛 기록에 색인의 종류와 주제를 붙인다(끝남·취소는 붙일 수 없다. 색인으로 기록을 숨기지 못하게)
def index(text):
    """색인을 {줄: (종류, 주제)}와 틀린 것 목록으로 읽는다."""
    got, wrong = {}, []
    for i, x in enumerate((text or "").splitlines(), 1):
        if not x.strip() or x.startswith("#"): continue
        v = [y.strip().replace(" ", "") for y in x.split("\t")]
        if len(v) != 3 or not v[0].lstrip("L").isdigit(): wrong.append(f"{i}번째 줄은 '줄번호<탭>종류<탭>주제' 모양이어야 합니다: {x[:40]}"); continue
        n = int(v[0].lstrip("L"))
        if n in got: wrong.append(f"L{n}을 두 번 적었습니다")
        elif v[1] not in ("정함", "조건", "실패", "모름"): wrong.append(f"L{n}의 종류 {v[1]}: 정함·조건·실패·모름만 됩니다(끝남·취소는 기록에 새 줄로 적으세요)")
        elif not 1 <= len(v[2]) <= 8: wrong.append(f"L{n}의 주제는 1~8자로 적으세요")
        else: got[n] = (v[1], v[2])
    return got, wrong
idx, idxbad = index(read(IDX))
for n, (a, b) in idx.items():
    q = byn.get(n)
    if q is None: idxbad.append(f"L{n}은 기록이 있는 줄이 아닙니다"); continue
    if q.own and q.ownt: idxbad.append(f"L{n}에는 이미 [{q.own}][{q.ownt}]가 있습니다. 색인에서 빼세요"); continue
    if q.own and (q.own in ("끝남", "취소") or a != q.own): idxbad.append(f"L{n}은 원본에 [{q.own}]이라고 적혀 있습니다. 색인의 종류를 같게 적거나 빼세요"); continue
    q.kind = q.own or (a if a != "모름" else None); q.topic = b if b != "모름" else None
# 색인에서 한 번이라도 조건·실패로 커밋한 줄은, 색인을 바꿔도 거두기 전까지 조건·실패로 본다
ever = {}
for x in git("log", "--first-parent", "--reverse", "-p", "--format=", "--", IDX).splitlines():
    m = re.match(r"^\+L?(\d+)\t(조건|실패)\t(.+)$", nfc(x))
    if m: ever[int(m.group(1))] = (m.group(2), m.group(3).strip())
for n, (a, b) in ever.items():
    q = byn.get(n)
    if q and not q.own and q.kind not in ("조건", "실패"): q.kind, q.topic = a, q.topic or b
ul = (read(U) or "").splitlines()
# --- 사용자 말의 인용: (사용자지시 37줄 "그 줄의 말 일부") ---
CITE = re.compile(r"사용자지시(?:\.md)?\s*((?:\d+\s*(?:줄)?\s*[,·~\-–]\s*)*\d+)\s*줄(?!\s*(?:까지|부터|이후))(?:\s*[\"“]([^\"”\n]+)[\"”])?((?:\s*[,·]\s*\d+\s*줄\s*[\"“][^\"”\n]+[\"”])*)")
squash = lambda s: re.sub(r"[\s>]+", "", nfc(s))
def said(n): return ul[n - 1][1:].strip() if 1 <= n <= len(ul) and ul[n - 1].startswith(">") else ""
def cites(s):
    """글에 든 인용을 [(줄 번호들, 조각)]로 뽑는다."""
    out = []
    for m in CITE.finditer(s):
        ns = []
        for a, b in re.findall(r"(\d+)\s*줄?\s*(?:[~\-–]\s*(\d+))?", m.group(1)):
            a, b = int(a), int(b or a); ns += list(range(a, b + 1)) if a <= b <= a + 300 else [a]
        out.append((ns, m.group(2)))
        out += [([int(a)], q) for a, q in re.findall(r"(\d+)\s*줄\s*[\"“]([^\"”\n]+)[\"”]", m.group(3))]
    return out
def cite_bad(s, where):
    out = []
    for ns, q in cites(s):
        name = "·".join(map(str, ns[:4])) + ("…" if len(ns) > 4 else "")
        lines_ = [said(n) for n in ns]
        if not any(lines_): out.append(f"사용자지시.md {name}줄에는 사용자의 말이 없습니다: {where}"); continue
        if not q: out.append(f'{where}: 사용자지시 {name}줄을 적을 때는 그 줄의 말 일부를 함께 적으세요. 예: (사용자지시 {ns[0]}줄 "{next(x for x in lines_ if x)[:12].replace(chr(34), "")}")'); continue
        f = squash(q)
        if not any(f in squash(x) for x in lines_ if x): out.append(f'사용자지시.md {name}줄에 "{q[:30]}"이 없습니다: {where}. 그 줄: {next(x for x in lines_ if x)[:40]}')
        elif len(f) < 4 and not any(f == squash(x) for x in lines_ if x): out.append(f'{where}: 인용한 말 "{q}"이 짧습니다. 4자 이상 적으세요')
    return out
_born = None
def born(n):
    """기록의 그 줄을 커밋한 때(초). 아직 커밋하지 않았으면 None."""
    global _born
    if _born is None:
        _born, at, when = {}, 0, {}
        sha = ""
        for x in git("blame", "--porcelain", "HEAD", "--", D).splitlines():
            m = re.match(r"^([0-9a-f]{40}) \d+ (\d+)", x)
            if m: sha, at = m.group(1), int(m.group(2))
            elif x.startswith("committer-time "): when[sha] = int(x.split()[1])
            elif x.startswith("\t"): _born[at] = when.get(sha)
    return _born.get(n)
def spoke(n):
    """사용자지시의 그 줄을 말한 때(초). 시각이 없으면 None."""
    for i in range(min(n, len(ul)) - 1, -1, -1):
        m = re.match(r"^###\s+(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", ul[i])
        if m:
            try: return time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            except ValueError: return None
    return None
def last_said(q): return max([v for ns, _ in cites(q.raw) for v in ns] + [int(v) for v in re.findall(r"사용자지시(?:\.md)?\s*(\d+)\s*줄", q.raw)], default=0)
def allowed(r, q):
    """r이 q를 거둬도 되는가: q가 조건·실패이거나 사용자가 정한 줄이면, 그 뒤에 사용자가 한 말의 맞는 인용이 있어야 한다."""
    hard, last = q.kind in ("조건", "실패"), last_said(q)
    if not hard and not last: return True
    if cite_bad(r.body, ""): return False
    b = born(q.n) if hard else None
    for ns, f in cites(r.body):
        for v in ns:
            if f and squash(f) in squash(said(v)) and said(v) and v > last:
                s = spoke(v)
                if b is None or (s is not None and s >= b): return True
    return False
off = {n for r in rows if r.own in ("끝남", "취소") for n in r.away if n < r.n and (n not in byn or allowed(r, byn[n]))}   # 거둔 줄
again = {n for r in rows if r.own and r.ownt for n in r.redo if n < r.n}                 # 뒤에 다시 적은 줄
live = [r for r in rows if r.kind not in ("끝남", "취소") and r.n not in off]
conds = [r for r in live if r.kind in ("조건", "실패")]

# --- 인계 (안내 글과 빈 줄을 빼고, 파일의 줄 번호는 그대로) ---
htext = read(H)
clean = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), htext or "", flags=re.S)
hl = [(i, x.rstrip()) for i, x in enumerate(clean.splitlines(), 1) if x.strip()]
# --- 사용자의 말 ---
k = re.search(r"^\|\s*반영한 지시\s*\|.*?(\d+)\s*줄까지", clean, re.M)
done = min(int(k.group(1)), len(ul)) if k else 0
words = [(i, x) for i, x in enumerate(ul, 1) if x.strip()]
new = [(i, x) for i, x in words if i > done and (x.startswith(">") or x.startswith("###") or k)]
if not any(x.startswith(">") and x[1:].strip() for _, x in new): new = []

def spans(ns):
    out = []
    for n in sorted(ns):
        if out and n == out[-1][1] + 1: out[-1][1] = n
        else: out.append([n, n])
    return [f"L{a}" if a == b else f"L{a}~L{b}" for a, b in out]
def cut(lines, room, path):
    """줄 단위로 room자까지만. 잘린 첫 줄 번호를 돌려준다."""
    out, used = [], 0
    for i, (n, x) in enumerate(lines):
        if used + size(x) + 1 > room: return out, n
        out.append((n, x)); used += size(x) + 1
    return out, None
join = lambda pairs: "\n".join(x for _, x in pairs)
def t_words(p): return join([(n, f"{n}  {x}") for n, x in p])
def t_conds(p): return join(p)
def paged(pairs=None):
    """조건과 실패를 줄을 끊지 않고 나눈다 → (글마다 줄 목록, 들어가지 못한 줄)."""
    src = cpairs if pairs is None else pairs
    out, i = [], 0
    for _ in range(PAGES):
        got, used = [], 0
        while i < len(src) and used + size(src[i][1]) + 1 <= LIMIT - 400:
            got.append(src[i]); used += size(src[i][1]) + 1; i += 1
        out.append(got)
    return out, src[i:]
cpairs = [(r.n, f"- L{r.n} {'' if r.own else f'[{r.kind}] '}{r.body}") for r in conds]

# --- 대조할 것: 앞 세션이 새로 쓴 인용, 거둔 줄, 반영했다고 한 긴 말 ---
def old_hand(rev): return re.sub(r"<!--.*?-->", "", nfc(git("show", f"{rev}:{H}")), flags=re.S)
def compare(base):
    """[(글)] 거둔 줄 → 인용 → 긴 말 순."""
    if not re.fullmatch(r"[0-9a-f]{40}", base or "") or not git("rev-parse", "-q", "--verify", base + "^{commit}").strip(): return []
    had = {nfc(x).strip() for x in git("show", f"{base}:{D}").splitlines()}
    oldh = old_hand(base); oldset = {x.strip() for x in oldh.splitlines()}
    fresh = [r for r in rows if r.raw not in had]
    s1 = lambda x, n: re.sub(r"\s+", " ", x)[:n]
    bare = lambda r: re.sub(r"^(\[[^\]]*\]\s*)+", "", r.body)
    out = [f"- L{r.n}이 L{n}을 거둠: “{s1(byn[n].body, 45)}”" for r in fresh if r.own in ("끝남", "취소") for n in sorted(r.away) if n in byn]
    def pair(tag, text):
        for ns, q in cites(text):
            orig = " / ".join(x for x in map(said, ns) if x)
            if orig: out.append(f"- {tag} “{s1(re.sub(r'[(]?사용자지시.*', '', text).strip(' |'), 38)}” ↔ {'·'.join(map(str, ns[:3]))}줄 “{s1(orig, 45)}”")
    for r in fresh: pair(f"L{r.n}", bare(r))
    sec = ""
    for _, x in hl:
        m = re.match(r"^##\s+(\d+)\.", x)
        if m: sec = m.group(1); continue
        if x.strip() not in oldset and sec not in ("", "2", "10"): pair(f"인계 {sec}절", re.sub(r"^[\s\-*]+", "", x))
    a = re.search(r"^\|\s*반영한 지시\s*\|.*?(\d+)\s*줄까지", oldh, re.M); a = int(a.group(1)) if a else 0
    i = a
    while i < done:
        if ul[i].startswith("###"):
            j = i + 1
            while j < len(ul) and not ul[j].startswith("###"): j += 1
            w = [x[1:].strip() for x in ul[i + 1:min(j, done)] if x.startswith(">") and x[1:].strip()]
            if len(w) >= 3 or sum(map(size, w)) >= 100: out.append(f"- 반영했다고 한 긴 말: 사용자지시 {i + 2}~{min(j, done)}줄({sum(map(size, w))}자) — 빠진 요구가 없는지")
            i = j
        else: i += 1
    return list(dict.fromkeys(out))
def t_compare(base):
    c = compare(base)
    if not c: return "대조할 것 0건."
    keep = []
    for x in c:
        if sum(map(size, keep)) + size(x) > 560: break
        keep.append(x)
    s = "=== 대조할 것 (원문과 맞춰 보고, 첫 답의 비교표 아래에 ‘기록 | 원문의 핵심 낱말 | 일치·다름’ 표로 적으세요) ===\n" + "\n".join(keep)
    return s + (f"\n…외 {len(c) - len(keep)}건: .claude/scripts/records.py compare" if len(keep) < len(c) else "")
def prev():
    return (read(".claude/state/ctx/prev-start") or "").strip()
def t_alerts():
    x = [y for y in (read(".claude/state/ctx/alerts") or "").splitlines() if y.strip()]
    return "앞 세션의 인계 검사가 남긴 알림:\n" + "\n".join(x)[:400] if x else ""

def must_one(base):
    a = ["=== 인계와 실제 비교 (일하기 전에 이 표를 사용자에게 보여 주세요) ==="]
    t = run("resume-check.py"); a.append(t if size(t) <= 1500 else t[:1500] + " …(길어서 줄임. resume-check.py를 직접 실행하세요)")
    a += [x for x in (t_compare(base), t_alerts()) if x]
    st = [x for x in git("status", "--short").splitlines() if x.strip()]
    if st:
        a.append("커밋 안 한 변경:"); a += [x[:120] for x in st[:12]]
        if len(st) > 12: a.append(f"…외 {len(st) - 12}개(git status)")
    ap = {}
    for x in (read(".claude/handoff/승인기록.md") or "").splitlines():
        v = [y.strip() for y in x.lstrip("- ").split("|")]
        if x.startswith("- ") and len(v) >= 3: ap[v[1]] = f"{v[1]} {v[2]}({v[0][5:16]})"
    a.append("승인 기록: " + (" · ".join(list(ap.values())[-10:])[:600] or "없음"))
    s = [x for x in (read(".claude/state/status") or "").splitlines() if x.strip()]
    a.append("실행 상태: " + (" / ".join(s[:3])[:300] or "없음"))
    return "\n".join(a)

def hand_text(p):
    if htext is None:
        if "[채움]" in (read(".claude/harness.json") or ""): return "(새로 복사한 하네스입니다. 인계가 아직 없는 것이 정상입니다. 사용자의 지시대로 .claude/harness.json부터 채우세요)"
        return "(인계 파일 없음 — 사용자에게 할 일을 묻거나, 무인 실행이면 status를 BLOCKED로 쓰고 끝내세요)"
    return join(p)
HT = "=== 인계 (.claude/handoff/인계.md) ==="
NT = "=== 아직 반영 안 한 사용자의 말 (.claude/handoff/사용자지시.md, 앞은 줄 번호) ==="
MT = "=== 기록 지도 (decisions.md의 줄 번호. 필요한 것만 연다. 한 주제 모두: .claude/scripts/records.py topic 주제) ==="
def where(p): return f"{len(p)}줄" + (f"(L{p[0][0]}~L{p[-1][0]})" if p else "")
def t_note():
    pg, rest = paged()
    return "조건과 실패는 따로 옵니다: " + " · ".join(f"시작글 {i + 2}/{PAGES + 1}에 {where(p)}" for i, p in enumerate(pg)) + ". 하나라도 안 보이면 일하기 전에 " + ", ".join(f".claude/scripts/records.py conds {i + 2}" for i in range(PAGES)) + "을 실행해 읽으세요."
def the_map():
    """기록 지도 → (긴 것, 짧은 것). 둘 다 모든 주제가 들어간다."""
    full, short = [], []
    for t in list(dict.fromkeys(TOPICS + [r.topic for r in live if r.topic])):
        g = [r for r in live if r.topic == t]
        if not g: continue
        s = spans(r.n for r in g); tail = re.sub(r"^(\[[^\]]*\]\s*)+", "", g[-1].body).split(" | ")[0]
        kinds = " · ".join(f"{k_} {c_}" for k_ in ("조건", "실패") for c_ in [sum(r.kind == k_ for r in g)] if c_)
        full.append(f"- [{t}] {len(g)}줄{f'({kinds})' if kinds else ''}: {'외 ' if len(s) > 10 else ''}{', '.join(s[-10:])} · 마지막: {tail[:30]}")
        short.append(f"[{t}] {len(g)}줄")
    end = []
    old = [r for r in live if not r.topic and r.n not in again]
    if old: end.append(f"- 주제를 모르는 옛 기록 {len(old)}줄: L{old[0].n}~L{old[-1].n} 사이. 모두 보기: .claude/scripts/records.py topic 미분류")
    shut = len(rows) - len(live)
    if shut: end.append(f"- 끝났거나 거둔 기록 {shut}줄: grep -n '\\[끝남\\]\\|\\[취소\\]' {D}")
    if ul and done: end.append(f"- 반영한 사용자의 말 1~{done}줄: {U}")
    if not full and not end: return "", ""
    return "\n".join([MT] + full + end), "\n".join([MT] + ([" · ".join(short)] if short else []) + end)

if mode == "conds":
    agent = bool(re.fullmatch(r"a\d", head))
    i = int(head[1:]) - 1 if agent else int(head) - 2 if head.isdigit() else -1
    if not 0 <= i < PAGES: print(f"사용법: records.py conds 2~{PAGES + 1} 또는 a1~a{PAGES}", file=sys.stderr); sys.exit(2)
    # 서브에이전트는 역할과 무관한 주제(기본: backend-dev는 화면, frontend-dev는 서버)를 빼서 토큰을 아낀다.
    # harness.json의 agent_exclude_topics로 프로젝트마다 바꿀 수 있다. 주제 없는 옛 기록과 공통 주제는 항상 보낸다.
    use_pairs, skipped_n, excl = cpairs, 0, set()
    if agent and extra:
        try: cfg_ex = json.loads(read(".claude/harness.json") or "{}").get("agent_exclude_topics")
        except Exception: cfg_ex = None
        ex_map = cfg_ex if isinstance(cfg_ex, dict) else {"backend-dev": ["화면"], "frontend-dev": ["서버"]}
        excl = {nfc(str(x)).replace(" ", "") for x in (ex_map.get(extra) or [])}
        if excl:
            kept = [r for r in conds if not r.topic or r.topic not in excl]
            skipped_n = len(conds) - len(kept)
            use_pairs = [(r.n, f"- L{r.n} {'' if r.own else f'[{r.kind}] '}{r.body}") for r in kept]
    pg, rest = paged(use_pairs)
    out = [f"=== 지킬 조건과 실패한 방법 · 시작글 {i + 2}/{PAGES + 1} (decisions.md의 줄 번호. 글자 그대로) ==="]
    if agent:
        out = [f"=== 지킬 조건과 실패한 방법 · 에이전트용 {i + 1}/{PAGES} (decisions.md의 줄 번호. 글자 그대로) ===",
               f"맡은 일과 관련된 것을 지키세요. 1/{PAGES}과 {PAGES}/{PAGES} 가운데 안 보이는 것이 있으면 일하기 전에 .claude/scripts/records.py conds a1, a2로 읽고 보고하세요. 맡은 일이 조건과 어긋나면 그 일은 하지 말고 메인에 알리세요."]
        if skipped_n and i == 0:
            out.append(f"(토큰 절약: {extra}와 무관한 주제({', '.join(sorted(excl))}) {skipped_n}줄 제외. 전체 보기: .claude/scripts/records.py conds a1)")
    if rest and i == PAGES - 1: out.append(f"!! 자리가 모자라 {len(rest)}줄이 빠졌습니다. 일하기 전에 {D}의 L{rest[0][0]}부터 조건과 실패를 읽고 사용자에게 알리세요.")
    out.append(t_conds(pg[i]) or ("없음" if not use_pairs else "이 글에 더 적을 것이 없습니다."))
    print("\n".join(out)); sys.exit(0)
if mode == "start":
    one, warn, less = must_one(prev()), [], []
    note_, (mfull, mshort), miss = t_note(), the_map(), paged()[1]
    hp, np_ = hl, new
    total = lambda: size(head) + size(one) + size(note_) + size(HT) + size(hand_text(hp)) + (size(NT) + size(t_words(np_)) if np_ else 0) + size(mshort) + 40
    if miss: warn.append(f"{D} L{miss[0][0]}부터(조건과 실패 {len(miss)}줄이 자리가 없어 빠짐)")
    # 줄이면 안 되는 것만으로 넘칠 때: 인계, 사용자 말 순으로 자르고 어디를 읽어야 하는지 맨 위에 적는다. 지도의 모든 주제는 남긴다
    for which, floor in (("인계", 1500), ("말", 1500)):
        over = total() + 300 - LIMIT
        if over <= 0: break
        src, path = {"인계": (hp, H), "말": (np_, U)}[which]
        have = size(t_words(src) if which == "말" else join(src))
        if have <= floor: continue
        short, at = cut([(n, f"{n}  {x}") for n, x in src] if which == "말" else src, max(floor, have - over), path)
        if at is None: continue
        if which == "인계": hp = short
        else: np_ = [(n, dict(new)[n]) for n, _ in short]
        warn.append(f"{path} {at}번째 줄부터")
    room = LIMIT - total() - (sum(map(size, warn)) + 160 if warn else 0)
    # 남는 자리: 긴 지도 → 최근 사용자 말 → 최근 기록 → 최근 커밋
    M = mfull if size(mfull) - size(mshort) <= room else mshort
    room -= size(M) - size(mshort)
    if M != mfull: less.append("기록 지도의 줄 번호(.claude/scripts/records.py topic 주제)")
    rec = []
    for n, x in reversed([w for w in words if w[0] <= done and w[1].startswith((">", "###"))]):
        if size(t_words(rec)) + size(x) + 8 > min(800, room - 60): break
        rec.insert(0, (n, x))
    R = ("=== 최근 사용자의 말 (이미 반영함. 전체는 파일) ===\n" + t_words(rec)) if rec else ""
    room -= size(R) + 2
    body, shown = [], set(r.n for r in conds)
    pool = [r for r in live if r.n not in shown and r.n not in again]
    for r in reversed(pool):
        b = r.body if size(r.body) <= 220 else r.body[:200] + "…"
        if sum(map(size, body)) + size(b) + 12 * (len(body) + 1) + 60 > min(2000, room): break
        body.insert(0, f"- L{r.n} {b}")
    if len(pool) > len(body): less.append(f"쌓는 기록 {len(pool) - len(body)}줄({D})")
    B = ("=== 최근 쌓은 기록 (.claude/state/decisions.md) ===\n" + "\n".join(body)) if body else ""
    room -= size(B) + 2
    C = "=== 최근 커밋 ===\n" + "\n".join(x[:90] for x in git("log", "--oneline", "-5").splitlines())
    if size(C) + 2 > room: C = ""
    out = [head]
    if warn: out.append("!! 시작글이 길어 중요한 것까지 잘랐습니다. 일하기 전에 여기부터 읽으세요: " + " · ".join(warn))
    out += [f"(시작글 1/{PAGES + 1}) {note_}", one, HT + "\n" + hand_text(hp)]
    if np_: out.append(NT + "\n" + t_words(np_))
    out += [x for x in (M, R, B, C) if x]
    if less: out.append("(자리가 없어 보여 주지 않은 것: " + " · ".join(less) + ". 찾을 때 파일에서 검색)")
    s = "\n".join(out)
    if size(s) > HARD:
        s = s[:HARD - 200]
        while size(s) > HARD - 200: s = s[:-50]
        s += f"\n!! 시작글이 잘렸습니다. {H}, {U}, {D}를 직접 읽으세요."
    print(s); sys.exit(0)

# harness_lib.py의 KNOWN(2절)과 확장자를 같게 둔다(harness-test.py가 본다)
KNOWN = r"\.(md|txt|py|tsx?|jsx?|mjs|json|jsonl|ya?ml|sql|sh|css|html?|toml|env|conf|csv|tsv|xlsx?|pdf|png|jpe?g|svg|lock|ini|zip|tar|t?gz|docx?|pptx?|hwpx?|drawio)$"
def is_path(whole, path):
    """user.role이나 application/json 같은 것은 파일로 보지 않는다."""
    if re.search(KNOWN, path, re.I): return True
    return "/" in whole and (whole.endswith("/") or os.path.exists(os.path.join(root, path.split("/")[0])))
def grams(s):
    s = re.sub(r"[^0-9A-Za-z가-힣]", "", s); return {s[i:i+2] for i in range(len(s) - 1)}
if mode == "topic":
    g = [r for r in live if (not r.topic and r.n not in again if head in ("", "미분류") else r.topic == head.replace(" ", ""))]
    for r in g: print(f"L{r.n} {'' if r.own or not r.kind else f'[{r.kind}] '}{r.body}")
    gone_ = [r.n for r in rows if r.topic == head.replace(" ", "") and r.n in off]
    if gone_: print("거둔 줄: " + ", ".join(spans(gone_)))
    if not g: print(f"[{head}] 기록이 없습니다. 있는 주제: " + " ".join(dict.fromkeys(r.topic for r in live if r.topic)))
    sys.exit(0)
if mode == "compare":
    print("\n".join(compare(prev())) or "대조할 것 0건."); sys.exit(0)
if mode == "check":
    bad, note = [], []
    start = (read(".claude/state/ctx/start-commit") or "").strip()
    top = git("rev-parse", "-q", "--verify", "HEAD").strip()
    ok = bool(re.fullmatch(r"[0-9a-f]{40}", start)) and subprocess.run(["git", "-C", root, "merge-base", "--is-ancestor", start, top or "HEAD"], capture_output=True).returncode == 0
    base = "" if start == "없음" else start if ok else top
    oldl = [nfc(x).rstrip() for x in git("show", f"{base}:{D}").splitlines()] if base else []
    cur = [x.rstrip() for x in dlines]
    n0 = len(oldl)
    if cur[:n0] != oldl:
        if all(x in cur for x in oldl if x.startswith("|")): bad.append("decisions.md의 가운데에 끼워 넣거나 순서를 바꿨습니다. 새 줄은 맨 아래로 옮기세요(줄 번호로 찾기 때문입니다)")
        n0 = next((i for i, (a, b) in enumerate(zip(cur, oldl)) if a != b), min(len(cur), n0))
    for r in rows:
        if r.n <= n0: continue
        if r.raw in set(oldl): continue
        if not r.table: bad.append(f"decisions.md L{r.n}을 표의 줄로 적으세요: | 날짜 | [종류][주제] 내용 | 이유와 근거 |"); continue
        if (not r.own or not r.ownt) and r.n not in again:
            what = "종류" if not r.own else "주제"
            bad.append(f"decisions.md L{r.n}에 {what}가 없습니다: {r.body[:40]} → [정함|조건|실패|끝남|취소][{'|'.join(TOPICS)}]로 시작하세요(새 주제는 8자까지). 이미 커밋했으면 맨 아래에 \"[종류][주제] 같은 내용 (다시 적음 L{r.n})\"을 더하세요")
        if size(r.body) > 300: note.append(f"decisions.md L{r.n}이 깁니다({size(r.body)}자). 긴 과정은 docs/나 보고서에 두고 결론과 위치만 적으면 시작글이 짧아집니다")
        for n in sorted(r.away | r.redo):
            if n >= r.n or n not in numbers: bad.append(f"decisions.md L{r.n}이 가리킨 L{n}은 앞에 있는 기록이 아닙니다"); break
        for n in sorted(r.see):
            if n >= r.n or n not in numbers: note.append(f"decisions.md L{r.n}이 참고한 L{n}은 앞에 있는 기록이 아닙니다")
        if r.away and r.own not in ("끝남", "취소"): bad.append(f"decisions.md L{r.n}: (거둠 L번호)는 [끝남]이나 [취소] 줄에만 적습니다")
        if r.own in ("끝남", "취소") and r.see and not r.away: note.append(f"decisions.md L{r.n}은 L{min(r.see)}을 참고만 했습니다. 거두려면 (거둠 L{min(r.see)})이라고 적으세요")
        for n in sorted(r.redo):
            if n in byn and n < r.n:
                g0 = grams(byn[n].body.split(" | ")[0])
                if g0 and len(g0 & grams(r.body)) / len(g0) < 0.8: bad.append(f"decisions.md L{r.n}이 다시 적은 내용이 L{n}과 다릅니다. 같은 글을 적고, 바꾸는 것이면 [취소] … (거둠 L{n}) 뒤에 새 줄을 적으세요")
        bad += cite_bad(r.body, f"decisions.md L{r.n}")
        for n in sorted(r.away):
            q = byn.get(n)
            if q is None or n >= r.n or allowed(r, q): continue
            why = f"[{q.kind}]입니다" if q.kind in ("조건", "실패") else f"사용자가 정한 것입니다(사용자지시 {last_said(q)}줄)"
            bad.append(f"L{n}은 {why}. 거두려면 L{r.n}에 그 뒤에 사용자가 한 말이 있어야 합니다: (사용자지시 N줄 \"그 말 일부\"). 그런 말이 없으면 거두지 말고 사용자에게 물으세요")
    # 옛 기록의 색인
    bad += [f"decisions-index.tsv: {x}" for x in idxbad[:6]]
    was = index(git("show", f"{base}:{IDX}") if base else "")[0]
    for n, (a, b) in was.items():
        if a in ("조건", "실패") and n not in off and idx.get(n, ("", ""))[0] not in (a, "조건"):
            bad.append(f"decisions-index.tsv에서 [{a}] L{n}을 뺐거나 바꿨습니다. 거두려면 기록에 [끝남]이나 [취소] 줄을 더하고 (거둠 L{n})을 적으세요")
    # 인계에 새로 쓴 인용 (괄호에 든 것만. 표의 "반영한 지시"와 2·10절의 읽을 곳은 인용이 아니다)
    oldh = old_hand(base) if base else ""
    oldset = {x.strip() for x in oldh.splitlines()}
    sec = ""
    for _, x in hl:
        m = re.match(r"^##\s+(\d+)\.", x)
        if m: sec = m.group(1); continue
        if x.strip() in oldset or sec in ("2", "10") or x.startswith(("| 반영한 지시", "| 통과한 관문")): continue
        if re.search(r"\([^()]*사용자지시", x): bad += cite_bad(x, "인계 “" + re.sub(r"^[\s\-*|]+", "", x)[:24] + "…”")
    # 하던 일(3절)과 검증(8절)
    def works(text):
        out, cur = {"3": [], "8": []}, ""
        for x in text.splitlines():
            m = re.match(r"^##\s+(\d+)\.", x)
            if m: cur = m.group(1); continue
            b = x.strip()
            if cur not in out or not b or re.fullmatch(r"[|\s:\-]+", b): continue
            if re.match(r"^[-*\s]*없음", b): continue
            v = [y.strip() for y in re.sub(r"^[-*]\s+", "", b).strip("|").split("|")]
            if v[0] in ("이름", "작업", "작업 이름", "대상"): continue
            out[cur].append((b, v))
        return out
    key = lambda s: re.sub(r"[\s`*]+", "", s)
    nothing = lambda s: not s or re.match(r"^(없음|-|—|끝)", s)
    def opened(sec_, v):
        if len(v) < 3: return False
        return not nothing(v[2]) if sec_ == "3" else not v[1].startswith("통과")   # 8절: 통과는 닫힌 것(남은 문제가 있으면 미검증으로 적는다)
    now, before = works(clean), works(oldh)
    for s_, shape in (("3", "- 일 이름 | 상태 | 남은 것 | 파일"), ("8", "- 대상 | 통과·실패·미검증 | 남은 문제")):
        for b, v in now[s_]:
            if b in oldset: continue
            if len(v) < 3 or not v[0]: bad.append(f"{s_}절은 한 줄에 하나씩 \"{shape}\"로 적으세요(남은 것이 없으면 없음): {b[:40]}")
            elif s_ == "8" and not re.match(r"^(통과|실패|미검증|안 함)", v[1]): bad.append(f"8절의 결과는 통과·실패·미검증 중 하나로 시작하세요: {b[:40]}")
    still = {key(v[0]): v for s_ in ("3", "8") for _, v in now[s_] if opened(s_, v)}
    ended = key(" ".join(r.body for r in rows if r.n > n0 and r.own in ("끝남", "취소")))
    for s_ in ("3", "8"):
        for b, v in before[s_]:
            if not opened(s_, v): continue
            if key(v[0]) in still:
                w = still[key(v[0])]; a_, b_ = v[2], w[2]
                if size(b_) < size(a_) * 0.6 or b_.count(",") < a_.count(","): note.append(f"{s_}절 “{v[0][:20]}”의 남은 것이 줄었습니다: {a_[:40]} → {b_[:30]}")
            elif key(v[0]) not in ended:
                bad.append(f"앞 인계 {s_}절 “{v[0]}”의 남은 것이 사라졌습니다: {v[2][:40]} → 끝났으면 decisions.md에 \"[끝남][주제] {v[0]} — 어디에 반영\"을 더하고, 아니면 {s_}절에 두세요")
    hs = size(join(hl))
    if hs > HAND:
        by, cur = {}, "첫 표"
        for _, x in hl:
            m = re.match(r"^##\s+(\d+)\.", x)
            if m: cur = m.group(1) + "절"
            by[cur] = by.get(cur, 0) + size(x) + 1
        big = " · ".join(f"{a} {b}자" for a, b in sorted(by.items(), key=lambda z: -z[1])[:3])
        s_ = f"인계가 {hs}자입니다({big}). 정한 것과 끝난 일은 decisions.md로, 문서에 있는 것은 위치만 적으세요"
        if hs > HANDMAX: bad.append(s_ + f". {HANDMAX}자를 넘으면 교대하지 않습니다")
        else: note.append(s_ + f". {HAND}자 아래가 알맞습니다")
    _ext = harness_lib.ext(root)
    ext_head = _ext.head_part(root) if _ext else {}                     # 부가 기능이 시작글 맨 위에 넣는 머리글의 자리
    parts = {**ext_head, "비교표와 상태": size(must_one(base)), "인계": hs, "반영 안 한 말": size(t_words(new)), "기록 지도": size(the_map()[1])}
    if sum(parts.values()) > MUST:
        bad.append(f"시작글 1/{PAGES + 1}에 꼭 보여 줄 글이 {MUST}자를 넘었습니다(" + ", ".join(f"{a} {b}자" for a, b in parts.items()) + "). 인계에서 끝난 일과 문서에 있는 것을 위치만 남기고 줄이세요. 조건과 실패는 지우거나 합치지 마세요")
    miss = paged()[1]
    if miss: bad.append(f"조건과 실패가 {size(t_conds(cpairs))}자라 시작글 두 개에 다 들어가지 않습니다(L{miss[0][0]}부터 {len(miss)}줄). 지우거나 합치거나 짧게 바꾸지 말고 사용자에게 알리세요. 훅을 하나 더 두거나 사용자가 거둘 것을 정해야 합니다")
    # 10절 링크
    in10 = False
    for i, x in hl:
        m = re.match(r"^##\s+(\d+)\.", x)
        if m: in10 = m.group(1) == "10"; continue
        if not in10: continue
        marks = list(re.finditer(r"`([^`\n]+)`", x))
        for j, q in enumerate(marks):
            p = q.group(1).strip(); rest = x[q.end():marks[j + 1].start() if j + 1 < len(marks) else len(x)]
            w = re.match(r"^(.*?):(L?\d+(?:\s*[~\-–]\s*L?\d+)?|#.+)$", p); path = (w.group(1) if w else p).rstrip("/")
            if " " in path or path.startswith(("-", "/", "~", "$")) or not is_path(p, path): continue
            f = os.path.join(root, path)
            if not os.path.exists(f):
                if "(새 파일)" not in rest: bad.append(f"10절에 적은 파일이 없습니다: {path}")
                continue
            if os.path.isdir(f): continue
            t = read(path) or ""
            if w and w.group(2)[0] != "#":
                last = max(int(v) for v in re.findall(r"\d+", w.group(2)))
                if last > len(t.splitlines()): bad.append(f"10절의 줄이 파일보다 깁니다: {p} (파일은 {len(t.splitlines())}줄)")
            elif not w and re.search(r"\.(md|txt|py|tsx?|jsx?|sql|sh|json|css)$", path) and len(t) > 8000 and not re.search(r"\d|절|#|“|\"", rest[:60]):
                bad.append(f"10절에 긴 파일을 통째로 적었습니다: {path}({len(t)}자) → 절이나 줄을 적으세요. 예: `{path}:10~40`")
    for x in dict.fromkeys(note): print("알림: " + x, file=sys.stderr)
    print("\n".join(dict.fromkeys(bad))); sys.exit(1 if bad else 0)
print("사용법: records.py start <머리글> | conds 2|3 | check | topic <주제> | compare", file=sys.stderr); sys.exit(2)
