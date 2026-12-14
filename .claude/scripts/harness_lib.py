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


# ---------- 지적표 대조 (findings-check.py, 부가 기능의 PR 검사) ----------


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


# ---------- 부가 기능 연결 ----------
# 1인용에는 부가 기능이 없다. 부가 기능(팀 방식 등)은 .claude/scripts/harness_ext.py 하나로 들어오고, 훅과 스크립트는 아래 ext()가 돌려준 모듈의
# 정해진 함수만 부른다(연결 지점 목록은 harness_ext.py 머리글에 있다). 이 파일이 없으면 ext()는 None이고 연결 지점은 아무 일도 하지 않는다.
# 부가 기능이 있어야 하는데 없거나(harness.json에 그 절만 있음) 읽지 못하면(파일이 깨짐) 그 규칙이 꺼진 채로 일하게 되므로,
# ext()가 "쓸 수 없는 상태"로만 답하는 대역(ExtBlocked)을 돌려줘 모든 연결 지점이 멈추는 쪽으로 간다.
EXT_FILE = ".claude/scripts/harness_ext.py"
EXT_KEYS = {"team": "팀 부가 기능(claude-code-harness-team)"}   # harness.json의 이 절은 그 부가 기능이 설치돼 있어야 뜻이 있다
EXT_GIT_RO = {"status", "diff", "log", "show", "ls-files", "ls-tree", "rev-parse", "rev-list", "blame", "grep", "cat-file", "describe", "shortlog",
              "merge-base", "diff-tree", "name-rev", "show-ref", "for-each-ref", "check-ignore", "version"}
EXT_API = ("LABEL", "active", "state", "protect", "approval", "session_head", "head_part", "changed_files", "record_skip", "scope_fn",
           "private_dirs", "review_exclude", "before_commit", "setup_problems", "setup_apply", "setup_notes")   # 부가 기능이 갖춰야 하는 것
_EXT, _EXT_ERR = {}, {}


def ext_module(root):
    """설치돼 있는 부가 기능의 모듈(켜져 있는지는 보지 않는다). 없거나 읽지 못하면 None(읽지 못한 이유는 ext_missing이 알린다)."""
    if root in _EXT: return _EXT[root]
    m, p = None, os.path.join(root, EXT_FILE)
    if os.path.isfile(p):
        import importlib.util
        d = os.path.dirname(p)
        if d not in sys.path: sys.path.insert(0, d)
        try:
            spec = importlib.util.spec_from_file_location("harness_ext", p)
            m = importlib.util.module_from_spec(spec); sys.modules["harness_ext"] = m
            spec.loader.exec_module(m)
            lack = [n for n in EXT_API if not hasattr(m, n)]
            if lack: raise AttributeError("없는 것: " + ", ".join(lack))
        except Exception as e:                       # 문법 오류, 함께 있어야 할 파일이 없음, 빈 파일 …
            m = None; sys.modules.pop("harness_ext", None)
            _EXT_ERR[root] = f"부가 기능 파일({EXT_FILE})을 읽지 못했습니다({type(e).__name__}: {e}). 부가 기능을 다시 설치하거나 떼어 내세요"
    _EXT[root] = m
    return m


def ext_missing(root, conf=None):
    """부가 기능이 있어야 하는데 쓸 수 없으면 알릴 글, 아니면 ''.
    ① harness.json에 부가 기능의 절(team …)이 있는데 그 부가 기능이 설치돼 있지 않다  ② 설치된 부가 기능 파일을 읽지 못한다."""
    c = conf if conf is not None else read_json(os.path.join(root, ".claude/harness.json"))
    if os.path.isfile(os.path.join(root, EXT_FILE)):
        ext_module(root)
        if root in _EXT_ERR: return _EXT_ERR[root]
        # ③ 부가 기능이 설치돼 있는데 설정을 읽지 못하면 켜져 있는지 알 수 없다: 꺼진 것으로 치지 않는다
        return "" if isinstance(c, dict) else ".claude/harness.json을 읽지 못해 부가 기능이 켜져 있는지 알 수 없습니다. harness.json을 고친 뒤 .claude/scripts/setup.py --check로 확인하세요"
    if not isinstance(c, dict): return ""            # 부가 기능이 없는 1인용: 설정이 깨진 것은 보호 훅이 따로 막는다(훅 고장)
    need = [v for k, v in EXT_KEYS.items() if k in c]
    return f"harness.json에 {', '.join(k for k in EXT_KEYS if k in c)} 절이 있는데 {need[0]}이 설치돼 있지 않습니다. 부가 기능을 설치하거나 그 절을 지우세요" if need else ""


