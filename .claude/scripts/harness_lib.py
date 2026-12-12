"""하네스 검사들이 함께 쓰는 판정. 같은 규칙이 두 곳에서 갈라지지 않게 여기에만 둔다.
  git_handoff_ok     인계 "Git" 행의 커밋이 지금과 맞는지 (handoff-check.py, resume-check.py)
  next_files         인계 2절에 적은 파일이 있는지 (handoff-check.py는 막고, resume-check.py는 너그럽게 본다)
  lnum_refs          인계에 적은 decisions.md 줄 번호(L12, L12~L15) (handoff-check.py)
  app_match, scope_ok, scope_desc   서브에이전트 쓰기 범위 (protect.py가 막고, scope-check.py가 뒤에서 확인)
부르는 쪽은 python3 -I로 돌므로 sys.path에 이 폴더를 직접 넣고 import한다.
"""
import fnmatch, glob, os, re, subprocess, unicodedata

H = ".claude/handoff/인계.md"


def nfc(s):
    return unicodedata.normalize("NFC", s)


def _git(root, *a):
    return subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", *a], capture_output=True, text=True)


# ---------- 인계의 마지막 커밋 ----------
def git_handoff_ok(root, rev):
    """인계에 적은 커밋 rev(없으면 None: 커밋이 없던 때에 썼음)가 지금 HEAD와 맞는지 본다. (맞음, 이유)
    맞는 것: rev == HEAD. 또는 rev 뒤 커밋들이 일직선이고, 바로 다음 커밋이 인계.md를 바꿨고, 그 뒤 커밋은 인계.md만 바꿨다.
    (handoff-commit.py는 Git 행에 HEAD를 적은 뒤 작업과 인계를 한 커밋으로 만든다. 그 뒤 인계만 고친 커밋은 여러 개여도 된다.)"""
    head = _git(root, "rev-parse", "-q", "--verify", "HEAD").stdout.strip()
    if not head:
        return (rev is None, "커밋이 아직 없는데 마지막 커밋을 적었습니다" if rev else "")
    if rev is None:
        commits = _git(root, "rev-list", "--reverse", "--first-parent", "HEAD").stdout.split()
        full = None
    else:
        full = _git(root, "rev-parse", "-q", "--verify", rev + "^{commit}").stdout.strip()
        if not full:
            return False, f"없는 커밋입니다: {rev}"
        if full == head:
            return True, ""
        if _git(root, "merge-base", "--is-ancestor", full, head).returncode:
            return False, f"옛 커밋입니다: 인계는 {rev}, 지금은 {head[:7]}"
        commits = _git(root, "rev-list", "--reverse", f"{full}..{head}").stdout.split()
    old = f"옛 커밋입니다: 인계는 {rev or '없음'}, 지금은 {head[:7]}"
    if not commits or _git(root, "rev-list", "--merges", f"{full}..{head}" if full else head).stdout.strip():
        return False, old
    me = nfc(H)
    for i, c in enumerate(commits):
        files = {nfc(x) for x in _git(root, "diff-tree", "--root", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", c).stdout.split("\0") if x}
        if (i == 0 and me not in files) or (i > 0 and files - {me}):
            return False, old + (" (인계를 적은 뒤의 첫 커밋에 인계.md가 없습니다)" if i == 0 else f" (그 뒤 {c[:7]}에서 인계.md 말고 다른 파일이 바뀌었습니다)")
    return True, ""


def handoff_rev(git_row):
    """인계 "Git" 행에서 (커밋, 없음이라고 적었나)를 꺼낸다."""
    c = re.search(r"(?<![0-9A-Za-z])([0-9a-f]{7,40})(?![0-9A-Za-z])", git_row)
    none = bool(re.search(r"마지막 커밋\s*[:：]\s*`?없음", git_row))
    return (c.group(1) if c else None), none


# ---------- 인계 2절의 파일 ----------
KNOWN = r"(\.(md|txt|py|tsx?|jsx?|mjs|json|jsonl|ya?ml|sql|sh|css|html?|toml|env|conf|csv|tsv|xlsx?|pdf|png|jpe?g|svg|lock|ini|zip|tar|t?gz|docx?|pptx?|hwpx?|drawio)|/)$"   # user.role 같은 것은 파일이 아니다. records.py의 KNOWN(10절)과 확장자를 같게 둔다(harness-test.sh가 본다)


def _search(root, name, ignore):
    out = []
    for d, ds, fs in os.walk(root):
        ds[:] = [x for x in ds if x != ".git" and x not in ignore]
        for x in fs + ds:
            if nfc(x) == nfc(name):
                out.append(nfc(os.path.relpath(os.path.join(d, x), root)))
                if len(out) > 5:
                    return out
    return out


def next_files(root, text, ignore=()):
    """2절 글의 백틱 안 파일을 하나씩 판정한다. [(적은 것, 판정, 찾은 곳)].
    판정: 있음 · 새 파일 · 이름만(한 곳에서 찾음) · 여럿(여러 곳에서 찾음) · 없음 · 맞는 파일 없는 글롭"""
    out = []
    for p, new in re.findall(r"`([^`\s]+\.[A-Za-z0-9]+|[^`\s]+/)`(\s*\(새 파일\))?", text or ""):
        if p.startswith("-") or not re.search(KNOWN, p, re.I):
            continue
        if re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", p):
            continue                               # https://… 같은 주소
        if new:
            out.append((p, "새 파일", "")); continue
        q = os.path.expanduser(p)
        isglob = any(ch in p for ch in "*?[")
        if q.startswith("/") and not p.startswith("~"):
            under = lambda base: (os.path.realpath(q) + "/").startswith(os.path.realpath(base).rstrip("/") + "/")
            if not (under(root) or under(os.path.expanduser("~"))) and not (glob.glob(q) if isglob else os.path.exists(q)):
                continue                           # /api/bins/ 같은 주소는 파일이 아니다
        full = q if os.path.isabs(q) else os.path.join(root, q)
        if isglob:
            out.append((p, "있음" if glob.glob(full) else "맞는 파일 없는 글롭", "")); continue
        if os.path.exists(full):
            out.append((p, "있음", "")); continue
        if "/" not in p.rstrip("/") and not os.path.isabs(q):
            hit = _search(root, p.rstrip("/"), set(ignore))
            if len(hit) == 1:
                out.append((p, "이름만", hit[0])); continue
            if hit:
                out.append((p, "여럿", ", ".join(hit[:3]))); continue
        out.append((p, "없음", ""))
    return out


# ---------- 인계에 적은 decisions.md 줄 번호 ----------
LNUM = re.compile(r"(?<![A-Za-z0-9_:/.])L(\d+)(?:\s*[~\-–]\s*L?(\d+))?(?![A-Za-z0-9_])")


def lnum_refs(text):
    """[(처음, 끝)]. 파일:L10, docs/L1.md, URL3 같은 것은 빼고 본다."""
    return [(int(a), int(b or a)) for a, b in LNUM.findall(text or "")]


# ---------- 서브에이전트 쓰기 범위 ----------
FIXED_ROLES = ("backend-dev", "frontend-dev", "qa")
REPORTS = ".claude/state/reports/"


def app_match(r, app):
    """r(저장소 기준 상대 경로, NFC)이 앱 코드인가. app은 harness.json의 app."""
    if r is None or r.startswith(".claude/"):
        return False
    for a in app:
        a = nfc(a)
        if a.endswith("/"):
            if r == a.rstrip("/") or r.startswith(a):
                return True
        elif fnmatch.fnmatch(r, a) or ("/" not in a and fnmatch.fnmatch(os.path.basename(r), a)):
            return True
    return False


def _inside(r, allow):
    return any(r == nfc(s) or (s.endswith("/") and r.startswith(nfc(s))) for s in allow)


def scope_ok(agent, r, scope, app, how=""):
    """서브에이전트가 r에 써도 되나. agent가 없으면(메인 세션) 또는 r이 저장소 밖(None)이면 참.
    scope에 있는 담당: 그 목록과 보고서 폴더. 이 프로젝트에서 안 쓰는 고정 담당(backend-dev·frontend-dev·qa): 모두 막음.
    그 밖의 에이전트(general-purpose 등): scope에 "기타"가 있으면 그 목록과 보고서 폴더,
      없으면 앱 코드·.claude/(보고서 폴더 제외)·CLAUDE.md만 막는다."""
    if not agent or r is None:
        return True
    if agent in scope:
        if r.startswith(REPORTS):
            return True
        if how == "mkdir" and any(r == nfc(s).rstrip("/") for s in scope[agent]):
            return True                                   # 범위 폴더 자체는 만들기만
        return _inside(r, scope[agent])
    if agent in FIXED_ROLES:
        return False
    if r.startswith(REPORTS):
        return True
    if "기타" in scope:
        return _inside(r, scope["기타"]) or (how == "mkdir" and any(r == nfc(s).rstrip("/") for s in scope["기타"]))
    return not (app_match(r, app) or r in (".claude", "CLAUDE.md") or r.startswith(".claude/"))


def scope_desc(agent, scope):
    if agent in scope:
        return f"범위: {', '.join(scope[agent]) or '없음'} + {REPORTS}"
    if agent in FIXED_ROLES:
        return "이 프로젝트에서 쓰지 않는 담당입니다(harness.json의 scope에 없음)"
    if "기타" in scope:
        return f'그 밖의 에이전트 범위(harness.json scope의 "기타"): {", ".join(scope["기타"]) or "없음"} + {REPORTS}'
    return f'그 밖의 에이전트는 앱 코드(harness.json의 app), .claude/({REPORTS} 말고), CLAUDE.md에 쓰지 않습니다. 넓히려면 harness.json scope에 "기타"를 적습니다'


# ---------- 훅과 스크립트가 함께 쓰는 도구 (셸의 jq·tail·ps·mkdir 잠금을 대신한다) ----------
import json, sys, time


def root_of(file):
    """.claude/hooks/x.py나 .claude/scripts/x.py의 __file__ → 저장소 루트(실제 경로)."""
    return os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(file)), "..", ".."))


