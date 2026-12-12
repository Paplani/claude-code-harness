#!/usr/bin/env python3
"""인계.md를 검사한다. handoff-commit.py(커밋 전후), swap-on-stop.py(chat.py 교대), run.py가 부른다.
사용법: handoff-check.py [--pre] [저장소]   --pre: 커밋하기 전 검사(Git 행은 지금 HEAD여야 하고, 커밋 안 한 파일은 보지 않음)
통과하면 exit 0, 걸리면 exit 1과 이유(한 줄에 하나). 검사기가 고장 나도 exit 1(통과시키지 않는다).
  빈칸 · 80줄 · 작성 시각(형식) · 상태 파일과 같은지 · 마지막 커밋 · 커밋 안 한 파일 · 고친 파일 목록 · 2절의 파일 · decisions.md 줄 번호(L12)
  기록의 말머리와 길이, 거둔 줄, 인용한 말, 3·8절에서 사라진 일, 10절 링크(records.py check) · 쌓는 기록(decisions.md)의 지워진 줄 · 앞 인계에서 사라진 조건·질문·실패한 방법 · 임시 폴더 경로
  반영한 지시의 줄 번호 · 사라진 지시 · 사용자가 정했다는 말의 줄 번호 · 따옴표 인용 · 통과한 관문과 승인 기록
막지 않고 알리기만 하는 것은 .claude/state/ctx/alerts에 남고, 다음 세션의 시작글에 나온다.
한계: 인용한 말이 맞아도 뜻을 바꿔 쓴 것까지는 못 잡는다(새 세션이 시작글의 "대조할 것"으로 본다). 안내 글(<!-- -->)은 빼고 본다.
"""
import os, sys
def _broken(kind, err, tb):   # 검사기가 고장 나도 통과시키지 않는다: 이유를 한 줄로 쓰고 exit 1
    try:
        print(f"인계 검사기가 고장 났습니다({kind.__name__}). 사용자에게 알리세요")
        sys.stdout.flush()
    finally:
        os._exit(1)
sys.excepthook = _broken
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ARGS = sys.argv[1:]
PRE = bool(ARGS) and ARGS[0] == "--pre"
if PRE: ARGS = ARGS[1:]
import datetime, hashlib, json, os, re, subprocess, sys, unicodedata
root, pre = (ARGS[0] if ARGS and ARGS[0] else ROOT), PRE
sys.path.insert(0, os.path.join(root, ".claude/scripts"))
sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
import harness_lib
nfc = lambda s: unicodedata.normalize("NFC", s)
def read(p):
    try:
        with open(os.path.join(root, p), encoding="utf-8") as f: return nfc(f.read())
    except FileNotFoundError: return None