class ExtBlocked:
    """부가 기능의 대역: 모든 연결 지점에서 "지금은 쓸 수 없다"고 답한다(쓰기·커밋·기록·실행이 멈추고 이유를 알린다. 읽기는 된다).
    부가 기능 자신도 설정이 틀려 규칙을 돌릴 수 없을 때 ext_blocked(이유)로 이것을 쓴다."""
    LABEL = "부가 기능"

    def __init__(self, why): self.why = why
    def active(self, root, conf=None): return True
    def state(self, root, sid=None): return False, self.why, {}

    def protect(self, P):
        why = self.why

        class Rules:
            sid = ""
            def write(self, r, how): P.block(f"{why} ({how}: {r})")
            def read(self, r, kind): pass
            def reads(self, name, args, cwd): pass
            def command(self, name, args, assigns, cwd):
                if (name == "git" and any(a.startswith("GIT_") for a in assigns)) or (name in ("export", "declare", "typeset", "readonly") and any(a.startswith("GIT_") for a in args)):
                    P.block(f"{why} (그때까지 git에 GIT_… 환경변수를 주지 않습니다)")
            def git(self, sub, rest, gopt, gcwd, agent):
                # 읽기뿐인 하위 명령만, 전역 옵션(-C 말고)과 파일을 쓰거나 명령을 띄우는 옵션(--output, grep -O) 없이
                if (sub not in EXT_GIT_RO or any(o != "-C" for o in gopt)
                        or any((a.startswith("--o") and a != "--oneline") or (a.startswith("-") and not a.startswith("--") and "O" in a) for a in rest)):
                    P.block(f"{why} (git {sub}. 그때까지 git은 옵션이 단순한 status·diff·log·show 같은 읽기만 됩니다)")
            def tree(self, p, cwd, how): pass
            def design_closed(self): return why
            def app_closed(self, st, h): return why
        return Rules()

    def approval(self, root, info, name, kind, via="chat"): return False, self.why, ""
    def session_head(self, root, okay, why, info):
        return (f"!! {self.why}.\n"
                "   그때까지 이 폴더에서는 파일을 쓰거나 커밋할 수 없고(훅이 막습니다) 사용자의 말도 기록되지 않습니다. 먼저 사용자에게 이 사실을 알리세요. 읽기는 됩니다.")
    def head_part(self, root): return {"부가 기능 알림": 500}
    def changed_files(self, root, start, git): return None
    def record_skip(self): return ()
    def scope_fn(self, root, conf): return lambda p: True
    def private_dirs(self): return ()
    def review_exclude(self): return ()
    def before_commit(self, root): return self.why
    def setup_problems(self, root, conf): return [self.why]
    def setup_apply(self, root, conf, check): return []
    def setup_notes(self, root, conf): pass


def ext_blocked(why):
    return ExtBlocked(why)


def ext(root, conf=None):
    """부가 기능이 설치돼 있고 이 프로젝트에서 켜져 있으면 그 모듈, 아니면 None. 있어야 하는데 쓸 수 없으면 대역(ExtBlocked)."""
    why = ext_missing(root, conf)
    if why: return ExtBlocked(why)
    m = ext_module(root)
    if m is None: return None
    try: return m if m.active(root, conf) else None
    except Exception as e:                           # active가 없거나 실패한다: 켜져 있는지 알 수 없으므로 꺼진 것으로 치지 않는다
        return ExtBlocked(f"부가 기능 파일({EXT_FILE})이 온전하지 않습니다({type(e).__name__}: {e}). 부가 기능을 다시 설치하거나 떼어 내세요")