def utf8_stdio():
    """출력을 UTF-8로 고정한다(훅은 로캘이 없는 환경에서 돌 수 있다)."""
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass


def emit(obj):
    """훅이 Claude Code에 돌려주는 JSON을 표준 출력에 쓴다(한글 그대로, jq -n과 같은 모양)."""
    utf8_stdio()
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def compact(obj):
    """파일에 적는 한 줄 JSON(jq -c와 같은 모양)."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def read_text(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f: return f.read()
    except OSError:
        return default


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return default


def tail_lines(path, n):
    """파일의 마지막 n줄(큰 대화 기록을 통째로 읽지 않는다). 못 읽으면 []."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end, block, data = f.tell(), 65536, b""
            while end > 0 and data.count(b"\n") <= n:
                step = min(block, end)
                end -= step; f.seek(end); data = f.read(step) + data
    except OSError:
        return []
    return [x.decode("utf-8", "replace") for x in data.splitlines()[-n:]]


def tail_json(path, n):
    """마지막 n줄 가운데 JSON 객체인 줄만(깨진 줄은 건너뛴다)."""
    out = []
    for x in tail_lines(path, n):
        try: d = json.loads(x)
        except ValueError: continue
        if isinstance(d, dict): out.append(d)
    return out


def last_usage(path, n=400, main=True):
    """대화 기록의 마지막 응답에서 (컨텍스트 토큰, 모델, effort)를 꺼낸다. 없으면 None·"".
    토큰 = input + cache_read + cache_creation. main이면 서브에이전트 줄(isSidechain)은 뺀다."""
    tok, model, effort = None, "", ""
    for d in tail_json(path, n):
        if d.get("type") != "assistant" or (main and d.get("isSidechain") is True): continue
        m = d.get("message") if isinstance(d.get("message"), dict) else {}
        u = m.get("usage")
        if isinstance(u, dict):
            try: tok = int(sum((u.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")))
            except (TypeError, ValueError): pass
        if m.get("model"): model = str(m["model"])
        e = d.get("effort") or m.get("effort")
        if e: effort = str(e)
    return tok, model, effort


def conf_num(root, key, default=None):
    """.claude/hooks/ctx.conf의 KEY=숫자(마지막 줄 기준). 그 값이 1 이상의 바른 숫자가 아니면 default."""
    v = ""
    for x in read_text(os.path.join(root, ".claude/hooks/ctx.conf")).splitlines():
        m = re.match(rf"^{re.escape(key)}=([0-9]*)\s*$", x)
        if m: v = m.group(1)
    return int(v) if re.fullmatch(r"[1-9][0-9]*", v) else default


def status_word(root):
    """.claude/state/status 첫 줄의 첫 낱말(` 와 * 는 지운다). 없으면 ""."""
    lines = read_text(os.path.join(root, ".claude/state/status")).splitlines()
    return ((lines[0].replace("`", "").replace("*", "").split() or [""])[0]) if lines else ""


def _ps(field, pid):
    try: return subprocess.run(["ps", "-o", f"{field}=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    except OSError: return ""


def pname(pid):
    """프로세스 이름(경로와 맨 앞 - 는 뗀다). 없으면 ""."""
    n = _ps("comm", pid).rsplit("/", 1)[-1]
    return n[1:] if n.startswith("-") else n


def ppid(pid):
    v = _ps("ppid", pid)
    return int(v) if v.isdigit() else 0


def alive(pid):
    try: os.kill(int(pid), 0)
    except (OSError, ValueError, TypeError): return False
    return True


SHELLS = ("sh", "bash", "zsh", "dash", "ksh", "fish", "")


def take_lock(path):
    """폴더 잠금(path/pid). 잡았으면 None, 살아 있는 다른 프로세스가 쥐고 있으면 그 pid(글자)."""
    import shutil
    try: os.mkdir(path)
    except FileExistsError:
        op = read_text(os.path.join(path, "pid")).strip()
        if not op:
            time.sleep(2); op = read_text(os.path.join(path, "pid")).strip()   # 다른 실행기가 막 만든 잠금일 수 있다
        if op.isdigit() and alive(op): return op
        shutil.rmtree(path, ignore_errors=True); os.mkdir(path)
    with open(os.path.join(path, "pid"), "w") as f: f.write(f"{os.getpid()}\n")
    return None


def release_lock(path):
    import shutil
    shutil.rmtree(path, ignore_errors=True)


def run_py(root, rel, *args, **kw):
    """하네스의 다른 스크립트를 같은 파이썬으로 실행한다. rel은 저장소 기준 경로(.claude/scripts/x.py)."""
    kw.setdefault("capture_output", True); kw.setdefault("text", True); kw.setdefault("errors", "replace")
    return subprocess.run([sys.executable, "-I", os.path.join(root, rel), *args], **kw)


# ---------- 팀 방식 (harness.json에 team 절이 있을 때만 쓴다. 없으면 아래 함수는 불리지 않는다) ----------
# 작업 브랜치 안은 1인용 그대로다. 여기에는 "지금 써도 되는 상태인가", "이 작업이 바꿔도 되는 파일인가" 같은 판정만 모은다.
# 훅(protect.py 등), task.py, team-check.py(PR 검사)가 같은 함수를 쓴다. 설명은 .claude/docs/team.md.
import hashlib

BRANCH = re.compile(r"(feat|common)/([a-z0-9][a-z0-9_-]{0,39})")
KIND_KO = {"feat": "기능", "common": "공통"}
TASKS, LOCAL, CTX_TASK = ".claude/tasks/", ".claude/local/", ".claude/state/ctx/task"
REC_DIRS = (".claude/handoff/", ".claude/state/", ".claude/reviews/")
REC_FIXED = tuple(nfc(x) for x in (".claude/handoff/_양식.md", ".claude/handoff/_성공기준.md", ".claude/state/.gitignore"))   # 기록 자리에 있지만 하네스 파일이다
HARNESS_FILES = ("CLAUDE.md", ".claude/settings.json", ".claude/settings.local.json", ".claude/harness.json", ".claude/docs/", ".claude/hooks/",
                 ".claude/scripts/", ".claude/agents/", ".claude/prompts/", ".claude/dashboard/") + REC_FIXED
SHARED_DEFAULT = tuple(nfc(x) for x in ("요구사항.md", "설계.md", "설계_프로젝트구조.md", "설계_요약.md", "성공기준.md"))
SHARED_MUST = tuple(nfc(x) for x in ("요구사항.md", "설계_요약.md"))
DESIGN_DOCS = tuple(nfc(x) for x in ("설계.md", "설계_프로젝트구조.md", "설계_요약.md"))
REQ, SUMMARY, GOALS = nfc("요구사항.md"), nfc("설계_요약.md"), nfc("성공기준.md")
GATES = ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")
TEAM_APPROVE = {"feat": ("관문 ①", "관문 ②"), "common": ()}     # 작업 브랜치에서 받는 승인 말(그 밖의 것은 공통 작업 PR의 승인으로 한다)
GH_LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")


def canon(s):
    """'성공기준', '관문 0'처럼 쳐도 같은 이름으로 본다(protect.py·record-user.py와 같은 규칙)."""
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", nfc(s)))
    return {x.replace(" ", ""): x for x in GATES}.get(k, nfc(s).strip())


def team(root, conf=None):
    """harness.json의 team 절(기본값을 채운 것). 없으면 None = 1인용."""
    c = conf if conf is not None else read_json(os.path.join(root, ".claude/harness.json"))
    t = c.get("team") if isinstance(c, dict) else None
    if not isinstance(t, dict): return None
    out = dict(t)
    out["base"] = t["base"] if isinstance(t.get("base"), str) and t.get("base") else "main"
    sh = t.get("shared")
    out["shared"] = [nfc(x) for x in sh] if isinstance(sh, list) and sh and all(isinstance(x, str) for x in sh) else list(SHARED_DEFAULT)
    return out


def team_problems(t):
    """team 절이 틀린 곳(글 목록). setup.py와 PR 검사(C12)가 함께 쓴다."""
    if not isinstance(t, dict): return ["team 절이 없거나 모양이 틀렸습니다"]
    bad = []
    for k, ko in (("maintainer", "관리인"), ("deputy", "대리 승인자")):
        if not isinstance(t.get(k), str) or not GH_LOGIN.fullmatch(t[k]): bad.append(f"team.{k}에 {ko}의 GitHub 로그인을 적으세요")
    if not bad and t["maintainer"].lower() == t["deputy"].lower(): bad.append("team.maintainer와 team.deputy는 서로 다른 사람이어야 합니다")
    b = t.get("base", "main")
    if not isinstance(b, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", b): bad.append("team.base에 기본 브랜치 이름을 적으세요(예: main)")
    sh = t.get("shared", list(SHARED_DEFAULT))
    if not isinstance(sh, list) or not all(isinstance(x, str) and x and not x.startswith(("/", "~")) and ".." not in x.split("/") for x in sh):
        bad.append("team.shared는 저장소 기준 경로의 목록으로 적으세요")
    else:
        bad += [f"team.shared에 {m}가 있어야 합니다" for m in SHARED_MUST if m not in [nfc(x) for x in sh]]
    return bad


def codeowners_ok(text, t):
    """CODEOWNERS의 모든 규칙 줄의 소유자가 관리인과 대리 승인자 두 사람뿐이고, 모든 파일(*) 규칙이 있는가."""
    want, star, rules = {"@" + t["maintainer"].lower(), "@" + t["deputy"].lower()}, False, 0
    for x in (text or "").splitlines():
        v = x.split("#", 1)[0].split()
        if not v: continue
        rules += 1
        if want != {y.lower() for y in v[1:]}: return False     # 두 사람만(다른 사람이 끼면 그 사람의 승인으로도 통과하게 된다)
        star = star or v[0] == "*"
    return star and rules > 0


def git_dir(root):
    """.git 폴더의 절대 경로(.git이 파일인 worktree도 된다). 못 찾으면 ""."""
    return _git(root, "rev-parse", "--absolute-git-dir").stdout.strip()


def merging(root):
    g = git_dir(root)
    return bool(g) and os.path.exists(os.path.join(g, "MERGE_HEAD"))


def branch(root):
    """지금 브랜치 이름. 브랜치가 아니면(detached HEAD) ""."""
    return _git(root, "symbolic-ref", "-q", "--short", "HEAD").stdout.strip()


def user_name(root):
    """git config user.name(승인 줄에 적는 이름. 권한 판정에는 쓰지 않는다). 칸을 깨는 글자는 뺀다."""
    return re.sub(r"[|\r\n]", " ", _git(root, "config", "--get", "user.name").stdout.strip())[:40] or "이름 없음"


def task_of(br):
    """브랜치 이름 → (종류, 이름, 작업 이름). 작업 브랜치가 아니면 None."""
    m = BRANCH.fullmatch(br or "")
    return (m.group(1), m.group(2), f"{m.group(1)}-{m.group(2)}") if m else None


def task_dir(task):
    return f"{TASKS}{task}/"


def show(root, rev, path):
    """그 커밋의 파일 내용(bytes). 없으면 None."""
    r = subprocess.run(["git", "-C", root, "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def task_meta(root, task, rev=None):
    """task.json(dict). rev를 주면 그 커밋의 것. 없거나 깨졌으면 None."""
    p = task_dir(task) + "task.json"
    if rev is None: d = read_json(os.path.join(root, p))
    else:
        raw = show(root, rev, p)
        try: d = json.loads(raw.decode("utf-8")) if raw is not None else None
        except ValueError: d = None
    return d if isinstance(d, dict) else None


def is_record(r):
    """작업 기록 파일의 자리인가(.claude/handoff·state·reviews 아래에서 하네스 고정 파일을 뺀 것)."""
    return r.startswith(REC_DIRS) and r not in REC_FIXED


def doc_ready(data, name=""):
    """문서가 있고, 비어 있지 않고, 채우지 않은 표시가 없다([채움]. 성공기준.md는 [정함]도). 안내 글(<!-- -->)은 빼고 본다."""
    if not data or not data.strip(): return False
    t = re.sub(r"<!--.*?-->", "", data.decode("utf-8", "replace"), flags=re.S)
    if not t.strip(): return False                   # 안내 글뿐인 문서
    return "[채움]" not in t and not (os.path.basename(nfc(name)) == GOALS and "[정함]" in t)


def on_base(root, t, path, rev=None):
    """"main에 있다": 그 파일이 base에 있고 다 채워져 있다. rev를 안 주면 origin/<base>(마지막 fetch 기준)."""
    return doc_ready(show(root, rev or f"origin/{t['base']}", path), path)


def base_approvals(root, t, kind, rev=None):
    """main의 문서로 정해지는 승인: [(이름, 지문)]. 지문이 None이면 승인되지 않은 것이다.
    요구사항·설계 문서는 관리인이 승인한 PR로만 main에 들어가므로 main에 있으면 승인된 것으로 본다(공통 작업에는 관문 ⓪만 적는다)."""
    rev = rev or f"origin/{t['base']}"
    req = on_base(root, t, REQ, rev)
    out = [("관문 ⓪", "없음" if req else None)]
    if kind == "feat":
        s = show(root, rev, SUMMARY)
        out.append(("설계 확인", hashlib.sha256(s).hexdigest()[:16] if req and doc_ready(s, SUMMARY) else None))
        out.append(("성공 기준", "없음" if on_base(root, t, GOALS, rev) else None))
    return out


def approval_state(text):
    """승인기록.md의 글 → {이름: 칸 목록[시각, 이름, 승인·취소, 지문, 세션, (승인자)]}. 이름마다 마지막 줄."""
    out = {}
    for x in (text or "").splitlines():
        c = [y.strip() for y in x.lstrip("- ").split("|")]
        if x.startswith("- ") and len(c) >= 4: out[canon(c[1])] = c
    return out


def writable_state(root, sid=None, t=None):
    """팀 방식에서 지금 이 작업 트리에 써도 되는가. (참·거짓, 이유, 정보)
    1인용이면 늘 참. sid를 주면 훅에 들어온 세션이 이 작업의 세션(ctx/current-session)인지도 본다
    (session-start.py는 그 파일을 새로 쓰는 쪽이라 sid 없이 부른다)."""
    t = t if t is not None else team(root)
    if not t: return True, "", {}
    br = branch(root)
    info = {"branch": br, "base": t["base"]}
    TS = "터미널에서 `.claude/scripts/task.py"
    if br == t["base"]: return False, f"{br}에서는 작업하지 않습니다. {TS} start <브랜치>`로 작업을 시작하세요", info
    k = task_of(br)
    meta = task_meta(root, k[2]) if k else None
    if meta is None: return False, f"이 브랜치는 작업이 아닙니다({br or '브랜치가 아닌 상태'}). `task.py start`로 만든 브랜치에서 작업하세요", info
    info.update(kind=k[0], name=k[1], task=k[2], meta=meta)
    if meta.get("finished"): return False, f"끝낸 작업입니다. 고치려면 {TS} reopen`을 실행하세요", info
    cur = read_text(os.path.join(root, CTX_TASK)).strip()
    if cur != br: return False, f"개인 상태가 다른 작업({cur or '없음'})의 것입니다. {TS} switch {br}`로 옮기고 새 세션을 시작하세요", info
    if sid:
        cs = read_text(os.path.join(root, ".claude/state/ctx/current-session")).strip()
        if cs != sid: return False, "이 세션은 지금 작업의 세션이 아닙니다(세션이 열린 채 작업이 바뀌었거나 다른 창이 열려 있습니다). 새 세션을 시작하세요", info   # 비어 있어도 막는다(작업을 만들기 전에 열어 둔 세션)
    return True, "", info


def base_records(root, rev):
    """rev에 추적돼 있는 작업 기록(인계·승인 기록·검토 결과·보고서). 팀 방식의 base에는 없어야 한다(1인용 때의 것이 남으면 모든 작업 브랜치에 들어온다)."""
    got = _git(root, "-c", "core.quotepath=false", "ls-tree", "-r", "--name-only", "-z", rev, "--", ".claude/handoff", ".claude/reviews", ".claude/state/reports").stdout
    return [x for x in (nfc(y) for y in got.split("\0") if y) if x not in REC_FIXED and not x.endswith("/.gitkeep")]


def is_shared(r, t):
    """공유 문서인가. team.shared의 항목이 /로 끝나면 그 폴더 안의 것 모두."""
    return _inside(r, t["shared"]) or any(s.endswith("/") and r == nfc(s).rstrip("/") for s in t["shared"])   # 폴더 그 자체도(mkdir)


def path_class(r, t, conf):
    """팀 규칙에서 본 경로의 갈래: local · task · harness · record · claude · shared · github · gitmeta · source · code"""
    if r == LOCAL.rstrip("/") or r.startswith(LOCAL): return "local"
    if r == TASKS.rstrip("/") or r.startswith(TASKS): return "task"
    if _inside(r, HARNESS_FILES): return "harness"
    if is_record(r): return "record"
    if r == ".claude" or r.startswith(".claude/"): return "claude"
    if is_shared(r, t): return "shared"
    if r == ".github" or r.startswith(".github/"): return "github"
    if r in (".gitignore", ".gitattributes"): return "gitmeta"
    src = [nfc(x).rstrip("/") for k in ("protected", "source_files") for x in (conf.get(k) or []) if isinstance(x, str) and x]
    if any(r == s or r.startswith(s + "/") for s in src): return "source"
    return "code"


COMMON_OK = ("harness", "shared", "github", "gitmeta", "source")


def kind_allows(kind, r, t, conf):
    """이 종류의 작업이 r을 바꿔도 되는가(기록 파일과 작업 폴더는 부르는 쪽이 따로 본다). (참·거짓, 문구)
    기능(feat): 코드만. 공통(common): 공유 문서·harness.json·하네스 파일·.github/·.gitignore·.gitattributes·원본 자료(protected, source_files)만."""
    c = path_class(r, t, conf)
    if kind == "feat":
        return (True, "") if c == "code" else (False, "기능 작업에서는 바꿀 수 없는 파일입니다. 공통 작업 PR로 올리세요")
    return (True, "") if c in COMMON_OK else (False, "공통 작업에서는 문서·설정만 바꿉니다")


def task_scope_ok(r, scope, task, how=""):
    """작업 범위(task.json의 scope) 안인가. 범위가 비었으면 제한이 없다. 기록 파일과 자기 작업 폴더는 늘 된다.
    mkdir은 범위 폴더 자신과 그 위 폴더도 만들 수 있다(아직 없는 범위 폴더를 만드는 일)."""
    sc = [x for x in scope if isinstance(x, str)]
    if any(nfc(s).rstrip("/") == r for s in sc): return True                                   # 범위 폴더 자신(지우거나 옮길 때 안의 파일은 따로 본다)
    if how == "mkdir" and any(nfc(s).startswith(r.rstrip("/") + "/") for s in sc): return True
    return not scope or is_record(r) or r.startswith(task_dir(task)) or _inside(r, sc)


def findings_ok(a, b):
    """검토 결과 a의 지적이 지적 표 b에 빠짐없이 있고 처리가 적혀 있는가. (걸린 것의 목록, 지적 수, 처리별 개수)
    검토 결과: "### 지적 N" 제목과 마지막 "지적 합계: N" 줄.  지적 표: | 번호 | 문제 | 심각도 | 처리 | 이유 | 원문 위치 |"""
    want = [int(x) for x in re.findall(r"^#{2,4}\s*지적\s*(\d+)", a, re.M)]
    m = re.search(r"지적 합계\s*[:：]\s*(\d+)", a); bad = []
    if not m: bad.append("검토 결과에 '지적 합계'가 없습니다. 직접 세어 확인하세요")
    elif int(m.group(1)) != len(set(want)): bad.append(f"검토 결과의 지적 합계({m.group(1)})와 제목 수({len(set(want))})가 다릅니다")
    rows, how = {}, {}
    for x in b.splitlines():
        c = [y.strip() for y in x.strip().strip("|").split("|")]
        if x.strip().startswith("|") and len(c) >= 6 and re.fullmatch(r"(?:지적\s*)?\d+", c[0]): rows[int(re.sub(r"\D", "", c[0]))] = c
    for n in sorted(set(want)):
        if n not in rows: bad.append(f"지적 {n}이 표에 없습니다"); continue
        c = rows[n]
        if c[3] not in ("고침", "사용자가 정함", "버림"): bad.append(f"지적 {n}의 처리는 고침·사용자가 정함·버림 중 하나여야 합니다: {c[3] or '빈칸'}")
        else: how[c[3]] = how.get(c[3], 0) + 1
        if not c[4]: bad.append(f"지적 {n}의 이유가 비었습니다")
        if not c[5]: bad.append(f"지적 {n}의 원문 위치가 비었습니다")
    return bad, len(set(want)), how


def changed_after(root, rev, head, base, task):
    """검토 커밋 rev 뒤로 head까지 이 브랜치가 코드를 바꿨는가. (바꾸지 않았으면 참, 이유)
    rev에서 head까지 이 브랜치 줄기(첫 부모)의 커밋을 하나씩 본다.
      보통 커밋: 바꾼 경로가 모두 기록 파일이나 자기 작업 폴더여야 한다.
      병합 커밋: base를 병합한 것이어야 하고, Git이 충돌 없이 자동으로 만든 병합 결과(merge-tree)와 기록 파일·작업 폴더 밖에서 같아야 한다.
    main을 깨끗하게 병합한 것만으로는 걸리지 않고, 코드 수정·충돌 해결·병합에 섞은 수정은 걸린다. Git 2.38 이상이 필요하다."""
    full = _git(root, "rev-parse", "-q", "--verify", rev + "^{commit}").stdout.strip()
    if not full: return False, f"없는 검토 커밋입니다: {rev}"
    if full not in _git(root, "rev-list", "--first-parent", head).stdout.split(): return False, f"검토 커밋 {rev[:7]}이 이 브랜치의 줄기에 없습니다"
    own = lambda p: is_record(p) or p.startswith(task_dir(task))
    names = lambda *a: [nfc(x) for x in _git(root, *a).stdout.split("\0") if x]
    for c in _git(root, "rev-list", "--first-parent", f"{full}..{head}").stdout.split():
        ps = _git(root, "rev-list", "--parents", "-n", "1", c).stdout.split()[1:]
        if len(ps) <= 1:
            hit = [p for p in names("diff-tree", "--root", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", c) if not own(p)]
            if hit: return False, f"검토 뒤 커밋 {c[:7]}에서 바뀜: {hit[0]}"
        elif len(ps) == 2:
            if _git(root, "merge-base", "--is-ancestor", ps[1], base).returncode: return False, f"병합 커밋 {c[:7]}이 base가 아닌 것을 병합했습니다"
            r = _git(root, "merge-tree", "--write-tree", ps[0], ps[1])
            tree = (r.stdout.splitlines() or [""])[0].strip()
            if r.returncode or not re.fullmatch(r"[0-9a-f]{40,64}", tree): return False, f"병합 커밋 {c[:7]}에서 충돌을 풀었습니다(검토 뒤 코드가 바뀜)"
            hit = [p for p in names("diff", "--name-only", "--no-renames", "-z", tree, c) if not own(p)]
            if hit: return False, f"병합 커밋 {c[:7]}에 다른 수정이 섞였습니다: {hit[0]}"
        else:
            return False, f"부모가 셋 이상인 병합 커밋입니다: {c[:7]}"
    return True, ""