def git(*a): return subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", *a], capture_output=True, text=True)
def canon(s):
    """'성공기준', '관문 0'처럼 쳐도 같은 이름으로 본다."""
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", unicodedata.normalize("NFC", s)))
    return {x.replace(" ", ""): x for x in ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")}.get(k, unicodedata.normalize("NFC", s).strip())
bad, note = [], []
h = read(".claude/handoff/인계.md")
if h is None: print("인계.md가 없습니다"); sys.exit(1)
h = re.sub(r"<!--.*?-->", "", h, flags=re.S)
lines = h.splitlines()
if sum(1 for x in lines if x.strip()) > 80: bad.append(f"인계가 80줄을 넘었습니다({sum(1 for x in lines if x.strip())}줄). 문서에 있는 내용은 위치만 적으세요")

# --- 첫 표 ---
rows = {}
for x in lines:
    if x.startswith("## "): break
    m = re.match(r"^\|\s*([^|]+?)\s*\|(.*)\|\s*$", x)
    if m and m.group(1) not in ("항목", "---") and not set(m.group(1)) <= set("-: "): rows[m.group(1)] = m.group(2).strip()
for k in ("작성", "상태", "교대", "마감", "기준 문서 버전", "통과한 관문", "반영한 지시", "현재 단계", "Git"):
    if k not in rows: bad.append(f'첫 표에 "{k}" 행이 없습니다')
    elif not rows[k]: bad.append(f'첫 표의 "{k}"가 비었습니다. 쓸 것이 없으면 "없음"이라고 적으세요')

# --- 절 ---
WANT = ["목표와 지금 상태", "다음에 할 첫 행동", "진행 중인 작업", "지킬 조건과 정한 것의 이유", "사용자 결정 대기",
        "고객과 주고받을 것", "하지 말 것 · 실패한 방법", "검증 상태", "이번 세션에서 고친 파일", "다시 읽을 파일"]
sec, cur = {}, None
for x in lines:
    m = re.match(r"^##\s+\d+\.\s*(.+?)\s*$", x)
    if m: cur = m.group(1); sec[cur] = []
    elif cur is not None and x.strip(): sec[cur].append(x.strip())
for k in WANT:
    if k not in sec: bad.append(f'"{k}" 절이 없습니다'); continue
    body = [x for x in sec[k] if not re.fullmatch(r"[|\s:\-]+", x) and re.sub(r"[\s\-|*·`]", "", x)]
    if not body: bad.append(f'"{k}" 절이 비었습니다. 쓸 것이 없으면 "없음"이라고 적으세요')

# --- 작성 시각 ---
m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d)", rows.get("작성", ""))
if not m: bad.append('"작성" 시각(YYYY-MM-DD HH:MM)이 없습니다')
else:
    try: d = (datetime.datetime.now() - datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")).total_seconds() / 60
    except ValueError: d = None
    if d is None: bad.append(f"작성 시각이 틀렸습니다: {m.group(1)}")
    elif d < -2: bad.append(f"작성 시각이 미래입니다: {m.group(1)}. date 값을 쓰세요")
    elif d > 60: note.append(f"인계의 작성 시각이 {int(d)}분 전이었습니다")

# --- 상태 파일 ---
st = (read(".claude/state/status") or "").strip().splitlines()
st = (st[0].strip("`* ").split() or [""])[0] if st else ""
mine = (rows.get("상태", "").strip("`* ").split() or [""])[0]
if mine and mine != st: bad.append(f'상태가 다릅니다: 인계는 {mine}, 상태 파일은 {st or "없음"}')
if st == "CONTINUE" and any("승인 대기" in x for x in sec.get("사용자 결정 대기", [])):
    bad.append("승인 대기가 있는데 상태 파일은 CONTINUE입니다. 관문이면 GATE로 바꾸세요")
if rows.get("교대") and not re.match(r"(진행 중|준비됨)", rows["교대"]): bad.append('"교대"는 "진행 중" 또는 "준비됨"으로 적으세요')

# --- Git ---
g = rows.get("Git", "")
rev, said_none = harness_lib.handoff_rev(g)
head = git("rev-parse", "-q", "--verify", "HEAD").stdout.strip()
if head and not rev and not said_none: bad.append('"Git" 행에 마지막 커밋 해시가 없습니다')
elif pre:   # 커밋하기 전: 지금 HEAD를 적었어야 한다
    full = git("rev-parse", "-q", "--verify", rev + "^{commit}").stdout.strip() if rev else ""
    if head and full != head: bad.append(f"Git 행의 커밋이 지금 HEAD({head[:7]})가 아닙니다: {rev or '없음'}")
    if not head and rev: bad.append("커밋이 아직 없는데 마지막 커밋을 적었습니다")
elif head or rev:
    ok, why = harness_lib.git_handoff_ok(root, rev)
    if not ok: bad.append(why)
dirty = [nfc(x[3:]) for x in git("status", "--porcelain", "-z", "-uall").stdout.split("\0") if len(x) > 3]
dirty = [x for x in dirty if x not in (nfc(".claude/handoff/인계.md"), nfc(".claude/handoff/승인기록.md"))]  # 승인 기록은 훅이 아무 때나 쓴다
m = re.search(r"커밋 안 한 파일\s*[:：]\s*(\S+)", g)
if not m: bad.append('"Git" 행에 "커밋 안 한 파일: 없음/있음"이 없습니다')
elif not pre:
    none = m.group(1).startswith("없음")
    if none and dirty: bad.append(f"커밋 안 한 파일이 없다고 적었는데 {len(dirty)}개 있습니다: {', '.join(dirty[:3])}")
    if not none and not dirty: bad.append("커밋 안 한 파일이 있다고 적었는데 없습니다")

# --- 2절의 파일: 새 세션의 비교표가 같은 함수로 찾는다. 여기서 걸러 두면 거짓 "다름"이 생기지 않는다 ---
try: IGN = json.load(open(os.path.join(root, ".claude/harness.json"), encoding="utf-8")).get("ignore", [])
except Exception: IGN = []
for p_, kind, where in harness_lib.next_files(root, "\n".join(sec.get("다음에 할 첫 행동", [])), IGN):
    if kind == "없음": bad.append(f"2절의 파일이 없습니다: {p_} → 저장소 기준 경로로 쓰거나, 만들 파일이면 뒤에 (새 파일)을 붙이세요")
    elif kind == "이름만": bad.append(f"2절에 경로 없이 이름만 적었습니다: {p_} → `{where}`")
    elif kind == "여럿": bad.append(f"2절의 {p_}가 여러 곳에 있습니다({where}). 저장소 기준 경로로 쓰세요")
    elif kind == "맞는 파일 없는 글롭": bad.append(f"2절의 {p_}에 맞는 파일이 없습니다. 만들 파일이면 뒤에 (새 파일)을 붙이세요")

# --- 인계에 적은 decisions.md 줄 번호: 더하기만 하는 파일이라 아직 없는 줄을 가리키면 틀린 것이다 ---
dlines_ = (read(".claude/state/decisions.md") or "").splitlines()
for x in lines:
    if x.startswith(("| Git", "| 반영한 지시")): continue
    for a, b in harness_lib.lnum_refs(x):
        if a < 1: bad.append(f"없는 줄 번호입니다: L{a} ({x.strip()[:40]}) → 줄 번호는 1부터입니다"); continue
        if b < a: bad.append(f"거꾸로 된 줄 범위입니다: L{a}~{b} ({x.strip()[:40]})"); continue
        if b > len(dlines_):
            bad.append(f"인계의 L{b}은 decisions.md({len(dlines_)}줄)에 없는 줄입니다: {x.strip()[:40]} → 줄 번호를 확인하세요"); continue
        for n_ in range(a, min(b, a + 200) + 1):   # 기록 줄인지는 앞 200줄만 본다(알림만)
            if not dlines_[n_ - 1].startswith("|"):
                note.append(f"인계의 L{n_}은 decisions.md의 기록 줄이 아닙니다: {x.strip()[:40]}"); break

# --- 고친 파일 ---
r = harness_lib.run_py(root, ".claude/scripts/changed-files.py", root)
want = {nfc(x.strip()) for x in r.stdout.splitlines() if x.strip()}
got = {x for x in sec.get("이번 세션에서 고친 파일", []) if x.startswith("- ")}
if r.returncode or not want: bad.append("고친 파일을 뽑지 못했습니다(changed-files.py)")
elif got != want:
    bad.append("고친 파일 목록이 실제와 다릅니다. changed-files.py의 출력을 그대로 넣으세요: " + ", ".join(sorted(want ^ got)[:4]))

# --- 사용자의 말 ---
u = read(".claude/handoff/사용자지시.md")
ul = (u or "").splitlines(); n = len(ul)
saved = (read(".claude/state/ctx/user-lines") or "0").strip()
if saved.isdigit() and n < int(saved): bad.append(f"사용자지시.md가 {saved}줄에서 {n}줄로 줄었습니다. 사용자에게 알리세요(일부러 지웠으면 사용자가 .claude/state/ctx/user-lines를 지웁니다)")
lost = read(".claude/state/ctx/user-lost")
if lost: bad.append(f"사용자지시.md가 줄어든 적이 있습니다: {lost.strip().splitlines()[-1]}. 사용자에게 알리세요(확인한 뒤 사용자가 .claude/state/ctx/user-lost를 지웁니다)")
err = read(".claude/state/ctx/user-hook-err")
if err: bad.append(f"사용자의 말을 적지 못한 적이 있습니다: {err.strip().splitlines()[-1]}. 사용자에게 알리세요(그 말을 다시 받은 뒤 사용자가 .claude/state/ctx/user-hook-err를 지웁니다)")
sha = (read(".claude/state/ctx/user-sha") or "").split()
if len(sha) == 2 and sha[0].isdigit():
    try:
        with open(os.path.join(root, ".claude/handoff/사용자지시.md"), "rb") as f: raw = f.read(int(sha[0]))
    except FileNotFoundError: raw = b""
    if hashlib.sha256(raw).hexdigest() != sha[1]: bad.append("사용자지시.md의 앞부분이 훅이 적은 것과 다릅니다. 사용자에게 알리세요(사용자가 직접 고쳤으면 사용자가 .claude/state/ctx/user-sha를 지웁니다)")
tam = read(".claude/state/ctx/user-tamper")
if tam: bad.append(f"사용자지시.md의 앞부분이 바뀐 적이 있습니다: {tam.strip().splitlines()[-1]}. 사용자에게 알리세요(확인한 뒤 사용자가 .claude/state/ctx/user-tamper를 지웁니다)")
if u is not None:
    k = re.search(r"(\d+)\s*줄까지", rows.get("반영한 지시", ""))
    if not k: bad.append('"반영한 지시"에 "사용자지시.md N줄까지"가 없습니다')
    elif int(k.group(1)) > n: bad.append(f"반영한 지시가 {k.group(1)}줄까지라고 했는데 사용자지시.md는 {n}줄입니다")
    else:
        rest = [x for x in ul[int(k.group(1)):] if x.startswith("> ") and x[2:].strip()]
        ok = any(re.match(r"^[-*\s]*반영 안 한 지시\s*[:：]\s*\d+\s*(?:~\s*\d+\s*)?줄\s*[—\-:]\s*\S.{4,}", x) for x in sec.get("사용자 결정 대기", []))
        if rest and not ok: bad.append(f'사용자지시.md {int(k.group(1))+1}~{n}줄을 아직 반영하지 않았습니다. 반영하거나 5절에 "반영 안 한 지시: N~M줄 — 이유"를 적으세요')
# 기능 설명("사용자가 파일을 선택했을 때")은 사용자의 결정이 아니다. 4~7절은 막고, 다른 절은 알리기만 한다.
CLAIM = re.compile(r"사용자(?:가|께서|님이)\s[^.|]{0,40}?(?:정했|정함|정하셨|결정했|결정함|승인했|승인함|확정했|확정함|허락했|허락함|지시했|지시함|말했|말함|시켰|원했|선택했|골랐)(?!\s*(?:을|던)?\s*(?:때|경우|면|다면|는지|더라도|으면|다고))(?!을|던|는지|으면|다면)")
FIXED = re.compile(r"사용자\s*(?:결정|승인|지시)\s*[:：(]")
part = ""
for x in lines:
    m = re.match(r"^##\s+(\d+)\.", x)
    if m: part = m.group(1)
    if x.startswith("| 반영한 지시") or x.startswith("| 통과한 관문") or re.match(r"^[-*\s]*반영 안 한 지시", x): continue
    fixed = FIXED.search(x)
    if not fixed and not CLAIM.search(x): continue
    nums = [int(v) for v in re.findall(r"사용자지시(?:\.md)?\s*(\d+)\s*줄", x)]
    if not nums: (bad if fixed or part in ("4", "5", "6", "7") else note).append(f"사용자가 정했다는 말에 (사용자지시 N줄 \"그 말 일부\")가 없습니다: {x.strip()[:50]}")
    for v in nums:
        if not (1 <= v <= n and ul[v-1].startswith("> ") and ul[v-1][2:].strip()): bad.append(f"사용자지시.md {v}줄에는 사용자의 말이 없습니다: {x.strip()[:40]}")
norm = lambda s: re.sub(r"[\s>]+", " ", s).strip()
whole = norm(u or "")
for x in lines:
    for q in re.finditer(r"사용자[^\"“”|]{0,40}[:：]\s*[\"“]([^\"”]{4,})[\"”]", x):
        if norm(q.group(1)) not in whole: bad.append(f'사용자지시.md에 없는 말을 사용자의 말로 적었습니다: "{q.group(1)[:50]}"')

# --- 통과한 관문 ---
ap = {}
for x in (read(".claude/handoff/승인기록.md") or "").splitlines():
    v = [y.strip() for y in x.lstrip("- ").split("|")]
    if x.startswith("- ") and len(v) >= 3: ap[canon(v[1])] = v[2]
p = rows.get("통과한 관문", "")
for name in re.findall(r"(관문\s*[⓪①②③0-3]|설계\s*확인|성공\s*기준|제출 전|문제 확정)(?=[^·|]*?\d{4}-\d\d-\d\d)", p):
    if ap.get(canon(name)) != "승인": bad.append(f'승인 기록에 없는 관문을 통과했다고 적었습니다: {name}')

# --- 사라진 기록: 세션을 시작할 때부터 지금까지 커밋된 인계·쌓는 기록과 비교한다 ---
DEC = ".claude/state/decisions.md"
def at(rev, p):
    r = git("show", f"{rev}:{p}"); return nfc(r.stdout) if r.returncode == 0 else ""
start = (read(".claude/state/ctx/start-commit") or "").strip()
revs = []
if head:
    if re.fullmatch(r"[0-9a-f]{40}", start) and git("merge-base", "--is-ancestor", start, head).returncode == 0:
        revs = [start] + git("rev-list", "--first-parent", "--max-count=30", f"{start}..{head}", "--", ".claude/handoff/인계.md", DEC).stdout.split()
    else: revs = [head]
dec = read(DEC) or ""
flat = lambda s: re.sub(r"\s+", " ", s).strip()
have = {flat(x) for x in dec.splitlines()}
gone = dict.fromkeys(flat(x) for rev in revs for x in at(rev, DEC).splitlines()
                     if x.startswith(("|", "-")) and re.sub(r"[|\s:\-]", "", x) and flat(x) not in have)
for x in list(gone)[:3]: bad.append(f"decisions.md에서 줄이 지워지거나 바뀌었습니다: {x[:60]} → 되돌리고, 바뀐 것은 맨 아래에 [취소] 줄로 더하세요")
def grams(s):
    s = re.sub(r"[^0-9A-Za-z가-힣]", "", s); return {s[i:i+2] for i in range(len(s) - 1)}
pool = [grams(x) for x in lines + dec.splitlines() if x.strip()]
KEEP = ("지킬 조건", "사용자 결정 대기", "고객과 주고받을 것", "하지 말 것")
lostb = {}
for rev in revs:
    cur = None
    for x in re.sub(r"<!--.*?-->", "", at(rev, ".claude/handoff/인계.md"), flags=re.S).splitlines():
        m = re.match(r"^##\s+\d+\.\s*(.+?)\s*$", x)
        if m: cur = m.group(1); continue
        b = re.sub(r"^[\s\-*]+", "", x).strip()
        if re.match(r"^\(?L\d+\b", b): continue   # 기록의 줄 번호만 적은 것. 기록은 지울 수 없으므로 사라지지 않는다
        if not cur or not cur.startswith(KEEP) or len(b) < 6 or re.fullmatch(r"[|\s:\-]+", b) or re.match(r"^(없음|반영 안 한 지시)", b): continue
        want_ = grams(b)
        if want_ and max((len(want_ & p_) / len(want_) for p_ in pool), default=0) < 0.6: lostb[b] = cur
for b, k_ in list(lostb.items())[:12]:
    bad.append(f'앞 인계의 "{k_}"에 있던 것이 사라졌습니다: {b[:70]} → 인계에 그대로 두거나 decisions.md 맨 아래에 같은 글로 옮기세요(옮긴 뒤 인계에는 "L줄번호 짧은 이름"만). 끝난 일이면 "[끝남][주제] 그 내용 — 어디에 반영했는지"로 적으세요')
if len(lostb) > 12: bad.append(f"앞 인계에서 사라진 것이 {len(lostb) - 12}개 더 있습니다")
r = harness_lib.run_py(root, ".claude/scripts/records.py", "check")
if r.returncode not in (0, 1) or (r.returncode == 1 and not r.stdout.strip()): bad.append("기록 검사기(records.py)가 고장 났습니다. 사용자에게 알리세요")
bad += [x for x in r.stdout.splitlines() if x.strip()]
note += [x.replace("알림: ", "", 1) for x in r.stderr.splitlines() if x.strip()]
for x in lines:
    if re.search(r"(?<![\w가-힣.])/(?:private/)?(?:tmp|var/folders)/|scratchpad/", x) and "버려도 됨" not in x:
        bad.append(f'임시 폴더에만 있는 것을 적었습니다: {x.strip()[:50]} → 다시 쓸 것이면 tools/나 docs/로 옮기고, 아니면 그 줄에 "버려도 됨"이라고 적으세요')
note = list(dict.fromkeys(note))
for x in note: print("알림: " + x, file=sys.stderr)
if not bad:   # 통과할 때 남은 알림은 다음 세션의 시작글에 나온다
    p = os.path.join(root, ".claude/state/ctx/alerts"); os.makedirs(os.path.dirname(p), exist_ok=True)
    if note:
        with open(p, "w", encoding="utf-8") as f: f.write("\n".join(f"- {x[:120]}" for x in note[:3]) + (f"\n- 외 {len(note) - 3}개" if len(note) > 3 else "") + "\n")
    elif os.path.exists(p): os.remove(p)
print("\n".join(dict.fromkeys(bad)))
sys.exit(1 if bad else 0)
