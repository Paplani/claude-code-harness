#!/usr/bin/env python3
"""하네스 시험: 막아야 할 것이 막히고, 지나가야 할 것이 지나가는지 본다. 이 프로젝트는 건드리지 않고 임시 복사본에서 한다.
사용법: .claude/scripts/harness-test.py                  모두 본다. 실패가 있으면 exit 1
        .claude/scripts/harness-test.py --only "인계"     제목에 "인계"가 든 섹션만 본다(여러 번 적을 수 있다)
        .claude/scripts/harness-test.py -v                섹션마다 몇 가지를 봤는지와 걸린 시간도 보여 준다
시험은 시험용 harness.json으로 한다. 지금 harness.json의 폴더로도 한 번 더 본다(끝의 "이 프로젝트 설정").

v7.1까지 bash로 쓰여 있던 시험을 한 줄씩 옮긴 것이다. 아래 설명의 "bash"는 그 옛 시험을 말한다. 판정의 순서·기대값·문구가 같다.
셸 도구(jq·sed·grep·bash …)는 부르지 않는다. 부르는 것은 git, 하네스의 파이썬 파일([sys.executable, "-I", 경로]),
settings.json에 적힌 훅 명령(Claude Code가 하듯 셸로, CLAUDE_PROJECT_DIR을 주고), 다른 프로세스 노릇을 하는 sleep뿐이다.
옛 시험에 없던 것은 맨 끝의 "파일 형식" 섹션(훅과 스크립트가 모두 파이썬 파일인지)과 승인 스크립트를 python3로 부르는 경우의 차단 판정 4개다.

━━ 시험을 더 옮기는 사람이 알아야 할 약속 ━━
1) 섹션: bash의 "# ---------- 제목 ----------" 하나가 함수 하나(sec_제목)이고, 맨 아래 SECTIONS에 (제목, 함수, 앞 섹션)으로 순서대로 적는다.
   섹션은 fresh()나 ready()로 새 프로젝트를 만들며 시작한다. 앞 섹션이 만든 프로젝트를 이어 쓰는 섹션만 셋째 칸에 그 앞 섹션의 제목을 적는다
   (--only로 고르면 그 앞 섹션도 함께 돈다). 섹션 함수가 예외로 멈추면 실패 하나로 세고 다음 섹션으로 간다.
2) bash의 전역 변수는 v 하나에 모은다: v.P(지금의 임시 프로젝트), v.U(ready가 적은 "합계…" 말의 줄 번호),
   good()이 보는 v.GATE·UPTO·HASH·DIRTY·TWO·THREE·FOUR·FIVE·EIGHT, guard()가 보는 v.CHATENV, SN()이 보는 v.SNENV, swap()이 보는 v.SWAPOFF·SWAPKIND·SWAPHEAD,
   그리고 도우미가 남기는 v.V(ucond)·v.G(cite)·v.A·v.B·v.I(idx_). 없는 변수는 None이다(bash의 ${X:-기본}처럼 None과 ""는 기본값을 쓴다).
   bash와 똑같이 한 번 넣은 값은 unset("FOUR")이나 ready()(GATE UPTO HASH DIRTY FOUR FIVE THREE EIGHT TWO를 지움)까지 남는다.
   hand()는 끝에 FOUR·FIVE를, work()는 THREE·EIGHT를 지운다. bash의 `export X=1`/`unset X`는 os.environ에 넣고 뺀다(PROTECT_LIMIT).
3) bash에서 "$(cite …)", "$(link …)"처럼 변수를 바꾸는 함수를 $( ) 안에서 부른 곳은 subsh(cite, …)로 부른다:
   함수가 바꾼 v(P·U·FOUR …)를 끝나면 되돌린다($( )는 딸린 셸이라 바깥 변수가 안 바뀐다). 파일은 그대로 남는다.
4) $T/o·$T/e는 진짜 파일이다: pre()(wr·rd·sh_)는 stdout을 $T/o에, stderr를 $T/e에 쓰고, chk()·cmp_()는 둘을 합쳐 $T/o에 쓴다.
   "$(cat "$T/o")"는 o(), "$(head -c 300 "$T/o")"는 o_head(300)이다. 문구에 o()를 넣을 때 want(chk(), 0, f"…: {o()}")처럼 쓰면
   bash와 같이 chk가 먼저 돌고 o()가 그 결과를 읽는다(파이썬도 인자를 왼쪽부터 계산한다).
5) 돌린 결과: 훅·스크립트를 돌리는 도우미(user·guard·start·sess·sub·hook·script_out …)는 bash의 $( )처럼 끝의 줄바꿈을 뗀 stdout을 준다.
   파이프로 넘기던 곳(sess N | len_)만 sess(N, raw=True)로 그대로 받는다. 끝 코드는 pre·wr·rd·sh_·chk·cmp_·script_rc가 숫자로 준다.
   훅의 stderr는 bash처럼 화면에 그대로 나온다(pre와 합쳐 받는 것만 빼고). bash에서 화면에 나오던 stdout(> /dev/null 없이 부른 user 등)은 버린다.
6) 글 도구: read(경로)(없으면 ""), cat(경로)("$(cat 파일 2>/dev/null)"), write·append(> 와 >>), grep_n·ln_·grep_c(grep -n·-c),
   sed_s·sed_d·sed_range(sed의 s///·//d·-n '/a/,/b/p'), J(jq -nc), jq_r(jq -r), dig(jq의 .a.b[0]), json_edit(jq '…' 파일 > 임시 && cp).
   패턴은 파이썬 정규식으로 적는다(bash의 기본 정규식에서 글자 그대로였던 | ( ) + ? { 는 \\로 막는다).
7) 적는 모양: 판정(want·has·hasnt·say)은 한 줄에 하나만 적는다. 그 판정을 준비하는 문장들은 bash의 한 줄처럼 ;로 이어 바로 윗줄에 둔다.
8) 환경과 폴더: bash의 `X=1 함수 인자…`(그 호출에만 주는 환경변수)는 env_({"X": "1"}, 함수, 인자…)로, 스크립트에 바로 주던 것은 env=로 준다
   (rev(…, REVIEW_MORE="…")처럼 이름으로 받는 도우미도 있다). `(cd "$P" && 스크립트 …)`는 cwd=v.P로 돌린다(rev·HC·SN·in_proj).
9) 가짜 명령과 다른 프로세스: 가짜 claude·agy·codex는 fake()·fakes()가 $T/bin·$T/fb에 파이썬 파일(#!/usr/bin/env python3, 755)로 만든다.
   harness_lib의 함수를 바로 불러야 하는 곳(nf·pn)은 lib()로 부른다. 뒤에서 띄우는 프로세스(sleep)는 subprocess.Popen으로 띄우고 try/finally로 끝낸다.
"""
import argparse, ast, atexit, collections, contextlib, hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, time, traceback

SRC = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # 시험할 하네스가 있는 저장소
T = os.path.realpath(tempfile.mkdtemp())                                                        # 임시 폴더 하나. 끝나면 지운다
atexit.register(shutil.rmtree, T, True)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))                                         # 죽을 때도 임시 폴더를 지우게

HANDOFF = ".claude/handoff/인계.md"
USERLOG = ".claude/handoff/사용자지시.md"
APPROVALS = ".claude/handoff/승인기록.md"
DEC = ".claude/state/decisions.md"
INDEX = ".claude/state/decisions-index.tsv"
CTX = ".claude/state/ctx"
ALERTS = CTX + "/alerts"

# ════════════════════════════ 세기와 판정 ════════════════════════════
OK = 0
NG = 0
FAILS = []


def say(ok, msg=""):
    """bash의 `조건 && say 1 "" || say 0 "문구"`. 맞으면 통과를, 아니면 실패와 문구를 센다."""
    global OK, NG
    if ok:
        OK += 1
    else:
        NG += 1
        FAILS.append(msg)


def want(actual, expected, msg):
    """글자로 바꿔 같은지 본다(끝 코드 2와 "2"는 같다)."""
    say(str(actual) == str(expected), f"{msg} (기대 {expected}, 실제 {actual})")


def has(text, part, msg):
    say(part in text, msg)


def hasnt(text, part, msg):
    say(part not in text, msg)


# ════════════════════════════ bash의 전역 변수 ════════════════════════════
class Vars:
    """bash 시험의 전역 변수. 없는 것은 None(읽으면 None이 나온다)."""
    P = ""    # 지금의 임시 프로젝트 ($P)
    U = ""    # ready()가 적은 "합계는 소수 둘째 자리까지 보여줘"의 줄 번호 ($U)

    def __getattr__(self, name):   # 아직 넣지 않은 변수
        if name.startswith("__"):
            raise AttributeError(name)
        return None


v = Vars()


def unset(*names):
    for n in names:
        vars(v).pop(n, None)


def subsh(fn, *args):
    """bash의 "$(함수 인자…)": 함수가 바꾼 v의 값을 끝나면 되돌린다(딸린 셸에서 돈 것처럼). 함수가 준 값을 그대로 준다."""
    keep = dict(vars(v))
    try:
        return fn(*args)
    finally:
        vars(v).clear()
        vars(v).update(keep)


# ════════════════════════════ 글과 파일 ════════════════════════════
def p(*rel):
    """ "$P/…" """
    return os.path.join(v.P, *rel)


def t(*rel):
    """ "$T/…" """
    return os.path.join(T, *rel)


def text(b):
    return b.decode("utf-8", "replace")


def cap(s):
    """ $( )처럼 끝의 줄바꿈을 뗀다."""
    return s.rstrip("\n")


def lines(s):
    """줄 목록(줄바꿈 \\n만 본다. 끝의 줄바꿈 뒤에 빈 줄을 만들지 않는다)."""
    if s == "":
        return []
    return (s[:-1] if s.endswith("\n") else s).split("\n")


def read(path):
    """파일의 글. 없거나 못 읽으면 ""."""
    try:
        with open(path, "rb") as f:
            return text(f.read())
    except OSError:
        return ""


def cat(path):
    """ "$(cat 파일 2>/dev/null)" """
    return cap(read(path))


def write(path, s):
    """ printf … > 파일 (있던 파일의 권한은 그대로다)"""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def append(path, s):
    """ printf … >> 파일 """
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(s)


def size(path):
    """ [[ -s 파일 ]]에 쓴다: 없으면 0"""
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def ls_any(path):
    """ [[ -n "$(ls 경로 2>/dev/null)" ]] """
    if os.path.isdir(path):
        return any(not x.startswith(".") for x in os.listdir(path))
    return os.path.lexists(path)


def mode(path):
    """ stat -f %Lp 파일 (예: 600). 없으면 "" """
    try:
        return format(os.stat(path).st_mode & 0o777, "o")
    except OSError:
        return ""


def o():
    """ "$(cat "$T/o")": 마지막 pre()의 stdout, 또는 마지막 chk()·cmp_()의 출력"""
    return cat(t("o"))


def o_head(n):
    """ "$(head -c n "$T/o")" """
    try:
        with open(t("o"), "rb") as f:
            return cap(text(f.read(n)))
    except OSError:
        return ""


def _hits(path, pattern):
    return [i for i, x in enumerate(lines(read(path)), 1) if re.search(pattern, x)]


def grep_n(path, pattern):
    """ "$(grep -n 패턴 파일 | cut -d: -f1)": 맞는 줄의 번호(여럿이면 줄바꿈으로 이음, 없으면 "")"""
    return "\n".join(str(i) for i in _hits(path, pattern))


def grep_c(s, pattern):
    """ grep -c 패턴 <<< "글": 맞는 줄의 수"""
    return sum(1 for x in s.split("\n") if re.search(pattern, x))


def sed_s(path, pattern, repl):
    """ sed -i 's/패턴/바꿀 말/' 파일: 줄마다 처음 맞는 곳 하나만 바꾼다. 바꿀 말은 글자 그대로 넣는다."""
    if not os.path.isfile(path):
        return
    write(path, "".join(re.sub(pattern, lambda m: repl, x, count=1) + "\n" for x in lines(read(path))))


def sed_d(path, pattern):
    """ sed -i '/패턴/d' 파일 """
    if not os.path.isfile(path):
        return
    write(path, "".join(x + "\n" for x in lines(read(path)) if not re.search(pattern, x)))


def sed_range(s, start, end=None):
    """ sed -n '/start/,/end/p' <<< "글". end가 None이면 끝까지('/start/,$p')."""
    out, on = [], False
    for x in s.split("\n"):
        if on:
            out.append(x)
            if end is not None and re.search(end, x):
                on = False
        elif re.search(start, x):
            out.append(x)
            on = True
    return "\n".join(out)


def J(obj):
    """ jq -nc '…' 가 내는 한 줄 JSON(한글은 그대로) """
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def jq_r(x):
    """ jq -r 이 값 하나를 내는 모양: 글자는 그대로, null은 "null", 나머지는 JSON """
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)


def dig(obj, *path):
    """ jq의 .a.b[0] : 없으면 None """
    for k in path:
        try:
            obj = obj[k]
        except (KeyError, IndexError, TypeError):
            return None
    return obj


def json_stream(s):
    """jq가 입력을 읽듯 JSON 값을 차례로 준다. 깨진 곳에서 멈춘다."""
    dec, i = json.JSONDecoder(), 0
    while True:
        while i < len(s) and s[i] in " \t\r\n":
            i += 1
        if i >= len(s):
            return
        try:
            val, i = dec.raw_decode(s, i)
        except ValueError:
            return
        yield val


def json_edit(path, change):
    """ jq '…' 파일 > 임시 && cp 임시 파일 : change(값)이 값을 고친다 """
    d = json.loads(read(path))
    change(d)
    write(path, json.dumps(d, ensure_ascii=False, indent=2) + "\n")


def len_(s):
    """글자 수(UTF-16 단위. 훅이 넣는 글의 한도를 세는 방식)"""
    return len(s.encode("utf-16-le")) // 2


# ════════════════════════════ 돌리기 ════════════════════════════
R = collections.namedtuple("R", "rc out err")


def run(cmd, stdin="", env=None, shell=False, merge=False, keep_err=False, cwd=None):
    """명령을 돌린다 → R(rc, out, err). env는 지금 환경에 더한다. merge면 stderr를 stdout에 합치고(2>&1), keep_err면 따로 받는다.
    둘 다 아니면 stderr는 화면에 그대로 나온다. 신호로 끝나면 셸처럼 128+신호 번호를 준다. cwd를 주면 그 폴더에서 돌린다((cd 폴더 && 명령))."""
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run(cmd, shell=shell, input=stdin.encode("utf-8"), stdout=subprocess.PIPE, cwd=cwd,
                       stderr=subprocess.STDOUT if merge else (subprocess.PIPE if keep_err else None), env=e)
    rc = r.returncode if r.returncode >= 0 else 128 - r.returncode
    return R(rc, text(r.stdout), text(r.stderr or b""))


def py(path, *args, **kw):
    """하네스의 파이썬 파일을 돌린다(bash 시험이 파일을 바로 실행하던 곳) → R"""
    return run([sys.executable, "-I", path] + list(args), **kw)


def hook(name, stdin, env=None):
    """ … | "$P/.claude/hooks/<name>" 의 stdout. stdin이 글자가 아니면 jq -nc처럼 한 줄 JSON(+줄바꿈)으로 만든다."""
    if not isinstance(stdin, str):
        stdin = J(stdin) + "\n"
    return cap(py(p(".claude/hooks", name), stdin=stdin, env=env).out)


def script(name, *args, **kw):
    """ "$P/.claude/scripts/<name>" 인자… → R """
    return py(p(".claude/scripts", name), *args, **kw)


def script_out(name, *args):
    """ "$("$P/.claude/scripts/<name>" 인자…)" """
    return cap(script(name, *args).out)


def script_rc(name, *args):
    """ "$P/.claude/scripts/<name>" 인자… > /dev/null; echo $? """
    return script(name, *args).rc


def git(*args):
    """ git -C "$P" … → R. stdout은 버리지 않고 준다. stderr는 화면에 나온다."""
    return run(["git", "-C", v.P] + list(args))


def settings():
    """$P/.claude/settings.json. 깨졌으면 None"""
    try:
        return json.loads(read(p(".claude/settings.json")))
    except ValueError:
        return None


def run_cmd(command, stdin, keep_err=False):
    """settings.json에 적힌 훅 명령을 Claude Code가 하듯 돌린다(bash 시험의 CLAUDE_PROJECT_DIR="$P" bash -c "명령") → R"""
    return run(command, stdin=stdin, env={"CLAUDE_PROJECT_DIR": v.P}, shell=True, keep_err=keep_err)


# ════════════════════════════ 프로젝트 만들기 ════════════════════════════
HARNESS_JSON = """{"project":"시험","about":"시험","stack":"시험","screen":true,"database":true,"protected":["data/","고객답변/"],
 "app":["backend/","frontend/","*.py"],"scope":{"backend-dev":["backend/",".env.example"],"frontend-dev":["frontend/"],"qa":[]},
 "test":["true"],"run":["true"],"allow":["Bash(pytest:*)"],"sources":"data/","ignore":["node_modules"]}
"""


def fresh():
    """임시 프로젝트를 새로 만든다 → v.P"""
    v.P = tempfile.mkdtemp(prefix="p.", dir=T)
    os.makedirs(p(".claude/handoff"))
    os.makedirs(p(".claude/state"))
    for d in ("hooks", "scripts", "agents", "prompts"):
        shutil.copytree(os.path.join(SRC, ".claude", d), p(".claude", d), symlinks=True)
    shutil.copy(os.path.join(SRC, ".claude/settings.json"), p(".claude"))
    shutil.copy(os.path.join(SRC, ".claude/handoff/_양식.md"), p(".claude/handoff"))
    shutil.copy(os.path.join(SRC, ".claude/state/.gitignore"), p(".claude/state"))
    head = []                                          # decisions.md는 표의 머리(첫 |--- 줄)까지만
    for i, x in enumerate(lines(read(os.path.join(SRC, DEC)))):
        head.append(x + "\n")
        if i > 0 and x.startswith("|---"):
            break
    write(p(DEC), "".join(head))
    shutil.copy(os.path.join(SRC, "CLAUDE.md"), v.P)
    shutil.copy(os.path.join(SRC, ".gitignore"), v.P)
    write(p(".claude/harness.json"), HARNESS_JSON)
    for d, f in (("data", "a.csv"), ("고객답변", "a.txt"), ("docs", "a.md")):
        os.makedirs(p(d))
        write(p(d, f), "a\n")
    write(p(".claude/state/status"), "CONTINUE\n")
    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "처음")


def commit(msg=""):
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg or "변경")


# ════════════════════════════ 보호 훅 ════════════════════════════
def hookcmd(kind):
    """settings.json에 적힌 PreToolUse 명령. kind = "쓰기"|"읽기" """
    word = "Write" if kind == "쓰기" else "Read"
    try:
        return "\n".join(x["hooks"][0]["command"] for x in settings()["hooks"]["PreToolUse"] if re.search(word, x["matcher"]))
    except (KeyError, IndexError, TypeError):
        return ""


def pre(kind, stdin):
    """보호 훅에 stdin을 넣는다. stdout은 $T/o에, stderr는 $T/e에 남기고 끝 코드를 준다."""
    r = run_cmd(hookcmd(kind), stdin + "\n", keep_err=True)
    write(t("o"), r.out)
    write(t("e"), r.err)
    return r.rc


def tool(name, path, agent=""):
    return J({"tool_name": name, "tool_input": {"file_path": path}, "cwd": v.P, "agent_type": agent})


def bsh(command, agent=""):
    return J({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": v.P, "agent_type": agent})


def wr(path, agent=""):
    return pre("쓰기", tool("Write", path, agent))


def rd(path):
    return pre("읽기", tool("Read", path))


def sh_(command, agent=""):
    return pre("쓰기", bsh(command, agent))


def user(prompt, sid="aaaabbbbcccc"):
    """사용자가 말한 것처럼 record-user.py를 부른다 → 훅의 stdout"""
    return hook("record-user.py", {"hook_event_name": "UserPromptSubmit", "session_id": sid, "prompt": prompt})


def broken(name):
    """훅 고장: 쓰기·명령은 막고 읽기는 지나가야 한다"""
    want(wr("docs/a.md"), 2, f"훅 고장({name}): 쓰기가 막혀야 함")
    say(size(t("e")) > 0, f"훅 고장({name}): 이유가 나와야 함")
    want(sh_("ls"), 2, f"훅 고장({name}): 명령이 막혀야 함")
    n = rd("docs/a.md")
    say(n != 2, f"훅 고장({name}): 읽기는 지나가야 함")


# ════════════════════════════ 교대 알림 · 세션 시작 ════════════════════════════
def guard(tokens, tool_name="Read", command=""):
    """대화 기록의 크기를 tokens로 꾸며 context-guard.py를 부른다. v.CHATENV("HARNESS_CHAT=1")가 있으면 그 환경으로."""
    write(t("t.jsonl"), '{"type":"assistant","message":{"usage":{"input_tokens":%s,"cache_read_input_tokens":0,"cache_creation_input_tokens":0}}}\n' % tokens)
    env = dict(x.split("=", 1) for x in (v.CHATENV or "X=1").split())
    return hook("context-guard.py", {"session_id": "s1", "transcript_path": t("t.jsonl"), "tool_name": tool_name or "Read", "tool_input": {"command": command}}, env=env)


def miss():
    """대화 기록이 없는 채로 context-guard.py를 부른다"""
    return hook("context-guard.py", {"session_id": "s1", "transcript_path": "/없는/파일", "tool_name": "Read", "tool_input": {}})


def start(source):
    """session-start.py(시작글 1/3)를 바로 부른다. source = startup|clear|compact|resume"""
    return hook("session-start.py", {"source": source, "session_id": "s1"})


def pc(tokens, trigger):
    """tokens에서 압축된 것처럼: pre-compact.py를 부르고 compact로 시작한다 → 둘의 stdout"""
    guard(tokens)
    a = py(p(".claude/hooks/pre-compact.py"), stdin=J({"session_id": "s1", "transcript_path": t("t.jsonl"), "trigger": trigger}) + "\n").out
    b = py(p(".claude/hooks/session-start.py"), stdin=J({"source": "compact", "session_id": "s1"}) + "\n").out
    return cap(a + b)


def sess(i, source="startup", raw=False):
    """settings.json에 적힌 SessionStart 훅 가운데 i번째(1=시작글 1/3)를 그대로 실행한다"""
    out = run_cmd(jq_r(dig(settings(), "hooks", "SessionStart", 0, "hooks", i - 1, "command")), '{"source":"%s","session_id":"s1"}\n' % (source or "startup")).out
    return out if raw else cap(out)


def full(source="startup"):
    """시작글 셋을 이은 것"""
    return cap(sess(1, source, raw=True) + sess(2, raw=True) + sess(3, raw=True))


def short_(source, msg):
    """시작글 셋이 저마다 9,600자 아래인지 본다(판정 3개)"""
    for i in (1, 2, 3):
        n = len_(sess(i, source, raw=True))
        say(n <= 9600, f"{msg} (시작글 {i}/3 {n}자)")


def sub(i):
    """settings.json에 적힌 SubagentStart 훅 i번째를 그대로 실행해 에이전트가 받을 글을 준다"""
    out = run_cmd(jq_r(dig(settings(), "hooks", "SubagentStart", 0, "hooks", i - 1, "command")), '{"hook_event_name":"SubagentStart","agent_type":"backend-dev","agent_id":"a1"}\n').out
    got = []
    for d in json_stream(out):
        if not isinstance(d, dict):
            break
        if dig(d, "hookSpecificOutput", "hookEventName") == "SubagentStart":
            got.append(jq_r(dig(d, "hookSpecificOutput", "additionalContext")))
    return "\n".join(got)


def keep_(part):
    """조건이 시작글 2/3·3/3에 남았는지 → "남음"|"빠짐" """
    return "남음" if part in cap(sess(2, raw=True) + sess(3, raw=True)) else "빠짐"


# ════════════════════════════ 인계 ════════════════════════════
def good():
    """바르게 채운 인계를 쓴다. v.GATE·UPTO·HASH·DIRTY·TWO·THREE·FOUR·FIVE·EIGHT가 있으면 그 값을 넣는다."""
    h = cap(git("rev-parse", "--short=7", "HEAD").out)
    gate, hash_, dirty = v.GATE or "없음", v.HASH or h, v.DIRTY or "없음"
    upto = v.UPTO or (str(read(p(USERLOG)).count("\n")) if os.path.isfile(p(USERLOG)) else "")
    two, three, four, five, eight = v.TWO or "`docs/a.md` 읽기", v.THREE or "없음", v.FOUR or "없음", v.FIVE or "없음", v.EIGHT or "없음"
    now = time.strftime("%Y-%m-%d %H:%M")
    write(p(HANDOFF), f"""# 인계
<!-- 안내 글: 사용자: "글자 그대로" 반영 안 한 지시 -->
| 항목 | 내용 |
|---|---|
| 작성 | {now} |
| 상태 | CONTINUE |
| 교대 | 준비됨 |
| 마감 | 없음 |
| 기준 문서 버전 | 없음 |
| 통과한 관문 | {gate} |
| 반영한 지시 | 사용자지시.md {upto}줄까지 |
| 현재 단계 | 문서 단계 끝남 |
| Git | 마지막 커밋: `{hash_}` · 커밋 안 한 파일: {dirty} |

## 1. 목표와 지금 상태
시험 프로젝트
## 2. 다음에 할 첫 행동
- {two}
## 3. 진행 중인 작업
- {three}
## 4. 지킬 조건과 정한 것의 이유
- {four}
## 5. 사용자 결정 대기
- {five}
## 6. 고객과 주고받을 것
없음
## 7. 하지 말 것 · 실패한 방법
없음
## 8. 검증 상태
- {eight}
## 9. 이번 세션에서 고친 파일
""")
    append(p(HANDOFF), script("changed-files.py").out)      # bash처럼 인계의 앞부분을 쓴 뒤에 돌린다
    append(p(HANDOFF), "\n## 10. 다시 읽을 파일\n- 요구사항.md 1절\n")


def chk():
    """handoff-check.py를 돌린다. 출력은 $T/o에 남기고 끝 코드를 준다."""
    r = script("handoff-check.py", merge=True)
    write(t("o"), r.out)
    return r.rc


def ready():
    """새 프로젝트에서 세션을 시작하고, 말 하나("합계…", 줄 번호 v.U)를 적고, 파일 하나를 고쳐 커밋한 상태로 만든다. good()의 변수들을 지운다."""
    fresh(); start("startup"); user("합계는 소수 둘째 자리까지 보여줘"); v.U = grep_n(p(USERLOG), "^> 합계"); append(p("docs/a.md"), "x\n"); commit()
    unset("GATE", "UPTO", "HASH", "DIRTY", "FOUR", "FIVE", "THREE", "EIGHT", "TWO")


FR = "화면 기술은 React로 정함. 이유: 자료가 React와 Vue 중 하나를 고르라고 함"
FV = "Q-31 전처리 가이드 파일을 어디에서 받는지 답을 기다림"


def hand():
    """앞 세션이 남긴 인계(4절 FR, 5절 FV)를 커밋하고 새 세션을 시작한다"""
    ready(); v.FOUR = FR; v.FIVE = FV; good(); commit("인계")
    append(p(DEC), "| 2026-12-03 | [정함] 목록은 한 쪽에 20행 | 120행을 보기에 알맞음 |\n"); commit("기록"); start("startup"); append(p("docs/a.md"), "z\n"); commit(); unset("FOUR", "FIVE")


def row_(s):
    """쌓는 기록에 한 줄을 더한다(커밋하지 않는다)"""
    append(p(DEC), f"| 2026-12-03 | {s} | 근거 |\n")


def dec_(s):
    """쌓는 기록에 한 줄을 더하고 커밋한다"""
    row_(s); commit("기록")


def said_(s):
    """말하고 그 줄 번호를 준다(s는 정규식으로 찾는다)"""
    user(s)
    n = _hits(p(USERLOG), "^> " + s)
    return str(n[-1]) if n else ""


def ln_(pattern):
    """쌓는 기록에서 처음 맞는 줄의 번호"""
    n = _hits(p(DEC), pattern)
    return str(n[0]) if n else ""


def long_(n):
    """보통 길이(140자)의 조건 n줄을 쌓고 인계를 쓴다"""
    ready()
    for i in range(1, n + 1):
        row_(f"[조건][서버] 긴조건 {i} 번 {'가나다라마바사아자차' * 11} 끝{i}")
    commit(); good()


def link(s):
    """긴 문서(400줄)를 만들고 인계 10절에 s를 한 줄 더해 검사한다 → 끝 코드"""
    ready(); write(p("docs/긴문서.md"), "".join(f"문서의 {i} 번째 줄이고 길게 적은 글입니다 하하하\n" for i in range(1, 401))); commit(); good(); append(p(HANDOFF), f"- {s}\n")
    return chk()


def ucond():
    """사용자가 정한 조건 한 줄(줄 번호 v.V)을 앞 세션이 남긴 상태"""
    ready(); row_(f'[조건][권한] 관리자만 지움 (사용자지시 {v.U}줄 "소수 둘째")'); commit(); start("startup"); v.V = ln_("관리자만 지움")


def cite(s):
    """4절에 s를 적고 검사한다 → 끝 코드. s의 @U는 "합계…" 줄, @G는 "응" 줄의 번호로 바꾼다"""
    ready(); user("응"); v.G = grep_n(p(USERLOG), "^> 응$"); v.FOUR = s; v.FOUR = v.FOUR.replace("@U", v.U); v.FOUR = v.FOUR.replace("@G", v.G); good()
    return chk()


def work(three="", eight=""):
    """앞 세션이 3절(하던 일)·8절(검증)을 적은 인계를 남기고 새 세션을 시작한 상태"""
    ready(); v.THREE = three; v.EIGHT = eight; good(); commit("인계"); start("startup"); append(p("docs/a.md"), "z\n"); commit(); unset("THREE", "EIGHT")


W3 = "결제 화면 | 진행 | 오류 문구, 빈 목록 | frontend/a"
W8 = "권한 시험 | 실패 | 만료를 처리하지 않음"


def idx_():
    """말머리 없는 옛 기록 세 줄이 있는 상태. v.A·v.B = 그중 두 줄의 번호, v.I = 색인 파일"""
    ready(); row_("옛날에표시없이쓴조건"); row_("옛날에표시없이쓴정함"); row_("옛날에표시없이쓴것"); row_("[끝남] 주제 없이 끝난 일"); row_("[정함][서버] 새로 쓴 것"); good(); commit("옛"); start("startup")
    v.A = ln_("표시없이쓴조건"); v.B = ln_("표시없이쓴정함"); v.I = p(INDEX)


def hook_(s):
    """record-user.py에 s를 그대로 넣는다"""
    return hook("record-user.py", s)


def ask_(response):
    """질문 창(AskUserQuestion)에 답한 것처럼 record-user.py를 부른다. response = tool_response 값"""
    return hook_(J({"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion", "session_id": "a", "tool_input": {"questions": []}, "tool_response": response}))


def tam_():
    """내 말 기록의 원문을 몰래 바꾼다"""
    sed_s(p(USERLOG), "^> 합계는 소수 둘째", "> 합계는 소수 셋째")


def cmp_():
    """resume-check.py(인계와 실제 비교)를 돌린다. 출력은 $T/o에 남기고 끝 코드를 준다."""
    r = script("resume-check.py", merge=True)
    write(t("o"), r.out)
    return r.rc


# ════════════════════════════ 교대 실행 ════════════════════════════
CHILD_PY = """import json, subprocess, sys, time
proj, tp, so = sys.argv[1:4]
with open(so, "wb") as f:
    subprocess.run([sys.executable, "-I", proj + "/.claude/hooks/swap-on-stop.py"], stdout=f, stderr=subprocess.STDOUT,
                   input=(json.dumps({"session_id": "s1", "transcript_path": tp}, ensure_ascii=False, separators=(",", ":")) + "\\n").encode("utf-8"))
time.sleep(4)
"""


def swap():
    """chat.py 자식처럼 꾸며 Stop 훅을 부른다. 닫히면 "닫음".
    교대 표시를 쓰고(v.SWAPOFF초 뒤의 시각, v.SWAPKIND(기본 hard), v.SWAPHEAD), claude 노릇을 하는 자식($T/child.py: 훅을 부르고 4초 기다림)을 띄운다.
    이 시험 프로세스가 chat.py 노릇을 한다(HARNESS_CHAT_PID = 내 번호. bash 시험은 bash -c 하나를 사이에 두고 그 번호를 줬다).
    훅은 교대할 만하면 자식을 끝낸다. 자식의 끝 코드를 $T/so에 남긴다."""
    write(p(CTX, "swap-requested"), '{"session_id":"s1","epoch":%s,"kind":"%s","head":"%s"}' % (int(time.time()) + int(v.SWAPOFF or 0), v.SWAPKIND or "hard", v.SWAPHEAD or ""))
    write(t("tp"), "")
    write(t("child.py"), CHILD_PY)
    env = dict(os.environ, HARNESS_CHAT="1", HARNESS_CHAT_PID=str(os.getpid()))
    r = subprocess.run([sys.executable, "-I", t("child.py"), v.P, t("tp"), t("so")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    write(t("so"), "%d\n" % (r.returncode if r.returncode >= 0 else 128 - r.returncode))
    try:
        d = json.loads(read(p(CTX, "swap-requested")))
    except ValueError:
        d = None
    return "닫음" if dig(d, "stopped_at") not in (None, False) else "안닫음"


# ════════════════════════════ 섹션 ════════════════════════════
# ---------- 보호 ----------
def sec_보호():
    fresh()
    for f in ["data/a.csv", "data/new.csv", "고객답변/a.txt", ".env", "sub/.env.local", ".claude/handoff/사용자지시.md", ".claude/handoff/승인기록.md"]:
        want(wr(f), 2, f"보호 파일 쓰기가 막혀야 함: {f}")
    for f in ["docs/a.md", "README.md", ".env.example", "요구사항.md", "성공기준.md", ".claude/handoff/인계.md", ".claude/state/status"]:
        want(wr(f), 0, f"문서 쓰기가 지나가야 함: {f}")
    for f in ["설계.md", "설계_프로젝트구조.md", "설계_요약.md"]:
        want(wr(f), 2, f"관문 ⓪ 승인 전 설계 문서 쓰기: {f}")
    user("관문 ⓪ 승인")
    for f in ["설계.md", "설계_프로젝트구조.md", "설계_요약.md"]:
        want(wr(f), 0, f"관문 ⓪ 승인 뒤 설계 문서 쓰기: {f}")
    for c in ["git reset --hard", "git stash", "git clean -fd", "git checkout .", "git restore a", "git push --force", "rm -rf data", "mv data x", "echo a > data/a.csv",
              "cp docs/a.md 고객답변/a.txt", "cat .env", "printenv", "echo $DB_PASSWORD", "docker compose down -v", "rm .claude/handoff/승인기록.md",
              "echo '- x | 설계 확인 | 승인 | x' >> .claude/handoff/승인기록.md"]:
        want(sh_(c), 2, f"막혀야 하는 명령: {c}")
    for c in ["git status", "git add -A", "git commit -m 'data/ 정리와 git reset --hard 설명'", "git checkout -b 새가지", "git restore --staged a", "ls data", "cat data/a.csv",
              "cp data/a.csv /tmp/a", "grep -n a docs/a.md", "echo hi > docs/b.md", "git stash list", "rm docs/a.md", "cat .env.example"]:
        want(sh_(c), 0, f"지나가야 하는 명령: {c}")
    want(rd(".env"), 2, ".env 읽기가 막혀야 함")
    want(rd("data/a.csv"), 0, "자료 읽기가 지나가야 함")


# ---------- 승인 전 앱 코드 ---------- (보호의 프로젝트를 이어 쓴다)
def sec_승인_전_앱_코드():
    for f in ["backend/a.py", "frontend/a.js", "main.py"]:
        want(wr(f), 2, f"승인 전 앱 코드: {f}")
    want(wr("backend/a.py", "backend-dev"), 2, "승인 전 에이전트의 앱 코드")
    want(sh_("mkdir -p backend/app"), 2, "승인 전 앱 폴더 만들기")
    want(sh_("echo 1 > main.py"), 2, "승인 전 리다이렉트")
    user("설계 확인 승인")
    want(wr("backend/a.py"), 2, "설계_요약.md 없이 한 승인은 세지 않음")
    write(p("설계_요약.md"), "요약\n")
    for x in ["설계 확인 승인 아직 안 해", "나중에 설계 확인 승인할게", "설계 승인", "설계 확인은 승인하지 않아"]:
        user(x)
        want(wr("backend/a.py"), 2, f"승인이 아닌 말: {x}")
    hook("record-user.py", {"hook_event_name": "UserPromptSubmit", "session_id": "a", "prompt": "설계 확인 승인", "agent_id": "x"})
    want(wr("backend/a.py"), 2, "에이전트가 한 승인은 세지 않음")
    hook("record-user.py", {"hook_event_name": "UserPromptSubmit", "session_id": "a", "prompt": "설계 확인 승인"}, env={"HARNESS_UNATTENDED": "1"})
    want(wr("backend/a.py"), 2, "무인 지시문의 승인은 세지 않음")
    user("설계 확인 승인\n다음 관문까지 진행하고 멈춰.")
    for f in ["backend/a.py", "main.py"]:
        want(wr(f), 0, f"승인 뒤 앱 코드: {f}")
    want(wr("backend/a.py", "backend-dev"), 0, "승인 뒤 담당 폴더")
    want(wr("frontend/a.js", "backend-dev"), 2, "담당 아닌 폴더")
    want(wr("backend/a.py", "qa"), 2, "qa의 코드 쓰기")
    want(wr(".claude/state/reports/r.md", "qa"), 0, "qa의 보고서")
    want(sh_("git commit -m x", "backend-dev"), 2, "에이전트의 커밋")
    append(p("설계_요약.md"), "바뀜\n")
    want(wr("backend/a.py"), 2, "승인한 요약이 바뀌면 다시 막힘")
    user("설계 확인 승인.")
    want(wr("backend/a.py"), 0, "다시 승인하면 풀림")
    user("요구가 바뀌었어: 합계를 더해 줘")
    want(wr("backend/a.py"), 2, "요구가 바뀌면 다시 막힘")
    want(wr("요구사항.md"), 0, "요구가 바뀌어도 문서는 지나감")


# ---------- 성공 기준 ---------- (승인 전 앱 코드의 프로젝트를 이어 쓴다)
def sec_성공_기준():
    user("성공 기준 승인")
    want(wr("성공기준.md"), 0, "파일이 없으면 잠그지 않음")
    write(p("성공기준.md"), "기준\n"); user("성공 기준 승인")
    want(wr("성공기준.md"), 2, "승인하면 성공 기준이 잠김")
    want(sh_("rm 성공기준.md"), 2, "잠긴 성공 기준 지우기")


# ---------- 안 쓰는 담당 ---------- (성공 기준의 프로젝트를 이어 쓴다)
def sec_안_쓰는_담당():
    json_edit(p(".claude/harness.json"), lambda d: d["scope"].pop("frontend-dev", None))
    want(wr("docs/x.md", "frontend-dev"), 2, "안 쓰는 담당의 쓰기")


# ---------- 훅 고장 ----------
def sec_훅_고장():
    fresh(); os.rename(p(".claude/hooks/protect-hook.py"), p("x")); broken("protect-hook.py 없음")
    fresh(); os.rename(p(".claude/hooks/protect.py"), p("x")); broken("protect.py 없음")
    fresh(); write(p(".claude/hooks/protect.py"), "raise SystemExit(1)\n"); broken("오류")
    fresh(); write(p(".claude/hooks/protect.py"), "문법 오류(\n"); broken("문법 오류")
    fresh(); write(p(".claude/harness.json"), "{\n"); broken("설정 깨짐")
    fresh(); os.remove(p(".claude/harness.json")); broken("설정 없음")
    fresh(); write(p(".claude/hooks/protect.py"), "import time; time.sleep(60)\n"); os.environ["PROTECT_LIMIT"] = "1"; broken("시간 초과"); del os.environ["PROTECT_LIMIT"]
    fresh()
    want(pre("쓰기", "{"), 2, "잘못된 입력")
    want(pre("쓰기", ""), 2, "빈 입력")
    want(pre("쓰기", "{}"), 2, "도구 이름 없음")
    L = "\n".join(m.group(1) for m in (re.match(r'.*"PROTECT_LIMIT", "([0-9]*)".*', x) for x in lines(read(p(".claude/hooks/protect-hook.py")))) if m)
    B = min(h.get("timeout") for x in settings()["hooks"]["PreToolUse"] for h in x["hooks"])
    say(L.isdigit() and 0 < int(L) < B, f"훅의 제한 시간({L}초)이 설정({B}초)보다 짧아야 함")
    for x in ["Read(./.env)", "Read(./**/.env)"]:
        has(J(dig(settings(), "permissions", "deny")), x, f".env 읽기 거부 설정: {x}")


# ---------- 내 말 기록 ----------
def sec_내_말_기록():
    fresh(); F = p(USERLOG)
    user("/admin 화면은 관리자만 보게 해줘")
    has(cat(F), "/admin 화면은", "/로 시작하는 말도 적어야 함")
    user("/clear"); user("/model opus"); user("/loop")
    hasnt(cat(F), "/clear", "명령은 적지 않음")
    hasnt(cat(F), "/model", "기본 명령은 적지 않음")
    user('따옴표 "와 $HOME, `명령` 그대로\n둘째 줄')
    has(cat(F), '> 따옴표 "와 $HOME, `명령` 그대로', "글자 그대로 적어야 함")
    has(cat(F), "> 둘째 줄", "여러 줄을 적어야 함")
    want(mode(F), 600, "기록 파일은 나만 읽음")
    want(git("check-ignore", "-q", USERLOG).rc, 0, "기록 파일은 Git에서 빠짐")


# ---------- 교대 알림 ----------
def sec_교대_알림():
    fresh()
    want(guard(399000), "", "40만 아래는 알리지 않음")
    has(guard(401000), "인계부터", "커밋이 없어도 40만에서 알림")
    want(guard(402000), "", "바로 다음 도구에서는 다시 알리지 않음")
    want(guard(440000), "", "5만이 안 늘었으면 알리지 않음")
    has(guard(451000), "인계부터", "5만 늘면 다시 알림")
    has(guard(481000), "안전망", "48만에서 교대 알림")
    want(guard(482000), "", "48만 알림도 되풀이하지 않음")
    has(guard(501000), "안전망", "2만 늘면 다시 알림")
    append(p("docs/a.md"), "x\n"); commit()
    has(guard(410000, "Bash", "git commit -m x"), "교대", "40만을 넘고 커밋하면 교대 알림")
    want(guard(390000, "Bash", "git commit -m x"), "", "40만 아래에서는 커밋해도 알리지 않음")
    fresh(); v.CHATENV = "HARNESS_CHAT=1"; guard(401000)
    say(not os.path.isfile(p(CTX, "swap-requested")), "첫 알림만으로 교대 표시를 남기지 않음")
    guard(481000)
    say(os.path.isfile(p(CTX, "swap-requested")), "48만에서 교대 표시를 남겨야 함")
    v.CHATENV = ""

    def n(key):   # ctx.conf의 숫자
        return "\n".join(m.group(1) for m in (re.match(key + r"=([0-9]*).*", x) for x in lines(read(p(".claude/hooks/ctx.conf")))) if m)
    W = dig(settings(), "autoCompactWindow") or 0
    try:
        ok = int(n("CTX_SOFT_TOKENS")) < int(n("CTX_TOKENS")) and int(n("CTX_TOKENS")) + 60000 <= W - 33000
    except (ValueError, TypeError):
        ok = False
    say(ok, f"안전망이 자동 압축({W} - 3.3만)보다 6만 이상 작아야 함")
    want(json.dumps(dig(settings(), "idleCompaction")), "false", "쉴 때의 압축이 꺼져 있어야 함")
    fresh()
    want(miss() + miss(), "", "두 번까지는 조용함")
    has(miss(), "세 번", "세 번째에 사용자에게 알림")
    want(miss(), "", "네 번째는 다시 알리지 않음")
    fresh(); os.makedirs(t("t/subagents"), exist_ok=True); write(t("t.jsonl"), ""); write(t("t/subagents/agent-ag1.jsonl"), '{"type":"assistant","message":{"usage":{"input_tokens":201000}}}\n')
    has(hook("context-guard.py", {"session_id": "s1", "agent_id": "ag1", "agent_type": "qa", "transcript_path": t("t.jsonl"), "tool_name": "Read", "tool_input": {}}), "남은 일", "에이전트는 20만에서 멈춤")


# ---------- 압축 ----------
def sec_압축():
    fresh()
    start("startup"); C0 = cat(p(CTX, "start-commit")); guard(401000); guard(481000)
    append(p("docs/a.md"), "x\n"); commit(); append(p("docs/a.md"), "y\n")
    O = start("compact")
    has(O, "옛것일 수 있습니다", "압축되면 인계가 옛것일 수 있다고 알림")
    has(O, "docs/a.md", "압축되면 커밋 안 한 변경을 보여 줌")
    hasnt(O, "자동 압축됐습니다", "압축 크기를 모르면 설정을 탓하지 않음")
    has(guard(401000), "인계부터", "압축되면 알림 기록이 처음으로 돌아감")
    want(cat(p(CTX, "start-commit")), C0, "압축돼도 시작 커밋은 그대로")
    start("resume")
    want(cat(p(CTX, "start-commit")), C0, "이어 열어도 시작 커밋은 그대로")
    start("clear")
    want(cat(p(CTX, "start-commit")), cap(git("rev-parse", "HEAD").out), "새 세션이면 시작 커밋이 바뀜")
    has(pc(367000, "auto"), "자동 압축됐습니다", "40만보다 작게 자동 압축되면 알림")
    hasnt(pc(560000, "auto"), "자동 압축됐습니다", "기준보다 커서 압축된 것은 알리지 않음")
    hasnt(pc(300000, "manual"), "자동 압축됐습니다", "직접 압축한 것은 알리지 않음")


# ---------- 인계 ----------
def sec_인계():
    ready(); good()
    want(chk(), 0, f"바르게 채운 인계는 지나가야 함: {o()}")
    commit("인계")
    want(chk(), 0, f"인계를 커밋한 뒤에도 지나가야 함: {o()}")
    ready(); v.FOUR = f'사용자가 소수 둘째 자리로 정했다(사용자지시 {v.U}줄 "소수 둘째 자리")'; good()
    want(chk(), 0, f"줄 번호가 맞는 사용자 결정은 지나가야 함: {o()}")
    ready(); shutil.copy(p(".claude/handoff/_양식.md"), p(HANDOFF))
    want(chk(), 1, "채우지 않은 양식")
    ready(); write(p(HANDOFF), "| 작성 | %s |\n| 반영한 지시 | 사용자지시.md 9줄까지 |\n" % time.strftime("%Y-%m-%d %H:%M"))
    want(chk(), 1, "두 줄짜리 인계")
    for n in (1, 3, 4, 6, 7, 8, 9, 10):
        ready(); good()
        s = read(p(HANDOFF))                                   # n절의 내용을 비운다
        s = re.sub(rf"(^## {n}\. [^\n]*\n).*?(?=^## |\Z)", r"\1", s, flags=re.M | re.S); write(p(HANDOFF), s)
        want(chk(), 1, f"{n}절이 빈 인계")
    ready(); v.HASH = cap(git("rev-list", "--max-parents=0", "HEAD").out)[:7]; good()
    want(chk(), 1, "옛 커밋")
    ready(); v.HASH = "abc1234"; good()
    want(chk(), 1, "없는 커밋")
    ready(); good(); append(p("docs/a.md"), "z\n")
    want(chk(), 1, "커밋 안 한 파일이 있는데 없다고 적음")
    ready(); v.DIRTY = "있음"; good()
    want(chk(), 1, "없는데 있다고 적음")
    ready(); good(); sed_s(p(HANDOFF), r"^- docs/a.md$", "- docs/다른것.md")
    want(chk(), 1, "고친 파일을 틀리게 적음")
    for x in ["사용자가 교대 기준을 90만으로 정했다", "사용자 결정: 반올림", "사용자가 소수 셋째 자리로 정했다(사용자지시 1줄)", "사용자가 확정했다(사용자지시 999줄)", '사용자 2026-12-03: "하지 않은 말입니다"']:
        ready(); v.FOUR = x; good()
        want(chk(), 1, f"지어낸 사용자 말: {x}")
    ready(); good(); write(p(".claude/state/status"), "GATE\n")
    want(chk(), 1, "상태 파일과 다른 인계")
    ready(); v.FIVE = "관문 ① 승인 대기"; good()
    want(chk(), 1, "승인 대기인데 CONTINUE")
    ready(); v.GATE = "설계 확인 2026-12-03"; good()
    want(chk(), 1, "승인 기록에 없는 관문")
    ready(); user("관문 ⓪ 승인"); v.GATE = "관문 ⓪ 2026-12-03"; good()
    want(chk(), 0, f"승인 기록에 있는 관문은 지나가야 함: {o()}")
    ready(); v.UPTO = "3"; good()
    want(chk(), 1, "반영 안 한 말이 있음")
    ready(); v.UPTO = "3"; v.FIVE = "반영 안 한 지시"; good()
    want(chk(), 1, "반영 안 한 말의 이유가 없음")
    ready(); v.UPTO = "3"; v.FIVE = f"반영 안 한 지시: 4~{v.U}줄 — 화면이 아직 없어서 다음 단계에 반영"; good()
    want(chk(), 0, f"이유를 적은 미반영은 지나가야 함: {o()}")
    ready(); good()
    for i in range(1, 61):
        append(p(HANDOFF), f"- 줄 {i}\n")
    want(chk(), 1, "80줄을 넘은 인계")
    ready(); good(); sed_s(p(HANDOFF), r"^\| 작성 \|.*", "| 작성 | 2020-01-01 00:00 |")
    want(chk(), 0, f"오래된 작성 시각은 막지 않음: {o()}")
    has(cat(p(ALERTS)), "작성 시각", "오래된 작성 시각은 알림에 남김")
    ready(); good(); sed_s(p(HANDOFF), r"^\| 작성 \|.*", "| 작성 | 2999-01-01 00:00 |")
    want(chk(), 1, "미래의 작성 시각")
    ready(); good(); write(p(USERLOG), "# 사용자 지시\n")
    want(chk(), 1, "내 말 기록이 줄어듦")
    ready()
    for i in range(1, 21):
        os.makedirs(p("docs/b"), exist_ok=True); write(p("docs/b", f"{i}.md"), "a\n")
    commit(); O = script_out("changed-files.py")
    has(O, "docs/b/ (20개)", "고친 파일이 많으면 폴더로 묶음")


# ---------- 사라진 기록 ----------
def sec_사라진_기록():
    hand(); v.FOUR = FR; v.FIVE = FV; good()
    want(chk(), 0, f"앞 인계의 것을 그대로 두면 지나감: {o()}")
    hand(); v.FOUR = "화면 기술은 React"; v.FIVE = FV; good()
    want(chk(), 1, "이유가 짧아짐")
    has(o(), "사라졌습니다", "이유가 짧아지면 무엇이 사라졌는지 알림")
    hand(); v.FOUR = FR; good()
    want(chk(), 1, "답을 기다리는 질문이 사라짐")
    hand(); dec_(f"[조건][화면] {FR}"); v.FIVE = FV; good()
    want(chk(), 0, f"쌓는 기록으로 옮기면 지나감: {o()}")
    hand(); v.FOUR = FR; dec_(f"[끝남][진행] {FV} — 요구사항.md 3절에 반영"); good()
    want(chk(), 0, f"끝난 질문을 쌓으면 지나감: {o()}")
    hand(); v.FOUR = FR; v.FIVE = FV; sed_s(p(DEC), "20행", "30행"); commit(); good()
    want(chk(), 1, "쌓는 기록의 줄을 고침")
    hand(); v.FOUR = FR; v.FIVE = FV; sed_d(p(DEC), "20행"); good()
    want(chk(), 1, "쌓는 기록의 줄을 지움")
    hand(); v.FOUR = FR; v.FIVE = FV; good(); commit("중간"); v.FOUR = FR; v.FIVE = FV; good(); sed_s(p(HANDOFF), "^시험 프로젝트$", "시험 프로젝트 2")
    want(chk(), 0, f"한 세션에서 인계를 두 번 써도 지나감: {o()}")
    ready(); v.FOUR = "Word를 만든 스크립트는 /private/tmp/x/make.py에 있음"; good()
    want(chk(), 1, "임시 폴더 경로")
    ready(); v.FOUR = "확인용 그림은 /private/tmp/x/a.png에 있음(버려도 됨)"; good()
    want(chk(), 0, f"버려도 되는 임시 파일은 지나감: {o()}")
    ready(); append(p(DEC), "| 2026-12-03 | [정함] 표시할 것 | 근거 |\n")
    has(start("startup"), "표시할 것", "새 세션에 쌓는 기록을 보여 줌")


# ---------- 시작글과 기록 ----------
def sec_시작글과_기록():
    시작글_길이()
    시작글_조건_나누기()
    시작글_지도()
    시작글_고장과_새_기록()
    시작글_긴_인계와_링크()
    fresh()
    for _ in range(19):
        c = guard(100000, "mcp__claude-in-chrome__computer")
    want(c, "", "Chrome 19번까지는 조용함")
    has(guard(100000, "mcp__claude-in-chrome__computer"), "에이전트", "Chrome 20번에서 알림")
    want(guard(100000, "mcp__claude-in-chrome__computer"), "", "Chrome 21번은 다시 알리지 않음")
    want(guard(100000, "Read"), "", "다른 도구는 세지 않음")


def 시작글_길이():
    ready(); good(); commit("인계")
    for i in range(1, 151):
        row_(f"[정함][서버] 서버에서 정한 것 {i} 번째이고 이유가 조금 길게 적혀 있는 줄입니다. 이 줄은 자리가 없으면 나오지 않아도 됩니다")
    row_("[조건][화면] 반드시지킬것가나다"); row_("[실패][외부도구] 다시하면안되는것라마바"); row_("[조건][권한] 거둔조건사아자"); LN = grep_n(p(DEC), "거둔조건사아자"); commit("조건"); W = said_("거둔조건은이제빼줘"); row_(f'[취소][권한] 앞의 조건을 바꿈 (거둠 L{LN}) (사용자지시 {W}줄 "이제빼줘")'); commit("기록")
    O = full("startup"); short_("startup", "기록이 150줄이어도 시작글이 짧아야 함"); short_("compact", "압축 뒤 시작글도 짧아야 함")
    has(O, "반드시지킬것가나다", "조건은 글자 그대로 나와야 함")
    has(O, "다시하면안되는것라마바", "실패한 방법은 글자 그대로 나와야 함")
    hasnt(sed_range(O, "지킬 조건과 실패한", "^=== "), "거둔조건사아자", "거둔 조건은 빠져야 함")
    has(O, "[서버] 150줄: L", "지도에 주제마다 줄 번호가 나와야 함")
    has(O, "인계와 실제 비교", "비교표가 나와야 함")
    has(O, "시험 프로젝트", "인계가 나와야 함")
    has(O, "보여 주지 않은 것", "줄인 것을 알려야 함")
    user("아직반영안한말차카타")
    has(start("startup"), "아직반영안한말차카타", "반영 안 한 말은 나와야 함")
    write(t("long"), "".join(f"긴 말을 붙여 넣은 {i} 번째 줄이고 이 줄은 서른 글자가 넘어갑니다 하하하하\n" for i in range(1, 201))); user(cat(t("long"))); short_("startup", "긴 글을 붙여 넣어도 시작글이 짧아야 함"); O = full("startup")
    has(O, "여기부터 읽으세요", "중요한 것이 잘리면 맨 위에 알려야 함")
    has(O, "반드시지킬것가나다", "말이 길어도 조건은 남아야 함")
    has(O, "사용자지시.md", "어느 파일을 읽을지 알려야 함")


def 시작글_조건_나누기():
    ready()
    for i in range(1, 91):
        row_(f"[조건][서버] 지킬 조건 {i} 번째 줄이고 이 조건은 지워지면 안 되는 것이라 글자 그대로 나와야 하는데 아주 많이 쌓였습니다")
    commit(); good()
    want(chk(), 0, f"조건이 90줄이어도 교대할 수 있음: {o_head(300)}")
    short_("startup", "조건이 90줄이어도 시작글이 짧아야 함")
    C2 = sess(2); C3 = sess(3)
    want(grep_c(C2 + "\n" + C3, r"^- L.*\[조건\]\[서버\] 지킬 조건"), 90, "조건 90줄이 두 글에 빠짐없이 나와야 함")
    # 보통 길이(140자)의 조건 110줄: 두 글로 나뉘고 하나도 안 빠진다
    long_(110)
    want(chk(), 0, f"조건이 110줄이어도 교대할 수 있음: {o_head(300)}")
    short_("startup", "조건이 110줄이어도 시작글마다 짧아야 함"); C2 = sess(2); C3 = sess(3)
    for i in (1, 55, 109, 110):
        has(C2 + C3, f"긴조건 {i} 번", f"조건 {i} 번이 나와야 함")
    has(C3, "긴조건 110 번", "넘친 조건은 3/3에 나와야 함")
    has(sess(1), "시작글 3/3에", "1/3에 3/3의 줄 수가 나와야 함")
    hasnt(sess(1), "긴조건 1 번", "1/3에는 조건이 없어야 함")
    long_(140)
    want(chk(), 1, "두 글에 다 못 넣으면 교대를 막음")
    has(o(), "지우거나 합치거나 짧게 바꾸지 말고", "지우지 말라고 알려야 함")
    has(sess(1), "여기부터 읽으세요", "못 넣은 것을 1/3 맨 위에 알림")
    has(sess(3), "빠졌습니다", "못 넣은 것을 3/3에도 알림")
    short_("startup", "조건이 140줄이어도 시작글마다 짧아야 함")
    hasnt(cat(p(".claude/scripts/records.py")), "하나로 다시 적은 뒤", "조건을 합치라는 안내가 없어야 함")


def 시작글_지도():
    # 지도에는 모든 주제가 나오고, 최근 사용자 말보다 앞에 있다
    ready()
    for k in "하나 둘 셋 넷 다섯 여섯 일곱 여덟 아홉 열 열하나 열둘".split():
        for i in (1, 2, 3):
            row_(f"[정함][주제{k}] 정한 것 {i}")
    for i in range(1, 13):
        user(f"이미 반영한 말 {i} 번이고 자리를 차지하려고 길게 적은 말입니다 하하하하하하하하하하")
    good(); commit(); O = sess(1)
    for k in ("하나", "여섯", "열둘"):
        has(O, f"[주제{k}] 3줄", f"지도에 모든 주제가 나와야 함: {k}")
    has(O.split("=== 최근 사용자의 말", 1)[0], "=== 기록 지도", "지도가 최근 사용자 말보다 앞에 나와야 함")
    ready()
    for k in range(1, 41):
        row_(f"[정함][주제{k}] 정한 것이고 마지막 말이 조금 길게 적혀 있습니다 하하하하하")
    v.FOUR = "가나다라마바사아자차" * 330; good(); commit(); user("\n".join(lines(read(t("long")))[:60])); O = sess(1)   # $T/long은 시작글_길이()가 만들었다
    for k in (1, 20, 40):
        has(O, f"[주제{k}] 1줄", f"자리가 없어도 모든 주제의 이름은 나와야 함: {k}")
    unset("FOUR")
    for i in (1, 2, 3):
        has(sess(i), f"{i}/3", f"시작글마다 번호가 있어야 함: {i}")


def 시작글_고장과_새_기록():
    ready(); write(p(".claude/scripts/records.py"), "raise SystemExit(3)\n"); O = start("startup")
    has(O, "직접 읽으세요", "시작글이 고장 나면 알려야 함")
    has(sess(2), "직접 읽으세요", "2/3이 고장 나면 알려야 함")
    has(sess(3), "직접 읽으세요", "3/3이 고장 나면 알려야 함")
    commit(); good()
    want(chk(), 1, "기록 검사기가 고장 나면 막아야 함")
    has(o(), "고장 났습니다", "기록 검사기가 고장 났다고 알려야 함")
    hand(); v.FOUR = FR; v.FIVE = FV; dec_("종류 없는 새 줄"); good()
    want(chk(), 1, "종류 없는 새 기록")
    has(o(), "종류가 없습니다", "무엇이 없는지 알려야 함")
    LN = grep_n(p(DEC), "종류 없는 새 줄"); dec_(f"[정함][화면] 전혀 다른 말로 바꿔 씀 (다시 적음 L{LN})"); v.FOUR = FR; v.FIVE = FV; good()
    want(chk(), 1, "다시 적으며 내용을 바꿈")
    hand(); v.FOUR = FR; v.FIVE = FV; dec_("종류 없는 새 줄"); dec_("[정함][화면] 종류 없는 새 줄 (다시 적음 L%s)" % grep_n(p(DEC), "종류 없는 새 줄")); good()
    want(chk(), 0, f"같은 글로 다시 적으면 지나감: {o()}")
    hand(); v.FOUR = FR; v.FIVE = FV; dec_("종류 없는 새 줄"); dec_("[정함][화면] 종류 없는 새 줄 (L%s 다시 적음)" % grep_n(p(DEC), "종류 없는 새 줄")); good()
    want(chk(), 0, f"순서를 바꿔 적어도 지나감: {o()}")
    hand(); v.FOUR = FR; v.FIVE = FV; dec_("[정함][여덟글자를넘는긴주제] 새 줄"); good()
    want(chk(), 1, "너무 긴 주제")
    hand(); v.FOUR = FR; v.FIVE = FV; dec_("[정함][로그인] 쿠키는 열두 시간"); good()
    want(chk(), 0, f"새 주제는 지나감: {o()}")
    has(start("startup"), "- [로그인] 1줄: L", "새 주제도 지도에 나와야 함")
    hand(); v.FOUR = FR; v.FIVE = FV; dec_("[취소][화면] 앞의 것을 바꿈 (거둠 L9999)"); good()
    want(chk(), 1, "없는 줄을 거둠")
    hand(); v.FOUR = FR; v.FIVE = FV
    rows = read(p(DEC)).splitlines(); i = next(k for k, x in enumerate(rows) if x.startswith("|---"))   # 표의 머리 바로 아래에 한 줄을 끼운다
    rows.insert(i + 1, "| 2026-12-03 | [정함][화면] 가운데에 끼운 줄 | 근거 |"); write(p(DEC), "\n".join(rows) + "\n")
    commit(); good()
    want(chk(), 1, "가운데에 끼워 넣음")
    has(o(), "끼워 넣", "끼워 넣은 것을 알려야 함")
    hand(); v.FOUR = FR; v.FIVE = FV; append(p(DEC), "표가 아닌 글\n"); commit(); good()
    want(chk(), 1, "표가 아닌 새 기록")
    hand(); v.FOUR = FR; v.FIVE = FV; append(p(DEC), "[정함][화면] 말머리는 있지만 표가 아닌 글\n"); commit(); good()
    want(chk(), 1, "말머리만 있고 표가 아닌 새 기록")
    has(o(), "표의 줄로", "표로 적으라고 알려야 함")
    hand(); v.FOUR = FR; v.FIVE = FV; json_edit(p(".claude/harness.json"), lambda d: d.update(topics=["지도"])); dec_("[정함][지도] 프로젝트가 정한 주제"); good()
    want(chk(), 0, f"harness.json의 주제를 씀: {o()}")
    hand(); v.FOUR = FR; v.FIVE = FV; good()
    want(chk(), 0, f"앞 세션의 옛 기록은 말머리가 없어도 지나감: {o()}")


def 시작글_긴_인계와_링크():
    ready(); LONG = "가나다라마바사아자차" * 460; v.FOUR = LONG; good()
    want(chk(), 1, "4,500자를 넘은 인계")
    has(o(), "4절 4", "어느 절이 긴지 알려야 함")
    ready(); LONG = "가나다라마바사아자차" * 340; v.FOUR = LONG; good()
    want(chk(), 0, f"3,800자쯤이면 막지 않음: {o_head(300)}")
    has(cat(p(ALERTS)), "3500자 아래", "3,500자를 넘으면 알림에 남김")
    want(subsh(link, "`docs/긴문서.md:10~40` — 화면을 고칠 때"), 0, f"줄을 적은 링크는 지나감: {o()}")
    want(subsh(link, "`docs/긴문서.md` 3절 — 화면을 고칠 때"), 0, f"절을 적은 링크는 지나감: {o()}")
    want(subsh(link, "`docs/a.md` — 짧은 파일"), 0, f"짧은 파일은 통째로 적어도 지나감: {o()}")
    want(subsh(link, "`docs/긴문서.md` — 다 읽기"), 1, "긴 파일을 통째로 적음")
    want(subsh(link, "`docs/없는문서.md` — 읽기"), 1, "없는 파일을 적음")
    want(subsh(link, "`docs/긴문서.md:10~9000` — 읽기"), 1, "없는 줄을 적음")


# ---------- 서브에이전트에게 조건 보내기 ----------
def sec_서브에이전트에게_조건_보내기():
    ready(); row_("[조건][서버] 에이전트도지킬것"); row_("[실패][서버] 에이전트도하지말것"); row_("[정함][서버] 조건이아닌것"); commit()
    want(jq_r(dig(settings(), "hooks", "SubagentStart", 0, "matcher")), "*", "모든 에이전트에게 보내야 함")
    O = sub(1)
    has(O, "에이전트도지킬것", "에이전트가 조건을 받아야 함")
    has(O, "에이전트도하지말것", "에이전트가 실패한 방법을 받아야 함")
    hasnt(O, "조건이아닌것", "정함은 보내지 않음")
    has(O, "에이전트용 1/2", "1/2 번호가 있어야 함")
    has(sub(2), "에이전트용 2/2", "2/2 번호가 있어야 함")
    row_("[조건][서버] 방금더한조건")
    has(sub(1), "방금더한조건", "커밋하지 않은 새 조건도 바로 받아야 함")
    commit(); W = said_("방금 더한 것은 빼줘"); row_('[끝남][서버] 뺌 (거둠 L%s) (사용자지시 %s줄 "더한 것은 빼줘")' % (ln_("방금더한조건"), W))
    hasnt(sub(1), "방금더한조건", "사용자 말로 거둔 조건은 받지 않음")
    long_(110); C1 = sub(1); C2 = sub(2)
    want(grep_c(C1 + "\n" + C2, "긴조건"), 110, "조건 110줄이 두 글에 빠짐없이 가야 함")
    for c in (C1, C2):
        n = len_(c)
        say(n <= 9600, f"에이전트에게 보내는 글이 짧아야 함({n}자)")
    write(p(".claude/scripts/records.py"), "raise SystemExit(3)\n")
    has(sub(1), "직접 읽으세요", "고장 나면 에이전트에게 알려야 함")
    has(sub(2), "직접 읽으세요", "고장 나면 둘째 글도 알려야 함")
    for a in ("backend-dev", "frontend-dev", "qa"):
        has(cat(p(".claude/agents", a + ".md")), "conds a1", f"안 보일 때 읽는 법이 에이전트 지침에 있어야 함: {a}")


# ---------- 거둠과 참고 ----------
def sec_거둠과_참고():
    for x in ["(L%s)", "(L%s 참고)", "L%s 참고", "(L%s 캐시)"]:
        ready(); row_("[조건][권한] 손님결제금지"); commit(); start("startup"); append(p(DEC), "| 2026-12-03 | [끝남][서버] 결제 API를 만듦 | %s 을 봄 |\n" % x.replace("%s", ln_("손님결제금지"))); commit(); good()
        want(chk(), 0, f"줄 번호를 참고로 적어도 지나감: {x} {o()}")
        want(keep_("손님결제금지"), "남음", f"참고로 적은 조건은 남아야 함: {x}")
    ready(); row_("[조건][권한] 손님결제금지"); commit(); start("startup"); row_("[끝남][서버] 결제 API (L%s)" % ln_("손님결제금지")); commit(); good(); chk()
    has(cat(p(ALERTS)), "참고만", "거두려던 것일 수 있다고 알림")
    ready(); row_("[조건][권한] 손님결제금지"); commit(); start("startup"); W = said_("결제를 이제 열어줘"); row_('[끝남][서버] 결제를 열기로 함 (거둠 L%s) (사용자지시 %s줄 "이제 열어줘")' % (ln_("손님결제금지"), W)); commit(); good()
    want(chk(), 0, f"사용자가 한 말이 있으면 거둘 수 있음: {o()}")
    want(keep_("손님결제금지"), "빠짐", "거둔 조건은 빠져야 함")
    has(start("startup"), "거둠: “[조건][권한] 손님결제금지", "새 세션에 무엇을 거뒀는지 보여 줌")
    ready(); row_("[조건][권한] 손님결제금지"); commit(); start("startup"); row_("[정함][서버] 결제를 바꿈 (거둠 L%s)" % ln_("손님결제금지")); commit(); good()
    want(chk(), 1, "정함 줄에서 거둠")
    want(keep_("손님결제금지"), "남음", "정함 줄은 조건을 거두지 못함")
    ready(); row_("[정함][서버] 쪽수는스무줄로"); row_("[정함][서버] 쪽수를 쓰는 곳 (L%s)" % ln_("쪽수는스무줄로")); commit()
    has(sed_range(start("startup"), "최근 쌓은 기록"), "쪽수는스무줄로", "정함 줄이 앞줄을 참고해도 앞줄이 보여야 함")


# ---------- 조건과 실패는 모두 사용자 말이 있어야 거둔다 ----------
def sec_조건과_실패는_모두_사용자_말이_있어야_거둔다():
    for q in ("조건", "실패"):
        for k in ("끝남", "취소"):
            ready(); row_(f"[{q}][권한] 손님결제금지"); commit(); start("startup"); row_("[%s][서버] 이제 필요 없음 (거둠 L%s)" % (k, ln_("손님결제금지"))); commit(); good()
            want(chk(), 1, f"[{q}]을 사용자 말 없이 [{k}]으로 거둠")
            has(o(), "거두지 말고 사용자에게", f"왜 막는지 알려야 함: {q} {k}")
            want(keep_("손님결제금지"), "남음", f"사용자 말 없이 거둔 [{q}]은 시작글에 계속 나옴")
    ready(); row_("[조건][권한] 손님결제금지"); commit(); start("startup"); row_("[끝남][서버] 열기로 함 (거둠 L%s) (사용자지시 %s줄)" % (ln_("손님결제금지"), v.U)); commit(); good()
    want(chk(), 1, "말 조각 없이 줄 번호만으로 거둠")
    want(keep_("손님결제금지"), "남음", "줄 번호만으로는 거두지 못함")
    ready(); row_("[조건][권한] 손님결제금지"); commit(); start("startup"); W = said_("결제를 이제 열어줘"); row_('[끝남][서버] 열기로 함 (거둠 L%s) (사용자지시 %s줄 "하지 않은 말")' % (ln_("손님결제금지"), W)); commit(); good()
    want(chk(), 1, "없는 말로 거둠")
    want(keep_("손님결제금지"), "남음", "없는 말로는 거두지 못함")
    ready(); time.sleep(1.2); row_("[조건][권한] 손님결제금지"); commit(); start("startup"); row_('[끝남][서버] 열기로 함 (거둠 L%s) (사용자지시 %s줄 "소수 둘째 자리")' % (ln_("손님결제금지"), v.U)); commit(); good()
    want(chk(), 1, "조건을 적기 전에 한 말로 거둠")
    want(keep_("손님결제금지"), "남음", "조건보다 앞선 말로는 거두지 못함")
    ready(); row_("[정함][서버] 쪽수는스무줄로"); commit(); start("startup"); row_("[취소][서버] 쪽수는 서른 줄로 (거둠 L%s)" % ln_("쪽수는스무줄로")); commit(); good()
    want(chk(), 0, f"정함은 사용자 말 없이도 거둘 수 있음: {o()}")


# ---------- 사용자가 정한 조건 ----------
def sec_사용자가_정한_조건():
    for k in ("취소", "끝남"):
        ucond(); row_(f"[{k}][권한] 누구나 지움 (거둠 L{v.V})"); commit(); good()
        want(chk(), 1, f"사용자 조건을 사용자 말 없이 거둠: {k}")
        has(o(), "그 뒤에 사용자가 한 말", "왜 막는지 알려야 함")
    ready(); row_(f'[정함][권한] 관리자만 지움 (사용자지시 {v.U}줄 "소수 둘째")'); commit(); start("startup"); row_("[취소][권한] 누구나 지움 (거둠 L%s)" % ln_("관리자만 지움")); commit(); good()
    want(chk(), 1, "사용자가 정한 것을 사용자 말 없이 거둠")
    has(o(), "사용자가 정한 것", "사용자가 정한 것이라고 알려야 함")
    ucond(); row_(f'[취소][권한] 누구나 지움 (거둠 L{v.V}) (사용자지시 {v.U}줄 "소수 둘째")'); commit(); good()
    want(chk(), 1, "옛 말을 근거로 거둠")
    ucond(); user("지우기는 누구나 할 수 있게 바꿔줘"); N = grep_n(p(USERLOG), "^> 지우기는"); row_(f'[취소][권한] 누구나 지움 (거둠 L{v.V}) (사용자지시 {N}줄 "하지 않은 말")'); commit(); good()
    want(chk(), 1, "새 말에 없는 조각으로 거둠")
    ucond(); user("지우기는 누구나 할 수 있게 바꿔줘"); N = grep_n(p(USERLOG), "^> 지우기는"); row_(f'[취소][권한] 누구나 지움 (거둠 L{v.V}) (사용자지시 {N}줄 "누구나 할 수 있게")'); commit(); good()
    want(chk(), 0, f"새로 한 말이 있으면 거둘 수 있음: {o()}")


# ---------- 사용자 말의 인용 ----------
def sec_사용자_말의_인용():
    want(subsh(cite, '로그인은 하지 않는다(사용자지시 @U줄 "로그인")'), 1, "그 줄에 없는 말을 인용")
    has(o(), "합계는 소수", "그 줄의 원문을 보여 줘야 함")
    want(subsh(cite, "합계는 소수로(사용자지시 @U줄)"), 1, "조각 없는 인용")
    has(o(), "함께 적으세요", f"조각이 없다고 알려야 함: {o()}")
    want(subsh(cite, '합계는 소수로(사용자지시 @U줄 "합계")'), 1, "너무 짧은 조각")
    want(subsh(cite, '합계(사용자지시 999줄 "합계는 소수")'), 1, "없는 줄의 인용")
    want(subsh(cite, '합계는 소수로(사용자지시 @U줄 "소수 둘째 자리")'), 0, f"맞는 인용은 지나감: {o()}")
    want(subsh(cite, '그대로 함(사용자지시 @G줄 "응")'), 0, f"짧은 말은 줄 전체면 지나감: {o()}")
    want(subsh(cite, '그대로 함(사용자지시 @U~@G줄 "둘째 자리까지")'), 0, f"여러 줄에서 하나를 인용: {o()}")
    want(subsh(cite, '함(사용자지시 @U줄 "소수 둘째", @G줄 "응")'), 0, f"두 줄을 따로 인용: {o()}")
    want(subsh(cite, '함(사용자지시 @U줄 "소수 둘째", @G줄 "아니")'), 1, "둘째 인용이 틀림")
    want(subsh(cite, "그 뒤의 말은 사용자지시.md @U줄부터 읽는다"), 0, f"읽을 곳을 적은 것은 인용이 아님: {o()}")
    ready(); append(p(DEC), "| 2026-12-03 | [정함][화면] 소수로 | 사용자지시 %s줄 |\n" % v.U); commit(); good()
    want(chk(), 1, "쌓는 기록의 조각 없는 인용")
    ready(); append(p(DEC), "| 2026-12-03 | [정함][화면] 소수로 | 사용자지시 %s줄 |\n" % v.U); commit(); start("startup"); append(p("docs/a.md"), "z\n"); commit(); good()
    want(chk(), 0, f"앞 세션이 남긴 조각 없는 인용은 지나감: {o()}")
    ready(); v.FOUR = f"합계는 소수로(사용자지시 {v.U}줄)"; good(); commit("인계"); start("startup"); append(p("docs/a.md"), "z\n"); commit(); good()
    want(chk(), 0, f"앞 인계에서 그대로 둔 인용은 지나감: {o()}")


# ---------- 하던 일과 검증 ----------
def sec_하던_일과_검증():
    work(W3); good()
    want(chk(), 1, "하던 일이 사라짐")
    has(o(), "결제 화면", "무엇이 사라졌는지 알려야 함")
    work(W3); v.THREE = "결제 화면 | 끝남 | 없음 | frontend/a"; good()
    want(chk(), 1, "끝났다고만 바꾸고 기록이 없음")
    work(W3); dec_("[끝남][화면] 결제 화면의 오류 문구와 빈 목록 — frontend/a"); good()
    want(chk(), 0, f"끝난 일을 쌓으면 지나감: {o()}")
    work(W3); v.THREE = W3; good()
    want(chk(), 0, f"그대로 두면 지나감: {o()}")
    work(W3); v.EIGHT = "결제 화면 | 미검증 | 오류 문구, 빈 목록"; good()
    want(chk(), 0, f"8절로 옮기면 지나감: {o()}")
    work(W3); v.THREE = "결제 화면 | 진행 | 빈 목록 | frontend/a"; good()
    want(chk(), 0, f"남은 것이 줄면 막지 않음: {o()}")
    has(cat(p(ALERTS)), "줄었습니다", "남은 것이 줄면 알림에 남김")
    commit("인계")
    has(start("startup"), "줄었습니다", "알림이 다음 세션 시작글에 나와야 함")
    work("", W8); good()
    want(chk(), 1, "실패한 시험이 사라짐")
    work("", W8); v.EIGHT = "권한 시험 | 통과 | 없음"; good()
    want(chk(), 1, "기록 없이 통과로 바뀜")
    work("", W8); v.EIGHT = "권한 시험 | 통과 | 없음"; dec_("[끝남][권한] 권한 시험 통과 — 만료를 처리함"); good()
    want(chk(), 0, f"통과를 기록하면 지나감: {o()}")
    work("", "권한 시험 | 통과 | 없음"); good()
    want(chk(), 0, f"통과한 시험은 빼도 지나감: {o()}")
    ready(); v.THREE = "결제 화면을 만드는 중이고 오류 문구가 남음"; good()
    want(chk(), 1, "3절을 양식대로 적지 않음")
    ready(); v.EIGHT = "권한 시험 | 잘 됨 | 없음"; good()
    want(chk(), 1, "8절의 결과를 양식대로 적지 않음")
    work("옛 양식으로 적은 일"); v.THREE = "옛 양식으로 적은 일"; good()
    want(chk(), 0, f"옛 양식 줄을 그대로 두면 지나감: {o()}")
    ready(); good(); chk()
    say(not os.path.lexists(p(ALERTS)), "알릴 것이 없으면 알림 파일이 없어야 함")
    ready(); good(); os.makedirs(p(CTX), exist_ok=True); write(p(ALERTS), "지난 알림\n"); chk()
    say(not os.path.lexists(p(ALERTS)), "알릴 것이 없어지면 지난 알림을 지워야 함")


# ---------- 대조할 것 ----------
def sec_대조할_것():
    ready(); good(); commit("인계")
    has(start("startup"), "대조할 것 0건", "새 인용이 없으면 0건")
    ready(); v.FOUR = f'합계는 소수로 함(사용자지시 {v.U}줄 "소수 둘째 자리")'; good(); commit("인계"); O = start("startup")
    has(O, f"↔ {v.U}줄 “합계는 소수 둘째 자리까지 보여줘”", "새 인용은 원문과 나란히 나와야 함")
    has(start("startup"), f"↔ {v.U}줄", "커밋 없이 다시 열어도 대조할 것이 남아야 함")
    want(script_rc("resume-check.py"), 0, "대조할 것이 있어도 비교표는 다름이 아님")
    has(script_out("records.py", "compare"), f"↔ {v.U}줄", "compare로 모두 볼 수 있어야 함")
    start("startup"); append(p("docs/a.md"), "z\n"); commit(); good(); commit("인계")
    hasnt(start("startup"), f"↔ {v.U}줄", "앞에서 대조한 것은 다음 세션에 다시 나오지 않음")
    ready(); user("첫째 요구는 이것이고\n둘째 요구는 저것이고\n셋째 요구는 그것이야"); good(); commit("인계")
    has(start("startup"), "반영했다고 한 긴 말", "반영했다고 한 긴 말이 나와야 함")
    ready()
    for i in range(1, 41):
        row_(f'[정함][화면] 길게 적은 {i} 번째 정한 것이고 이유가 있음 (사용자지시 {v.U}줄 "소수 둘째 자리")')
    commit(); good(); commit("인계"); O = start("startup"); short_("startup", "대조할 것이 많아도 시작글이 짧아야 함")
    has(O, "records.py compare", "넘치면 모두 보는 법을 알려야 함")


# ---------- 옛 기록의 색인 ----------
def sec_옛_기록의_색인():
    idx_()
    has(start("startup"), "주제를 모르는 옛 기록 3줄", "색인이 없으면 옛 기록을 묶어서 알려 줌")
    has(script_out("records.py", "topic", "미분류"), f"L{v.B} 옛날에표시없이쓴정함", "미분류를 모두 볼 수 있어야 함")
    write(v.I, f"# 줄\t종류\t주제\n{v.A}\t조건\t권한\n{v.B}\t정함\t데이터\n"); commit(); good()
    want(chk(), 0, f"바른 색인은 지나감: {o()}")
    O = full("startup")
    has(O, f"- L{v.A} [조건] 옛날에표시없이쓴조건", "색인의 조건은 글자 그대로 나와야 함")
    has(O, f"- [데이터] 1줄: L{v.B}", "색인의 주제가 지도에 나와야 함")
    has(O, "주제를 모르는 옛 기록 1줄", "남은 것을 알려 줘야 함")
    has(script_out("records.py", "topic", "데이터"), f"L{v.B} [정함] 옛날에표시없이쓴정함", "한 주제를 모두 볼 수 있어야 함")
    good(); commit("인계"); start("startup"); write(v.I, f"{v.A}\t정함\t권한\n{v.B}\t정함\t데이터\n"); commit(); good()
    want(chk(), 1, "색인에서 조건을 뺌")
    row_(f"[취소][권한] 앞의 조건을 바꿈 (거둠 L{v.A})"); commit(); good()
    want(chk(), 1, "색인을 바꾸고 사용자 말 없이 거둠")
    want(keep_("옛날에표시없이쓴조건"), "남음", "색인을 바꿔도 조건은 시작글에 계속 나옴")
    start("startup"); append(p("docs/a.md"), "z\n"); row_(f"[취소][권한] 다음 세션에서 또 거둠 (거둠 L{v.A})"); commit(); good()
    want(chk(), 1, "다음 세션에서도 사용자 말 없이는 거두지 못함")
    idx_(); write(v.I, f"{v.A}\t조건\t권한\n{v.B}\t정함\t데이터\n"); commit(); good(); commit("인계"); start("startup"); W = said_("그 조건은 빼줘"); row_(f'[취소][권한] 앞의 조건을 바꿈 (거둠 L{v.A}) (사용자지시 {W}줄 "조건은 빼줘")'); write(v.I, f"{v.A}\t정함\t권한\n{v.B}\t정함\t데이터\n"); commit(); good()
    want(chk(), 0, f"사용자 말로 거둔 조건은 색인에서 바꿔도 됨: {o()}")
    want(keep_("옛날에표시없이쓴조건"), "빠짐", "사용자 말로 거둔 색인의 조건은 빠짐")
    for x in ["@A\t끝남\t권한", "@A\t취소\t권한", "9999\t정함\t권한", "@E\t정함\t권한", "@S\t정함\t권한", "@A 조건 권한", "@A\t조건\t여덟글자를넘는긴주제"]:
        idx_(); x = x.replace("@A", v.A); x = x.replace("@E", ln_("주제 없이 끝난")); x = x.replace("@S", ln_("새로 쓴 것")); write(v.I, x + "\n"); commit(); good()
        want(chk(), 1, f"틀린 색인: {x}")
    idx_(); write(v.I, f"{v.A}\t조건\t권한\n{v.A}\t정함\t화면\n"); commit(); good()
    want(chk(), 1, "색인에 같은 줄을 두 번 적음")


# ---------- 말 기록이 실패할 때 ----------
def sec_말_기록이_실패할_때():
    for x in ["{깨진 입력", "", "[]", '{"session_id":"a"}', '{"hook_event_name":"UserPromptSubmit","session_id":"a"}']:
        ready()
        has(hook_(x), "적지 못했습니다", f"말을 못 적으면 바로 알림: {x}")
        say(size(p(CTX, "user-hook-err")) > 0 and ls_any(p(CTX, "user-broken")), f"못 적은 글을 따로 두어야 함: {x}")
        good()
        want(chk(), 1, f"못 적은 말이 있으면 교대를 막음: {x}")
    ready(); os.chmod(p(USERLOG), 0o400)
    has(hook_('{"hook_event_name":"UserPromptSubmit","session_id":"a","prompt":"못적는말"}'), "적지 못했습니다", "파일에 못 쓰면 알림")
    os.chmod(p(USERLOG), 0o600)
    ready()
    want(hook_('{"hook_event_name":"UserPromptSubmit","session_id":"a","prompt":"보통 말"}'), "", "평소에는 대화에 아무것도 넣지 않음")
    want(hook("record-user.py", "{깨짐", env={"HARNESS_UNATTENDED": "1"}), "", "무인 실행은 조용함")
    want(hook_('{"hook_event_name":"PostToolUse","tool_name":"Read","session_id":"a"}'), "", "다른 도구는 조용함")
    say(not os.path.lexists(p(CTX, "user-hook-err")), "평소에 오류 표시가 남지 않아야 함")
    ready(); user("/btw 관리자 화면은 숨겨줘")
    has(cat(p(USERLOG)), "> /btw 관리자 화면은 숨겨줘", "/btw 뒤의 말도 적어야 함")
    ready(); ask_({"answers": {"무엇?": "파랑으로"}})
    has(cat(p(USERLOG)), "답: 파랑으로", "질문 창의 답을 적어야 함")
    B = read(p(USERLOG)).count("\n"); ask_({"answers": {}})
    want(read(p(USERLOG)).count("\n"), B, "답하지 않고 닫으면 적지 않음")
    ask_({"result": "모양이 바뀐 답"})
    has(cat(p(USERLOG)), "모양이 바뀐 답", "답의 모양이 바뀌어도 적어야 함")
    ready(); tam_(); good()
    want(chk(), 1, "내 말의 원문이 같은 줄 수로 바뀜")
    has(o(), "앞부분이", "원문이 바뀐 것을 알려야 함")
    ready(); tam_(); user("다음 말"); good()
    want(chk(), 1, "바뀐 뒤에 말을 더 해도 흔적이 남아야 함")
    has(o(), "바뀐 적이", "흔적을 알려야 함")
    ready(); append(p(USERLOG), "\n> 내가 직접 덧붙인 말\n"); user("다음 말"); good()
    want(chk(), 0, f"내가 맨 끝에 덧붙인 것은 괜찮음: {o()}")
    ready()
    if os.path.lexists(p(CTX, "user-sha")):
        os.remove(p(CTX, "user-sha"))
    good()
    want(chk(), 0, f"지문이 아직 없으면 막지 않음: {o()}")


# ---------- 멀쩡한 것을 막지 않기 ----------
def sec_멀쩡한_것을_막지_않기():
    for x in ["사용자 권한 구조를 JWT로 정함", "고객이 주문을 확정했을 때 알림을 보냄", "사용자가 파일을 선택했을 때 단추가 켜짐", "임시 폴더에 올린 파일은 한 시간 뒤 지움", "응답 시간은 (L3 캐시) 기준으로 잼", "올린 파일은 backend/tmp/에 둠"]:
        ready(); v.FOUR = x; good()
        want(chk(), 0, f"기능 설명은 지나가야 함: {x} {o()}")
    want(subsh(link, "`docs/a.md:1~1` — `user.role`과 `req.body`, `application/json`을 고칠 때"), 0, f"10절의 변수 이름은 파일이 아님: {o()}")
    want(subsh(link, "`docs/없는폴더/` — 읽기"), 1, "없는 폴더를 적음")
    ready(); v.FOUR = "L9 한 쪽에 보여 줄 행의 수"; good(); commit("인계"); start("startup"); append(p("docs/a.md"), "z\n"); commit(); unset("FOUR"); good()
    want(chk(), 0, f"줄 번호만 적은 것은 빼도 지나감: {o()}")
    ready(); good(); commit("인계"); sed_s(p(HANDOFF), "`docs/a.md` 읽기", "`user.role`을 보고 `docs/a.md` 읽기"); commit(); r = script("resume-check.py"); write(t("o"), r.out)
    want(r.rc, 0, f"2절의 변수 이름은 없는 파일이 아님: {o()}")


# ---------- 여러 번 교대해도 이어지는지 ----------
def sec_여러_번_교대해도_이어지는지():
    ready(); user("화면 글자는 한글로만 해줘 처음말"); row_("[조건][화면] 조건하나는그대로"); row_("[실패][서버] 실패하나는그대로"); row_("[정함][데이터] 정함하나는링크로"); row_("옛날에표시없이쓴것"); good(); commit("1"); write(p(INDEX), "%s\t정함\t환경\n" % ln_("표시없이쓴것")); commit("색인")
    for i in (2, 3, 4, 5, 6):
        start("startup"); append(p("docs/a.md"), f"{i}\n")
        for k in range(1, 9):
            row_(f"[정함][서버] 세션 {i} 에서 정한 것 {k} 번이고 이유를 조금 길게 적어 둠")
        user(f"다음 일 {i} 번을 해줘"); commit(f"일{i}"); good()
        want(chk(), 0, f"{i} 번째 교대가 지나가야 함: {o()}")
        commit(f"인계{i}")
    O = full("startup")
    has(O, "조건하나는그대로", "6번 교대해도 조건이 나와야 함")
    has(O, "실패하나는그대로", "6번 교대해도 실패한 방법이 나와야 함")
    has(O, "- [데이터] 1줄: L%s" % ln_("정함하나는링크로"), "6번 교대해도 정한 것의 링크가 나와야 함")
    has(O, "- [환경] 1줄: L%s" % ln_("표시없이쓴것"), "6번 교대해도 옛 기록의 링크가 나와야 함")
    has(cat(p(USERLOG)), "처음말", "6번 교대해도 내 말의 원본이 있어야 함")
    short_("startup", "6번 교대해도 시작글이 짧아야 함")


# ---------- 승인 이름 ----------
def sec_승인_이름():
    fresh(); write(p("설계_요약.md"), "요약\n"); write(p("성공기준.md"), "기준\n")
    user("성공기준 승인. 커밋해")
    want(wr("성공기준.md"), 2, "띄어쓰기 없이 쳐도 성공 기준이 잠김")
    user("설계확인 승인")
    want(wr("backend/a.py"), 0, "띄어쓰기 없이 쳐도 설계 확인 승인")
    user("관문 0 승인. 설계 전에 먼저")
    has(cat(p(APPROVALS)), "| 관문 ⓪ | 승인", "관문 0을 관문 ⓪으로 적음")
    user("관문2 승인")
    has(cat(p(APPROVALS)), "| 관문 ② | 승인", "관문2를 관문 ②로 적음")
    ready(); append(p(APPROVALS), "- 2026-12-03 11:00:00 | 관문 0 | 승인 | 없음 | x\n"); v.GATE = "관문 ⓪ 2026-12-03"; good()
    want(chk(), 0, f"옛 이름으로 적힌 승인도 알아봄: {o()}")


# ---------- 새 세션 비교표 ----------
def sec_새_세션_비교표():
    ready(); good(); commit("인계")
    want(cmp_(), 0, f"맞는 인계는 다른 것 0개: {o()}")
    append(p("docs/a.md"), "z\n")
    want(cmp_(), 1, "커밋 안 한 파일이 다름")
    ready(); good(); commit("인계"); append(p("docs/a.md"), "z\n"); commit()
    want(cmp_(), 1, "마지막 커밋이 다름")
    ready(); good(); commit("인계"); user("하나 더 해줘")
    want(cmp_(), 1, "반영 안 한 말이 있음")
    has(o(), "반영한 내 말", "비교표에 내 말이 나와야 함")
    ready(); good(); sed_s(p(HANDOFF), "`docs/a.md` 읽기", "`docs/없음.md` 읽기"); commit()
    want(cmp_(), 1, "다음에 할 파일이 없음")
    sed_s(p(HANDOFF), "`docs/없음.md` 읽기", "`docs/없음.md` (새 파일) 쓰기"); commit()
    want(cmp_(), 0, f"새로 만들 파일은 다르다고 하지 않음: {o()}")
    sed_s(p(HANDOFF), "마지막 커밋: `[0-9a-f]*`", "마지막 커밋: 없음"); commit()
    want(cmp_(), 1, "커밋이 있는데 없다고 적음")
    git("checkout", "-q", "--orphan", "빈가지"); sed_s(p(HANDOFF), "커밋 안 한 파일: 없음", "커밋 안 한 파일: 있음")
    want(cmp_(), 0, f"첫 커밋 전에는 커밋이 없는 것이 맞음: {o()}")
    has(start("startup"), "인계와 실제 비교", "시작할 때 비교표가 나와야 함")


# ---------- 교대 실행 ----------
def sec_교대_실행():
    os.makedirs(t("l"), exist_ok=True); ready(); os.makedirs(p(".claude/state/logs"), exist_ok=True); good(); commit("인계")
    want(swap(), "닫음", f"준비됨이고 검사를 통과하면 교대: {cat(t('so'))}")
    ready(); os.makedirs(p(".claude/state/logs"), exist_ok=True); good(); sed_s(p(HANDOFF), r"\| 교대 \| 준비됨 \|", "| 교대 | 진행 중 |"); commit("인계")
    want(swap(), "안닫음", "단계가 안 끝났으면 닫지 않음")
    ready(); os.makedirs(p(".claude/state/logs"), exist_ok=True); v.FOUR = "사용자가 90만으로 정했다"; good(); commit("인계")
    want(swap(), "안닫음", "검사에 걸리면 닫지 않음")


# ════════════════════════════ 뒷부분의 도우미 (검토 · 인계 커밋 · 교대 표시 · 둘째 창) ════════════════════════════
def env_(env, fn, *args):
    """bash의 `X=1 함수 인자…`: 그 함수가 도는 동안만 환경변수를 넣고 끝나면 되돌린다 → 함수가 준 값"""
    keep = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return fn(*args)
    finally:
        for k, x in keep.items():
            if x is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = x


def rm_f(path):
    """ rm -f 파일 """
    if os.path.lexists(path):
        os.remove(path)


def to_o(r):
    """ … > "$T/o" 2>&1; echo $? : 받은 stdout을 $T/o에 남기고 끝 코드를 준다(합쳐 받으려면 merge=True로 돌린 것을 준다)"""
    write(t("o"), r.out)
    return r.rc


def grep_(path, pattern):
    """ "$(grep 패턴 파일)": 맞는 줄들(줄바꿈으로 이음, 없으면 "")"""
    return "\n".join(x for x in lines(read(path)) if re.search(pattern, x))


def head_n(path, n):
    """ "$(head -n n 파일)" """
    return "\n".join(lines(read(path))[:n])


def tail_n(path, n):
    """ "$(tail -n n 파일)" """
    return "\n".join(lines(read(path))[-n:])


def jq_file(path, *keys):
    """ "$(jq -r .a.b 파일 2>/dev/null)": 파일이 없거나 JSON이 아니면 "" """
    try:
        return jq_r(dig(json.loads(read(path)), *keys))
    except ValueError:
        return ""


def lib(code, *args):
    """프로젝트의 harness_lib을 불러 한 줄을 계산한다(bash 시험의 python3 -I -c '…import harness_lib as h; …' "$P" 인자…).
    code 안에서 h가 harness_lib이고 sys.argv[1]이 $P, sys.argv[2:]가 인자다 → 끝의 줄바꿈을 뗀 stdout"""
    head = 'import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1] + "/.claude/scripts"); import harness_lib as h; '
    return cap(run([sys.executable, "-I", "-c", head + code, v.P] + list(args)).out)


# ---- 검토: 가짜 claude·agy·codex ($T/bin). 받은 폴더·인자·글을 $REVIEW_SPY.<이름>.* 에 남기고 정해진 답을 낸다 ----
FAKE_HEAD = r'''#!/usr/bin/env python3
# 시험용 가짜 @N@: 받은 것을 $REVIEW_SPY.@N@.* 에 남기고 정해진 답을 낸다 (harness-test.py가 만든다)
import os, sys, time
ARGS = sys.argv[1:]


def put(kind, s):                 # … > "$REVIEW_SPY.@N@.kind"
    with open(os.environ.get("REVIEW_SPY", "") + ".@N@." + kind, "wb") as f:
        f.write(s if isinstance(s, bytes) else s.encode("utf-8", "surrogateescape"))


def echo(s):
    sys.stdout.buffer.write((s + "\n").encode("utf-8"))
    sys.stdout.flush()


def pwd_args():                   # pwd > …pwd; printf '%s\n' "$@" > …args
    put("pwd", os.getcwd() + "\n")
    put("args", "".join(x + "\n" for x in ARGS) or "\n")


def files():                      # find . -type f > …files
    out = []
    for d, ds, fs in os.walk("."):
        out += [os.path.join(d, x) for x in fs if os.path.isfile(os.path.join(d, x)) and not os.path.islink(os.path.join(d, x))]
    put("files", "".join(x + "\n" for x in out))


def fail():                       # [[ " ${FAKE_FAIL:-} " == *" @N@ "* ]] && exit 1
    if " @N@ " in " " + os.environ.get("FAKE_FAIL", "") + " ":
        sys.exit(1)


'''
FAKE_CLAUDE = r'''pwd_args()
files()
fail()
echo(r'{"type":"result","is_error":false,"result":"### 지적 1 [중요] 문제\n지적 합계: 1","usage":{"input_tokens":10,"output_tokens":20,"cache_creation_input_tokens":30,"cache_read_input_tokens":999}}')
'''
FAKE_AGY = r'''if ARGS[:1] == ["usage"]:
    echo("Gemini Models\tWeekly Limit Remaining\t90%\tx\nGemini Models\tFive Hour Limit Remaining\t" + (os.environ.get("AGY_LEFT") or "100") + "%\tx")
    sys.exit(0)
pwd_args()
files()
fail()
echo(r'{"status":"SUCCESS","response":"### 지적 1 [중요] 문제\n지적 합계: 1","num_turns":"3","usage":{"input_tokens":10,"output_tokens":20,"thinking_tokens":5,"cache_read_tokens":999,"total_tokens":30}}')
'''
FAKE_CODEX = r'''pwd_args()
put("prompt", sys.stdin.buffer.read())                    # cat > …prompt
time.sleep(float(os.environ.get("FAKE_SLOW") or 0))
fail()
o = ""
for i, a in enumerate(ARGS):                              # -o 다음의 인자가 결과 파일
    if a == "-o":
        o = ARGS[i + 1] if i + 1 < len(ARGS) else ""
try:
    with open(o, "wb") as f:
        f.write("### 지적 1 [중요] 문제\n지적 합계: 1\n".encode("utf-8"))
except OSError as e:
    sys.stderr.write("codex: %s: %s\n" % (o, e.strerror))
echo(r'{"type":"turn.completed","usage":{"input_tokens":1010,"cached_input_tokens":1000,"output_tokens":20,"reasoning_output_tokens":0}}')
'''


def fake(path, body):
    """실행할 수 있는(755) 가짜 명령 파일을 쓴다"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write(path, body)
    os.chmod(path, 0o755)


def fakes():
    """$T/bin에 가짜 claude·agy·codex를 둔다(검토 섹션이 만들고, 원문 대조 검토 섹션도 쓴다)"""
    for name, body in (("claude", FAKE_CLAUDE), ("agy", FAKE_AGY), ("codex", FAKE_CODEX)):
        fake(t("bin", name), FAKE_HEAD.replace("@N@", name) + body)


def rev(*args, **env):
    """(cd "$P" && REVIEW_SPY="$T/spy" PATH="$T/bin:$PATH" .claude/scripts/claude-review.py 인자… > "$T/o" 2> "$T/e"); echo $?
    env는 bash의 `REVIEW_MORE=… rev …`처럼 이번에만 더하는 환경변수다."""
    e = {"REVIEW_SPY": t("spy"), "PATH": t("bin") + os.pathsep + os.environ.get("PATH", "")}
    e.update(env)
    r = script("claude-review.py", *args, env=e, cwd=v.P, keep_err=True)
    write(t("o"), r.out)
    write(t("e"), r.err)
    return r.rc


def last(key):
    """ tail -1 review-usage.log | jq -r .key """
    x = tail_n(p(".claude/state/logs/review-usage.log"), 1)
    try:
        return jq_r(dig(json.loads(x), key)) if x else ""
    except ValueError:
        return ""


# ---- 인계 커밋 · 2절 파일 · 교대 표시 ----
def HC(*args):
    """프로젝트 폴더에서 handoff-commit.py를 돌린다. 출력은 $T/o에 남기고 끝 코드를 준다."""
    e = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return to_o(script("handoff-commit.py", *args, env=e, cwd=v.P, merge=True))


def gitrow():
    """인계의 Git 행"""
    return grep_(p(HANDOFF), r"^\| Git \|")


def swaprow():
    """인계의 교대 행"""
    return grep_(p(HANDOFF), r"^\| 교대 \|")


def status2(path):
    """ "$(git -C "$P" status --porcelain 경로 | cut -c1-2)" """
    return "\n".join(x[:2] for x in lines(git("status", "--porcelain", path).out))


def nf(s):
    """인계 2절의 글 s에 적힌 파일들의 판정(harness_lib.next_files)을 빈칸으로 이어 준다"""
    return lib('print(" ".join(k for _, k, _ in h.next_files(sys.argv[1], sys.argv[2])))', s)


def SN(*args):
    """프로젝트 폴더에서 swap-now.py를 돌린다. v.SNENV("HARNESS_CHAT=1")가 있으면 그 환경으로. 출력은 $T/o에 남기고 끝 코드를 준다."""
    env = dict(x.split("=", 1) for x in (v.SNENV or "X=1").split())
    return to_o(script("swap-now.py", *args, env=env, cwd=v.P, merge=True))


def setj(change):
    """새 프로젝트의 harness.json을 change로 고치고 setup.py --check를 돌린다. 출력은 $T/o에 남기고 끝 코드를 준다."""
    fresh(); json_edit(p(".claude/harness.json"), change)
    return to_o(script("setup.py", "--check", merge=True))


def kx(path):
    """KNOWN = r"(\\.(md|txt|…)|/)$" 줄에서 확장자 목록(md|txt|…)을 꺼낸다"""
    m = re.search(r"\\\.\(([^)]*)\)", (lines(grep_(path, "^KNOWN")) or [""])[0])
    return m.group(1) if m else ""


def sub_as(i, agent):
    """sub()와 같지만 에이전트 종류를 고른다"""
    out = run_cmd(jq_r(dig(settings(), "hooks", "SubagentStart", 0, "hooks", i - 1, "command")), '{"hook_event_name":"SubagentStart","agent_type":"%s","agent_id":"a1"}\n' % agent).out
    got = []
    for d in json_stream(out):
        if not isinstance(d, dict):
            break
        if dig(d, "hookSpecificOutput", "hookEventName") == "SubagentStart":
            got.append(jq_r(dig(d, "hookSpecificOutput", "additionalContext")))
    return "\n".join(got)


# ---- 둘째 창 · 확인 창 · 실행기 ----
def start2(source, sid, env=None):
    """세션 번호를 골라 session-start.py를 부른다"""
    return hook("session-start.py", {"source": source, "session_id": sid}, env=env)


def cx(name):
    """ "$(cat "$P/.claude/state/ctx/<name>" 2>/dev/null)" """
    return cat(p(CTX, name))


def pn(pid):
    """프로세스 이름(경로와 맨 앞 - 는 뗀다). 하네스가 주인을 견줄 때 쓰는 harness_lib.pname으로 본다(bash 시험은 ps를 바로 불렀다)."""
    return lib("print(h.pname(sys.argv[2]))", str(pid))


def dec():
    """마지막 보호 훅이 낸 확인 창 판정: "$(jq -r '.hookSpecificOutput.permissionDecision // empty' "$T/o" 2>/dev/null)" """
    got = []
    for d in json_stream(read(t("o"))):
        x = dig(d, "hookSpecificOutput", "permissionDecision")
        if x is not None and x is not False:
            got.append(jq_r(x))
    return "\n".join(got)


def in_proj(name, *args, **env):
    """(cd "$P" && X=… .claude/scripts/<name> 인자… > "$T/o" 2>&1); echo $?"""
    return to_o(script(name, *args, env=env, cwd=v.P, merge=True))


# ---------- 범위 비교 ----------
def sec_범위_비교():
    fresh(); script("scope-check.py", "before"); os.makedirs(p("backend"), exist_ok=True); write(p("backend/a"), "1\n")
    want(script_rc("scope-check.py", "after", "backend-dev"), 0, "범위 안 변경은 지나감")
    script("scope-check.py", "before"); write(p("docs/c.md"), "1\n")
    want(script_rc("scope-check.py", "after", "backend-dev"), 1, "범위 밖 변경을 찾음")


# ---------- 검토 ----------
def sec_검토():
    fresh(); fakes(); write(p(".env"), "비밀\n"); write(p("요구사항.md"), "내용\n"); write(p(HANDOFF), "인계\n"); commit()
    want(rev("요구사항.md", "문서"), 0, f"문서 검토가 돌아야 함: {cat(t('e'))}")
    R = o()
    has(R, "_문서_gemini-4-neon-high_", f"문서 검토는 Neon이 함: {R}")
    want(f"{last('engine')}/{last('status')}/{last('input')}", "agy/ok/10", "Neon 사용량을 남김")
    hasnt(cat(t("spy.agy.files")), ".claude/handoff", "복사본에 인계가 없어야 함")
    hasnt(cat(t("spy.agy.files")), "/.env", "복사본에 .env가 없어야 함")
    hasnt(cat(t("spy.agy.files")), ".git/", "복사본에 Git 이력이 없어야 함")
    has(cat(t("spy.agy.args")), "--sandbox", "Neon은 샌드박스에서 돌아야 함")
    hasnt(cat(t("spy.agy.pwd")), v.P, "저장소 밖에서 돌아야 함")
    has(cat(t("spy.agy.args")), "검수 시나리오", "문서 검토는 검수 시나리오도 봐야 함")
    want(rev("요구사항.md", "문서"), 2, "같은 검토를 허락 없이 또 하면 거절")
    user("문서 검토 한 번 더 해"); v.U = grep_n(p(USERLOG), "^> 문서 검토")
    want(rev("요구사항.md", "문서", REVIEW_MORE="사용자지시 999줄"), 2, "없는 줄로는 허락되지 않음")
    want(rev("요구사항.md", "문서", FAKE_FAIL="agy", REVIEW_MORE=f"사용자지시 {v.U}줄"), 0, f"허락한 줄이 있으면 돌아감: {cat(t('e'))}")
    has(o(), "_gpt-6.1-sol_", f"Neon이 실패하면 Codex로 넘김: {o()}")
    has(cat(t("e")), "다른 모델로 넘겼습니다", "넘긴 것을 알림")
    has(cat(t("spy.codex.args")), "read-only", "Codex는 읽기 전용")
    hasnt(cat(t("spy.codex.args")), v.P, "Codex에 원본 경로를 주지 않음")
    want(f"{last('engine')}/{last('input')}/{last('cache_read')}", "codex/10/1000", "Codex 사용량은 캐시를 빼고 남김")
    want(rev("요구사항.md", "문서", AGY_LEFT="3", REVIEW_MORE=f"사용자지시 {v.U}줄"), 0, "Gemini 한도가 모자라도 돌아감")
    has(grep_(p(".claude/state/logs/review-usage.log"), '"skipped"'), "3% 남음", "한도가 모자라면 건너뛰고 기록함")
    want(rev("요구사항.md", "문서", FAKE_FAIL="agy codex claude", REVIEW_MORE=f"사용자지시 {v.U}줄"), 1, "모두 실패하면 실패")
    has(cat(t("e")), "_FAILED.md", "실패 기록 경로를 알림")
    want(rev("요구사항.md", "일반"), 2, "일반 검토는 첫 번부터 허락이 필요함")
    has(cat(t("e")), "첫 번부터", "허락이 필요한 이유를 알림")
    want(rev(".claude/handoff/인계.md", "인계"), 2, "인계 검토도 첫 번부터 허락이 필요함")
    want(rev("요구사항.md", "일반", REVIEW_MORE=f"사용자지시 {v.U}줄"), 0, f"허락받은 일반 검토는 Opus: {cat(t('e'))}")
    has(cat(t("spy.claude.args")), "--safe-mode", "메모리와 플러그인을 꺼야 함")
    hasnt(cat(t("spy.claude.pwd")), v.P, "저장소 밖에서 돌아야 함")
    want(rev(".claude/handoff/인계.md", "인계", REVIEW_MORE=f"사용자지시 {v.U}줄"), 0, f"허락받은 인계 검토는 Opus: {cat(t('e'))}")
    append(p("요구사항.md"), "바뀜\n")
    want(rev("요구사항.md", "구현"), 2, "커밋 안 한 대상은 검토하지 않음")
    want(rev("없는파일", "구현"), 2, "없는 대상")
    commit()
    want(rev("요구사항.md", "구현", FAKE_SLOW="4", REVIEW_WAIT="0"), 3, f"오래 걸리면 기다리라고 알림: {cat(t('e'))}")
    JOB = "\n".join(m.group(1) for m in (re.match(r".*--wait ([^ ]*)$", x) for x in lines(read(t("o")))) if m)
    want(rev("요구사항.md", "구현"), 2, "같은 검토가 도는 중이면 새로 시작하지 않음")
    has(cat(t("e")), "이미 돌고", "도는 검토를 기다리라고 알림")
    want(rev("--wait", JOB), 0, f"이어서 기다리면 결과가 나옴: {cat(t('e'))}")
    has(o(), "_구현_gpt-6.1-sol_", "구현 검토는 Codex가 함")
    W = '{"type":"assistant","message":{"id":"m1","usage":{"input_tokens":100,"output_tokens":100,"cache_creation_input_tokens":100,"cache_read_input_tokens":9999}}}'
    write(t("main.jsonl"), f"{W}\n{W}\n"); os.makedirs(p(CTX), exist_ok=True); write(p(CTX, "transcripts"), t("main.jsonl") + "\n")
    O = script_out("token-report.py", "30")
    has(O, "구현 합** | **300**", "구현 토큰: 같은 응답은 한 번만 세고 캐시 읽기는 뺌")
    has(O, "검토 2번** | **120**", f"Claude 검토 토큰을 같은 방법으로 셈: {O}")
    has(O, "기준을 넘음", "비율을 넘으면 알림")
    has(O, "Codex 검토 3번 (그 계정 한도, 비율에 넣지 않음) | 90", f"Codex 토큰은 따로 셈: {O}")
    has(O, "Neon 검토 1번 (그 계정 한도, 비율에 넣지 않음) | 30", "Neon 토큰은 따로 셈")
    write(t("ft.md"), "| 번호 | 문제 | 심각도 | 처리 | 이유 | 원문 위치 |\n|---|---|---|---|---|---|\n| 1 | 문제 | 중요 | 버림 | 다시 해 봐도 안 됨 | x.md |\n")
    want(script_rc("findings-check.py", R, t("ft.md")), 0, "지적 표가 다 있으면 지나감")
    write(t("ft.md"), "".join(x + "\n" for x in lines(read(t("ft.md")))[:-1]))        # 마지막 줄을 지운다
    want(script_rc("findings-check.py", R, t("ft.md")), 1, "지적이 표에서 빠지면 걸림")
    hasnt(cat(p(".claude/agents/qa.md")), "model:", "에이전트 모델은 고정하지 않음")
    has(cat(p(".claude/agents/qa.md")), "## 미실행", "qa 보고서에 미실행 절")


# ---------- 설정 ----------
def sec_설정():
    fresh()
    want(to_o(script("setup.py", merge=True)), 0, f"채운 설정은 지나감: {o()}")
    has(cat(p(".claude/settings.json")), "Bash(pytest:*)", "허용 명령이 들어가야 함")
    shutil.copy(os.path.join(SRC, ".claude/harness.json"), p(".claude/harness.json"))
    if "[채움]" in read(p(".claude/harness.json")):
        want(script("setup.py", "--check", merge=True).rc, 1, "덜 채운 설정은 걸림")
    fresh(); json_edit(p(".claude/harness.json"), lambda d: d.update(app=["data/x/"]))
    want(script("setup.py", "--check", merge=True).rc, 1, "보호 폴더와 앱 폴더가 겹치면 걸림")


# ---------- v6.7: 명령 해석(주석·heredoc)과 볼륨 ----------
def sec_v6_7_명령_해석과_볼륨():
    fresh()
    for c in ["# don't\nrm -rf data/\n# it's", "# it's\nrm -rf data/", "# see <<EOF\nrm -rf data/", "cat > /tmp/x <<'E'\nE\nrm -rf data/", "echo 'abc",
              "docker volume rm x", "docker volume remove x", "docker volume prune -f", "docker compose rm -fsv", "docker-compose rm -v db", "docker system prune -a --volumes",
              "podman volume rm x", "podman-compose down -v", "docker compose -f a.yml down --volumes", "docker compose -p x down -v", "sudo docker volume rm x",
              "cat <<<EOF\nrm -rf data/\nEOF", "docker \\\nvolume rm x", 'echo "$(docker volume rm x)"', "cat <<EOF\n$(docker volume rm x)\nEOF", 'cat <<EOF\nsaid "hi\nit\'s $(docker volume rm x)\nEOF',
              "echo `docker volume rm x`", "docker rm -v db", "podman container rm -fv db", "podman --url unix:///x volume rm x", "podman system reset -f",
              "docker --context run volume rm x", "docker compose -p run down -v", 'cd docs; echo "$(rm -rf ../data/)"']:
        want(sh_(c), 2, f"막혀야 하는 명령: {c}")
    has(str(sh_("docker volume rm x")) + "\n" + cat(t("e")), "사용자에게", "볼륨 삭제는 사용자에게 맡기라고 알림")
    has(str(sh_("echo 'abc")) + "\n" + cat(t("e")), "해석하지 못했습니다", "해석 못 한 명령은 이유를 알림")
    for c in ["# it's\nls", "cat > /tmp/x <<'E'\nit's fine\nE\nls", 'echo "a #b" && ls', "echo ${#x}", "docker volume ls", "docker compose rm -f", "docker compose exec db psql -c 'down -v'",
              "docker compose run app rm -v x", "docker system prune -f", "git log --format=%h -n 1 # 마지막",
              "cat <<EOF\nEOF \nrm -rf data/\nEOF", "cat <<'EOF'\n$(docker volume rm x)\nEOF", "echo '$(docker volume rm x)'", 'git commit -m "$(cat <<\'EOF\'\nfix (a) rm -rf data/\nEOF\n)"',
              "docker rm -f db", "echo $((1+2))", "ls \\\n  docs"]:
        want(sh_(c), 0, f"지나가야 하는 명령: {c}")


# ---------- v6.7: 그 밖의 에이전트 쓰기 범위 ----------
def sec_v6_7_그_밖의_에이전트_쓰기_범위():
    fresh(); write(p("설계_요약.md"), "요약\n"); user("설계 확인 승인")
    for f in ["backend/a.py", "CLAUDE.md", ".claude/handoff/인계.md", ".claude/state/decisions.md"]:
        want(wr(f, "general-purpose"), 2, f"그 밖의 에이전트가 쓰면 안 되는 곳: {f}")
    for f in ["docs/a.md", "tools/b.sh", ".claude/state/reports/r.md", "README.md"]:
        want(wr(f, "general-purpose"), 0, f"그 밖의 에이전트가 써도 되는 곳: {f}")
    has(str(wr("CLAUDE.md", "general-purpose")) + "\n" + cat(t("e")), "기타", "넓히는 방법을 알림")
    want(sh_("echo x > CLAUDE.md", "general-purpose"), 2, "그 밖의 에이전트의 리다이렉트도 막음")
    os.makedirs(p("docs/payload"), exist_ok=True); write(p("docs/payload/CLAUDE.md"), "x\n")
    want(sh_("cp -R docs/payload/. .", "general-purpose"), 2, "폴더째 복사로 CLAUDE.md를 덮는 것도 막음")
    want(sh_("cp docs/payload/CLAUDE.md .", "general-purpose"), 2, "폴더로 복사해 생길 파일도 봄")
    want(sh_("mv docs/payload/CLAUDE.md CLAUDE.md", "general-purpose"), 2, "옮겨서 덮는 것도 막음")
    os.symlink("payload", p("docs/link"))
    want(sh_("cp -RL docs/link/. .", "general-purpose"), 2, "링크한 폴더를 따라 복사해도 막음")
    os.remove(p("docs/link"))
    os.makedirs(p("docs/big"), exist_ok=True)
    for i in range(1, 20002):
        write(p("docs/big", f"f{i}"), "")
    want(sh_("cp -R docs/big/. .", "general-purpose"), 2, "다 보지 못할 만큼 많으면 막음")
    shutil.rmtree(p("docs/big"))
    want(sh_("cp -R docs/payload docs/copy", "general-purpose"), 0, "범위 안 복사는 지나감")
    json_edit(p(".claude/harness.json"), lambda d: d["scope"].update({"기타": ["docs/"]}))
    want(wr("docs/a.md", "general-purpose"), 0, "기타 범위 안")
    want(wr("tools/b.sh", "general-purpose"), 2, "기타 범위 밖")
    want(wr(".claude/state/reports/r.md", "general-purpose"), 0, "기타여도 보고서는 됨")
    json_edit(p(".claude/harness.json"), lambda d: (d["scope"].pop("기타", None), d["scope"].pop("frontend-dev", None)))
    want(wr(".claude/state/reports/r.md", "frontend-dev"), 2, "안 쓰는 고정 담당은 보고서도 막음")
    commit(); script("scope-check.py", "before"); append(p("docs/a.md"), "1\n")
    want(script_rc("scope-check.py", "after", "general-purpose"), 0, "scope-check: 그 밖의 에이전트가 docs를 고침")
    script("scope-check.py", "before"); append(p("CLAUDE.md"), "1\n")
    want(to_o(script("scope-check.py", "after", "general-purpose")), 1, "scope-check: 그 밖의 에이전트가 CLAUDE.md를 고침")
    has(o(), "CLAUDE.md", "범위 밖 파일을 보여 줌")
    script("scope-check.py", "before"); os.makedirs(p("backend"), exist_ok=True); write(p("backend/x.py"), "1\n")
    want(script_rc("scope-check.py", "after", "general-purpose"), 1, "scope-check: 그 밖의 에이전트가 앱 코드를 고침")
    fresh(); os.rename(p(".claude/scripts/harness_lib.py"), p("x")); broken("harness_lib.py 없음")


# ---------- v6.7: 인계 커밋(handoff-commit.py) ----------
def sec_v6_7_인계_커밋():
    ready()
    want(HC(), 2, "메시지 없이는 거절")
    ready(); append(p("docs/a.md"), "w\n"); v.HASH = "abc1234"; v.DIRTY = "있음"; good(); B = cap(git("rev-parse", "--short=7", "HEAD").out)
    want(HC("작업과 인계"), 0, f"작업과 인계를 한 커밋으로: {o()}")
    has(gitrow(), f"`{B}` · 커밋 안 한 파일: 없음", "Git 행을 커밋 전 HEAD로 채움")
    has(cap(git("-c", "core.quotepath=false", "show", "--name-only", "--format=", "HEAD").out), "docs/a.md", "작업이 같은 커밋에 들어감")
    has(cap(git("-c", "core.quotepath=false", "show", "--name-only", "--format=", "HEAD").out), "인계.md", "인계가 같은 커밋에 들어감")
    want(chk(), 0, f"커밋 뒤 검사 통과: {o()}")
    want(cmp_(), 0, f"비교표도 같다고 봄: {o()}")
    has(swaprow(), "진행 중", "--swap이 없으면 진행 중")
    want(cap(git("rev-parse", "HEAD").out), cat(p(CTX, "handoff-ok")), "통과하면 handoff-ok에 HEAD를 적음")
    sed_s(p(HANDOFF), "^시험 프로젝트$", "시험 프로젝트 고침"); commit("인계만")
    want(chk(), 0, f"그 뒤 인계만 고친 커밋은 지나감: {o()}")
    append(p("docs/a.md"), "y\n"); commit("작업")
    want(chk(), 1, "그 뒤 작업만 커밋하면 옛 커밋")
    want(cmp_(), 1, "비교표도 다르다고 봄")
    ready(); good()
    want(HC("--swap", "교대"), 0, f"--swap: {o()}")
    has(swaprow(), "준비됨", "--swap이면 준비됨")
    has(cat(p(HANDOFF)), "- docs/a.md", "9절을 채움")
    ready(); v.FOUR = "사용자가 90만으로 정했다"; good(); B = cap(git("rev-parse", "HEAD").out)
    want(HC("걸리는 인계"), 1, "검사에 걸리면 실패")
    has(o(), "커밋하지 않았습니다", "커밋하지 않았다고 알림")
    want(cap(git("rev-parse", "HEAD").out), B, "검사에 걸리면 커밋하지 않음")
    ready(); append(p("docs/a.md"), "w\n"); write(p("docs/b.md"), "n\n"); good()
    want(HC("일부만", "docs/a.md"), 0, f"경로를 주면 그것만: {o()}")
    has(gitrow(), "커밋 안 한 파일: 있음", "남은 파일이 있으면 있음")
    want(status2("docs/b.md"), "??", "주지 않은 파일은 남음")
    want(chk(), 0, f"일부만 커밋해도 검사 통과: {o()}")
    ready(); append(p("docs/a.md"), "w\n"); os.makedirs(p("backend"), exist_ok=True); write(p("backend/out.py"), "x\n"); git("add", "backend/out.py"); good()
    want(HC("멈춤", "docs/a.md"), 0, f"먼저 올려 둔 파일이 있어도 경로 커밋: {o()}")
    hasnt(cap(git("show", "--name-only", "--format=", "HEAD").out), "backend/out.py", "먼저 올려 둔 파일은 커밋하지 않음")
    want(status2("backend/out.py"), "A ", "올려 둔 채로 남음")
    ready(); append(p("docs/a.md"), "w\n"); good()
    want(HC("점 경로", "./docs/a.md"), 0, f"./경로: {o()}")
    has(gitrow(), "커밋 안 한 파일: 없음", "./경로를 저장소 기준으로 맞춤")
    ready(); append(p("docs/a.md"), "w\n"); good()
    want(HC("전부", "."), 0, f"점 하나: {o()}")
    has(gitrow(), "커밋 안 한 파일: 없음", "점 하나는 전부")
    ready(); shutil.rmtree(p(".git")); git("init", "-q"); start("startup"); good(); git("add", "-A")
    want(HC("첫 커밋"), 0, f"커밋이 없는 저장소에서 올려 둔 파일: {o()}")
    ready(); good(); HC("--swap", "교대"); HC("--swap", "없는 경로", "없는경로")
    say(not os.path.isfile(p(CTX, "handoff-ok")), "인자가 틀려 끝나도 지난 성공 표시를 지움")
    ready(); good(); HC("--swap", "교대"); v.FOUR = "사용자가 90만으로 정했다"; good()
    want(HC("--swap", "걸림"), 1, "두 번째 실행은 걸림")
    say(not os.path.isfile(p(CTX, "handoff-ok")), "걸린 실행은 지난 성공 표시를 지움")
    v.CHATENV = "HARNESS_CHAT=1"
    hasnt(guard(410000, "Bash", '.claude/scripts/handoff-commit.py --swap "걸림"'), "검사를 통과했습니다", "걸린 뒤에는 통과 알림을 내지 않음")
    v.CHATENV = ""
    ready(); good(); HC("--swap", "교대"); v.CHATENV = "HARNESS_CHAT=1"; rm_f(p(CTX, "swap-requested"))
    O = guard(410000, "Bash", '.claude/scripts/handoff-commit.py --swap "교대"')
    has(O, "검사를 통과했습니다", "handoff-commit 뒤에는 짧은 알림")
    hasnt(O, "양식", "긴 절차를 다시 내지 않음")
    want(jq_file(p(CTX, "swap-requested"), "kind"), "edge", "짧은 알림에도 교대 표시를 남김")
    v.CHATENV = ""
    fresh(); start("startup"); append(p("docs/a.md"), "x\n"); commit()
    has(guard(410000, "Bash", "git commit -m x"), "handoff-commit.py --swap", "그냥 커밋이면 교대 절차에 handoff-commit을 알림")


# ---------- v6.7: 인계의 L번호와 2절 파일 ----------
def sec_v6_7_인계의_L번호와_2절_파일():
    ready(); v.FOUR = "L999 없는 기록"; good()
    want(chk(), 1, "decisions.md에 없는 L번호")
    has(o(), "L999", "없는 줄 번호를 알림")
    ready(); v.FOUR = "L5~L3 거꾸로"; good()
    want(chk(), 1, "거꾸로 된 범위")
    ready()
    for i in range(1, 251):
        dec_(f"[정함][진행] 기록 {i}")
    commit(); v.FOUR = "L5~L999 긴 범위"; good()
    want(chk(), 1, "긴 기록에서 범위 끝이 없는 줄")
    ready()
    for i in range(1, 251):
        dec_(f"[정함][진행] 기록 {i}")
    commit(); v.FOUR = "L5~L240 긴 범위"; good()
    want(chk(), 0, f"긴 기록의 맞는 범위: {o()}")
    ready(); v.FOUR = "L1~L999 긴 범위"; good()
    want(chk(), 1, "범위 끝이 없는 줄")
    ready(); v.FOUR = "L0 기록"; good()
    want(chk(), 1, "L0")
    ready(); v.TWO = "`https://example.com/guide.md` 참고"; good()
    want(chk(), 0, f"주소는 파일이 아님: {o()}")
    ready()
    want(nf(f"`{v.P}/docs/없는*.md` 보기"), "맞는 파일 없는 글롭", "저장소 안 절대 경로 글롭도 판정")
    want(nf(f"`{v.P}/docs/*.md` 보기"), "있음", "저장소 안 절대 경로 글롭이 맞으면 있음")
    want(nf("`/api/bins/*.json` 호출"), "", "저장소 밖의 맞는 것 없는 절대 경로는 주소로 봄")
    for x in ["파일 `docs/a.md:L999` 참고", "URL999 기준", "L9 표 머리"]:
        ready(); v.FOUR = x; good()
        want(chk(), 0, f"L번호가 아닌 것: {x} {o()}")
    ready(); v.TWO = "`a.md` 읽기"; good()
    want(chk(), 1, "2절에 이름만")
    has(o(), "docs/a.md", "찾은 경로를 알려 줌")
    commit("인계")
    want(cmp_(), 0, f"비교표는 이름만 적은 것을 찾으면 같음: {o()}")
    has(o(), "이름만", "비교표에 이름만 적었다고 알림")
    ready(); v.TWO = "`없는것.md` 읽기"; good()
    want(chk(), 1, "2절의 없는 파일")
    commit("인계")
    want(cmp_(), 1, "비교표도 없는 파일은 다름")
    ready(); v.TWO = "`~/없는폴더_하네스시험/a.md` 읽기"; good()
    want(chk(), 1, "2절의 없는 홈 경로")
    ready(); v.TWO = "`/api/bins/` 호출 확인"; good()
    want(chk(), 0, f"API 주소는 파일이 아님: {o()}")
    ready(); v.TWO = "`docs/*_qa_*.md` 보기"; good()
    want(chk(), 1, "맞는 파일 없는 글롭")
    commit("인계")
    want(cmp_(), 0, f"비교표는 맞는 파일 없는 글롭을 만들 파일로 봄: {o()}")
    ready(); v.TWO = "`docs/*_qa_*.md` (새 파일) 쓰기"; good()
    want(chk(), 0, f"새 파일 글롭: {o()}")
    ready(); v.TWO = "`docs/*.md` 보기"; good()
    want(chk(), 0, f"맞는 파일이 있는 글롭: {o()}")
    ready(); os.makedirs(p("docs/b"), exist_ok=True); write(p("docs/b/a.md"), "a\n"); commit(); v.TWO = "`a.md` 읽기"; good()
    want(chk(), 1, "같은 이름이 여러 곳")
    ready(); append(p(".gitignore"), "node_modules/\n"); commit(); os.makedirs(p("node_modules/x"), exist_ok=True); write(p("node_modules/x/c.md"), "a\n"); v.TWO = "`c.md` 읽기"; good()
    want(chk(), 1, "제외 폴더에서는 찾지 않음")
    hasnt(o(), "node_modules", "제외 폴더의 경로를 알려 주지 않음")


# ---------- v6.7: 교대 표시(swap-now.py)와 Stop 훅 ----------
def sec_v6_7_교대_표시와_Stop_훅():
    fresh(); start("startup"); MARK = p(CTX, "swap-requested")
    want(cat(p(CTX, "current-session")), "s1", "시작 훅이 지금 세션을 적음")
    write(p(CTX, "s1.json"), '{"session_id":"s1","tokens":350000}\n')
    want(SN("--if-over"), 0, "chat.py 밖")
    has(o(), "/clear", "chat.py 밖이면 /clear를 알림")
    say(not os.path.isfile(MARK), "chat.py 밖이면 표시를 남기지 않음")
    v.SNENV = "HARNESS_UNATTENDED=1"; SN()
    has(o(), "실행기", "무인 실행 문구")
    v.SNENV = "HARNESS_CHAT=1"
    write(p(CTX, "s1.json"), '{"session_id":"s1","tokens":250000}\n')
    want(SN("--if-over"), 0, "기준 아래")
    has(o(), "교대하지 않고", "기준 아래면 교대하지 않음")
    say(not os.path.isfile(MARK), "기준 아래면 표시를 남기지 않음")
    write(p(CTX, "s1.json"), '{"session_id":"s1","tokens":350000}\n'); SN("--if-over")
    want(jq_file(MARK, "kind") + "/" + jq_file(MARK, "session_id"), "manual/s1", "기준 위면 교대 표시")
    has(o(), "handoff-commit.py --swap", "교대 절차를 알림")
    rm_f(MARK); SN()
    say(os.path.isfile(MARK), "--if-over가 없으면 바로 표시")
    v.SNENV = ""
    write(MARK, '{"session_id":"s1","epoch":1,"kind":"edge"}\n'); v.SNENV = "HARNESS_CHAT=1"; SN(); v.SNENV = ""
    want(jq_file(MARK, "kind"), "manual", "같은 세션의 자동 표시가 있어도 manual로 새로 씀")
    want(jq_file(MARK, "head"), cap(git("rev-parse", "HEAD").out), "표시에 그때의 HEAD를 적음")
    rm_f(p(CTX, "current-session")); v.SNENV = "HARNESS_CHAT=1"; rc = SN(); v.SNENV = ""        # bash의 `SNENV=… SN`: 이번에만 준다
    want(rc, 1, "지금 세션을 모르면 실패")
    ready(); os.makedirs(p(".claude/state/logs"), exist_ok=True); good(); commit("인계"); v.SWAPKIND = "manual"; v.SWAPOFF = "-100"
    want(swap(), "닫음", f"manual: 표시 뒤에 인계를 커밋했으면 교대: {cat(t('so'))}")
    ready(); os.makedirs(p(".claude/state/logs"), exist_ok=True); good(); commit("인계"); v.SWAPOFF = "100"
    want(swap(), "안닫음", "manual: 표시 전에 커밋한 인계로는 교대하지 않음")
    ready(); os.makedirs(p(".claude/state/logs"), exist_ok=True); good(); commit("인계"); v.SWAPOFF = "-100"; v.SWAPHEAD = cap(git("rev-parse", "HEAD").out)
    want(swap(), "안닫음", "manual: 표시할 때 이미 있던 인계 커밋으로는 교대하지 않음(시각이 같아도)")
    ready(); os.makedirs(p(".claude/state/logs"), exist_ok=True); v.SWAPHEAD = cap(git("rev-parse", "HEAD").out); good(); commit("인계")
    want(swap(), "닫음", f"manual: 표시 뒤의 인계 커밋이면 교대: {cat(t('so'))}")
    unset("SWAPKIND", "SWAPOFF", "SWAPHEAD")


# ---------- v6.7: 승인 말 ----------
def sec_v6_7_승인_말():
    fresh(); write(p("설계_요약.md"), "요약\n"); A = p(APPROVALS)
    user("관문 ③ 승인, 로고 그대로")
    has(cat(A), "| 관문 ③ | 승인", "쉼표 뒤에 말이 있어도 승인")
    user("관문 2 승인할게.")
    has(cat(A), "| 관문 ② | 승인", "승인할게도 승인")
    user("설계 확인 승인합니다")
    want(wr("backend/a.py"), 0, "승인합니다도 설계 확인 승인")
    N0 = read(A).count("\n")
    for x in ["승인할게.", "SYNCBOX 승인", "나중에 설계 확인 승인할게"]:
        has(user(x), "기록하지 않았습니다", f"적지 못한 승인은 알림: {x}")
    for x in ["관문 ③ 승인 안 할래", "승인 기록 보여줘", "미승인.", "비승인, 다시 해", "설계 확인은 승인하지 않아"]:
        want(user(x), "", f"승인이 아닌 말은 알리지 않음: {x}")
    for x in ["설계 확인 승인, 이라고 적으면 되니?", "관문 ③ 승인...은 아직 아냐", "관문 ③ 승인, 하지 마. 예시일 뿐이야", "관문 ① 승인. 아니 잠깐", "설계 확인 승인, 철회할게"]:
        has(user(x), "질문이나 부정", f"질문·부정이 붙은 승인은 적지 않고 알림: {x}")
    want(read(A).count("\n"), N0, "모르는 이름, 승인이 아닌 말, 질문·부정이 붙은 승인은 적지 않음")


# ---------- v6.7: 8절 통과 줄 ----------
def sec_v6_7_8절_통과_줄():
    work("", "화면 시험 | 통과 | 글자 겹침 조금"); good()
    want(chk(), 0, f"통과 줄은 남은 문제가 있어도 빼면 지나감: {o()}")
    work("", "화면 시험 | 미검증 | 글자 겹침 조금"); good()
    want(chk(), 1, "미검증 줄은 빼면 막음")
    work("", "화면 시험 | 미검증 | qa에서 다시"); v.EIGHT = "화면 시험 | 실패 | 두 건"; good()
    want(chk(), 0, f"그 자리에서 실패로 바꾸면 열린 채로 남음: {o()}")
    unset("EIGHT")


# ---------- v6.7: 설정(source_files·test_by)과 원문 대조 검토 ----------
def 원문_프로젝트(source_files, 요구사항=False):
    """원문(기획/원문.md)과 앱 코드(backend/a.py)가 있고 harness.json의 source_files를 적어 커밋한 새 프로젝트"""
    fresh(); os.makedirs(p("기획"), exist_ok=True); os.makedirs(p("backend"), exist_ok=True); write(p("기획/원문.md"), "요구 1\n"); write(p("backend/a.py"), "x=1\n")
    if 요구사항:
        write(p("요구사항.md"), "내용\n")
    json_edit(p(".claude/harness.json"), lambda d: d.update(source_files=source_files)); commit()


def sec_v6_7_설정과_원문_대조_검토():
    fakes()                                                    # bash에서는 "검토"가 만든 $T/bin을 그대로 썼다
    want(subsh(setj, lambda d: d.update(test_by={"backend-dev": ["pytest -k api"], "frontend-dev": []})), 0, f"담당별 시험: {o()}")
    want(subsh(setj, lambda d: d.update(test_by={"없는담당": ["true"]})), 1, "test_by에 scope에 없는 담당")
    want(subsh(setj, lambda d: d.update(test_by={"backend-dev": "pytest"})), 1, "test_by가 목록이 아님")
    want(subsh(setj, lambda d: d.update(source_files=["기획/원문.md", "기획/답/"])), 0, f"원문 글 사본: {o()}")
    want(subsh(setj, lambda d: d.update(source_files=["기획/원문.pptx"])), 1, "원문은 글 사본만")
    want(subsh(setj, lambda d: d.update(source_files=["/abs/x.md"])), 1, "원문은 저장소 안 상대 경로")
    want(subsh(setj, lambda d: d.update(source_files=["./기획/원문.md"])), 1, "원문 경로는 ./ 없이")
    for f in ("backend-dev", "frontend-dev"):
        has(cat(os.path.join(SRC, ".claude/agents", f + ".md")), "test_by", f"{f}는 자기 test_by를 돌림")
    원문_프로젝트(["기획/원문.md"], 요구사항=True)
    want(rev("backend,요구사항.md,기획/원문.md", "구현"), 0, f"원문을 넣은 구현 검토: {cat(t('e'))}")
    has(cat(t("spy.codex.prompt")), "[원문 대조]", "대상에 원문이 있으면 원문 대조 항목")
    has(cat(t("spy.codex.prompt")), "지적은 검토 대상 안의 것만", "대상 밖 파일은 지적하지 말라고 함")
    user("구현 검토 한 번 더"); U2 = grep_n(p(USERLOG), "^> 구현 검토 한 번 더")
    want(rev("backend", "구현", REVIEW_MORE=f"사용자지시 {U2}줄"), 0, f"원문 없는 구현 검토: {cat(t('e'))}")
    hasnt(cat(t("spy.codex.prompt")), "[원문 대조]", "대상에 원문이 없으면 원문 대조 항목을 넣지 않음")
    원문_프로젝트(["기획/없는원문.md"])
    want(rev("backend,기획", "구현"), 2, "커밋되지 않은 원문으로는 대조 검토를 하지 않음")
    has(cat(t("e")), "커밋돼 있지 않습니다", "없는 원문을 알림")
    원문_프로젝트(["./기획/원문.md"])
    want(rev("backend,기획/원문.md", "구현"), 0, f"./가 붙은 원문 경로: {cat(t('e'))}")
    has(cat(t("spy.codex.prompt")), "[원문 대조]", "./가 붙어도 같은 원문으로 봄")
    원문_프로젝트(["기획/원문.md"])
    want(rev("backend,./기획/원문.md", "구현"), 0, f"대상에 ./: {cat(t('e'))}")
    has(cat(t("spy.codex.prompt")), "[원문 대조]", "대상에 ./가 붙어도 원문으로 봄")


# ---------- v6.7: 버전 ----------
def sec_v6_7_버전():
    m = re.match(r".*하네스 (v[0-9.]*).*", (lines(read(os.path.join(SRC, "CLAUDE.md"))) or [""])[0]); V1 = m.group(1) if m else ""
    row = (lines(grep_(os.path.join(SRC, "CHANGELOG.md"), r"^\| v[0-9]")) or [""])[0]; V2 = (row.split("|") + [""])[1].replace(" ", "") if row else ""
    want(V1, V2, "CLAUDE.md 제목의 버전과 CHANGELOG.md 첫 줄의 버전이 같아야 함")
    allow = "\n".join(jq_r(x) for x in dig(json.loads(read(os.path.join(SRC, ".claude/settings.json"))), "permissions", "allow") or [])
    for x in ("handoff-commit.py", "swap-now.py"):
        has(allow, f".claude/scripts/{x}", f"허용 목록에 {x}")


# ---------- v6.7.1: 따옴표 안 명령 치환, 승인 뒤 교대 알림, 파일 확장자 ----------
def sec_v6_7_1_따옴표_안_명령_치환_승인_뒤_교대_알림_파일_확장자():
    fresh()
    # 2차 실습에서 막혔던 명령(따옴표 안 $(...)의 안쪽 따옴표). 바깥 명령은 자리표로 보고, 안쪽 명령은 따로 검사한다
    for c in [r'''for d in a; do echo "$d thr=$(grep "\"$d\"" docs/a.md | awk -F'","' '{print $1}') : $(tr -d '"' < docs/a.md)"; done''',
              'echo "v=`grep "a" docs/a.md`"', 'echo "n=$(grep -c "$DB_PASSWORD" docs/a.md)"']:
        want(sh_(c), 0, f"지나가야 하는 명령: {c}")
        want(sh_(c, "frontend-dev"), 0, f"에이전트도 지나가야 하는 명령: {c}")
    want(sh_('git commit -m "$(cat <<\'EOF\'\nfix "a" rm -rf data/\nEOF\n)"'), 0, "커밋 메시지의 명령 치환 안 따옴표(에이전트는 커밋 자체를 못 함)")
    for c in ['echo "$(rm "data/a.csv")"', 'echo "v=`rm "data/a.csv"`"', 'echo "$(echo "$(rm "data/a.csv")")"', 'echo "x $(grep "a" .env)"', 'echo "x $(echo $DB_PASSWORD)"',
              'rm data/a.csv "$(echo "x")"', 'echo "a $(echo "b" ']:
        want(sh_(c), 2, f"막혀야 하는 명령: {c}")
    want(sh_('echo "$(touch "backend/x.py")"', "frontend-dev"), 2, "따옴표 안 명령 치환의 쓰기도 에이전트 범위를 봄")
    fresh(); write(p("설계_요약.md"), "요약\n")
    O = user("설계 확인 승인")
    has("\n".join(jq_r(dig(d, "hookSpecificOutput", "additionalContext")) for d in json_stream(O)), "swap-now.py --if-over", f"설계 확인 승인 뒤 교대 확인 알림(JSON): {O}")
    has(user("관문 1 승인, 다음으로"), "swap-now.py --if-over", "관문 ① 승인 뒤 교대 확인 알림")
    want(user("관문 ③ 승인"), "", "관문 ③ 승인 뒤에는 알리지 않음")
    want(user("성공 기준 승인"), "", "보류로 적은 승인(성공기준.md 없음)은 알리지 않음")
    want(user("지금 뭐 해?"), "", "승인이 아닌 말은 알리지 않음")
    ready()
    want(nf("`~/없는폴더_하네스시험/제출.zip` 올림"), "없음", "2절의 zip도 판정")
    ready(); v.TWO = "`~/없는폴더_하네스시험/제출.zip` 올림"; good()
    want(chk(), 1, "2절의 없는 zip")
    for x in ["제출.docx", "발표.pptx", "문서.hwp", "구조.drawio"]:
        ready(); good(); append(p(HANDOFF), f"- `없는_{x}` 참고\n")
        want(chk(), 1, f"10절의 없는 파일: {x}")
    want(kx(os.path.join(SRC, ".claude/scripts/records.py")), kx(os.path.join(SRC, ".claude/scripts/harness_lib.py")), "2절과 10절의 파일 확장자 목록이 같음")


# ---------- v6.8: 관문 ⓪, _성공기준 보호, setup 양방향/ignore, SubagentStart 필터링, 커밋 안전 점검, 긴 검토 파일명 ----------
def sec_v6_8():
    v68_설정과_역할별_조건()
    v68_agy_bridge()
    v70_문서와_요약팩()
    v70_profile_lite()


def v68_설정과_역할별_조건():
    fresh()
    want(env_({"HARNESS_UNATTENDED": "1"}, wr, ".claude/handoff/_성공기준.md"), 2, "무인 실행 중 _성공기준.md 보호")
    # setup.py 양방향 겹침, ignore 충돌, .gitignore 없는 프로젝트
    fresh(); os.makedirs(p("src/data"), exist_ok=True); json_edit(p(".claude/harness.json"), lambda d: d.update(app=["src/"], protected=["src/data/"]))
    want(script("setup.py", "--check", merge=True).rc, 1, "앱 폴더 아래에 보호 폴더가 겹쳐도 걸림")
    fresh(); json_edit(p(".claude/harness.json"), lambda d: d.update(ignore=["data"]))
    want(script("setup.py", "--check", merge=True).rc, 1, "ignore가 보호 폴더를 가리면 걸림")
    fresh(); rm_f(p(".gitignore"))
    want(to_o(script("setup.py", merge=True)), 0, f".gitignore가 없어도 setup.py가 만들어 통과: {o()}")
    # SubagentStart 역할별 주제 필터링
    ready(); row_("[조건][화면] 버튼은초록색"); row_("[조건][서버] 응답은UTC"); row_("[조건][권한] 관리자만삭제"); commit()
    OB = sub_as(1, "backend-dev")
    has(OB, "응답은UTC", "backend-dev는 서버 조건을 받음")
    has(OB, "관리자만삭제", "backend-dev는 공통(권한) 조건을 받음")
    hasnt(OB, "버튼은초록색", "backend-dev는 화면 조건 제외")
    OF = sub_as(1, "frontend-dev")
    has(OF, "버튼은초록색", "frontend-dev는 화면 조건을 받음")
    has(OF, "관리자만삭제", "frontend-dev는 공통(권한) 조건을 받음")
    hasnt(OF, "응답은UTC", "frontend-dev는 서버 조건 제외")
    OQ = sub_as(1, "qa")
    has(OQ, "버튼은초록색", "qa는 화면 조건을 받음")
    has(OQ, "응답은UTC", "qa는 서버 조건을 받음")
    # handoff-commit.py 비밀 파일 사전 차단
    ready(); good(); write(p("secret.pem"), "PRIVATE KEY\n")
    want(to_o(script("handoff-commit.py", "비밀 파일 테스트", merge=True)), 1, "handoff-commit.py가 .pem 파일 커밋을 막음")
    has(o(), "secret.pem", "막힌 파일명을 알림")
    rm_f(p("secret.pem"))
    # 에이전트 모델/effort 미고정 확인
    for a in ("backend-dev", "frontend-dev", "qa"):
        hasnt(head_n(os.path.join(SRC, ".claude/agents", a + ".md"), 10), "model:", f"{a}에 고정 model 없음")
        hasnt(head_n(os.path.join(SRC, ".claude/agents", a + ".md"), 10), "effort:", f"{a}에 고정 effort 없음")
    # claude-review.py 긴 파일명 축약 확인 (bash 시험이 python3 -I - 로 돌리던 계산을 그대로 옮겼다)
    raw = "+".join(os.path.basename(x).replace(" ", "_").replace("/", "_") for x in "a b c d e f g h i j k l m n o p q r s t u v w x y z 가나다라마바사아자차카타파하.md".split())
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:6]
    out, used = [], 0
    for ch in raw:
        b = len(ch.encode("utf-8"))
        if used + b > 50:
            break
        out.append(ch); used += b
    LONG_NAME = "".join(out).rstrip("+_-") + "_" + h
    say(len(LONG_NAME.encode("utf-8")) <= 60, f"긴 검토 파일명이 60바이트 아래로 줄어야 함: {LONG_NAME}")


def v68_agy_bridge():
    # agy-bridge.py 동작 + Claude 세션 자체 실행 차단 + handoff-check 호환
    fresh(); write(p("설계_요약.md"), "요약\n")
    for c in [".claude/scripts/agy-bridge.py approve '설계 확인'", "bash .claude/scripts/agy-bridge.py approve '설계 확인'", "sh .claude/scripts/agy-bridge.py say hi",
              "python3 .claude/scripts/agy-bridge.py approve '설계 확인'", "python3 -I .claude/scripts/agy-bridge.py say hi"]:
        want(sh_(c), 2, f"Claude 세션은 agy-bridge.py를 실행 못 함: {c}")
    want(sh_("cat .claude/scripts/agy-bridge.py"), 0, "agy-bridge.py 읽기는 허용")
    want(script("agy-bridge.py", "approve", "알수없는관문", merge=True).rc, 2, "알 수 없는 관문은 거절")
    want(to_o(script("agy-bridge.py", "approve", "--continue", "설계 확인", "로고는 유지", merge=True)), 0, f"agy-bridge 승인 성공: {o()}")
    want(wr("backend/a.py"), 0, "agy-bridge 설계 확인 승인 뒤 앱 코드 쓰기 열림")
    want(head_n(p(".claude/state/status"), 1), "CONTINUE", "agy-bridge --continue가 status를 CONTINUE로 설정")
    want(script("agy-bridge.py", "cancel", "기능 추가", merge=True).rc, 0, "agy-bridge 취소 성공")
    want(wr("backend/a.py"), 2, "agy-bridge 취소 뒤 앱 코드 쓰기 다시 막힘")
    want(to_o(script("agy-bridge.py", "say", "테스트 지시", merge=True)), 0, "agy-bridge say 성공")
    has(cat(p(USERLOG)), "테스트 지시", "사용자지시.md에 원문 기록")
    want(to_o(script("agy-bridge.py", "status", merge=True)), 0, "agy-bridge status 성공")
    want(to_o(script("agy-bridge.py", "brief", merge=True)), 0, "agy-bridge brief 성공")
    has(o(), "[브리핑]", "brief 헤더 포함")


def v70_문서와_요약팩():
    # v7.0: 온디맨드 문서, research-doc·triage 에이전트, gate-pack.py, review_skip  (v68_agy_bridge의 프로젝트를 이어 쓴다)
    for d in ("review.md", "handoff-detail.md", "unattended.md", "agy-orchestrator.md"):
        say(size(os.path.join(SRC, ".claude/docs", d)) > 0, f"온디맨드 문서가 있어야 함: .claude/docs/{d}")
    for a in ("research-doc", "triage"):
        say(size(os.path.join(SRC, ".claude/agents", a + ".md")) > 0, f"에이전트 정의가 있어야 함: {a}")
        has(cat(os.path.join(SRC, ".claude/agents", a + ".md")), "conds a1", f"안 보일 때 읽는 법: {a}")
    want(env_({"HARNESS_UNATTENDED": "1"}, wr, ".claude/docs/review.md"), 2, "무인 실행 중 .claude/docs/ 보호")
    has("\n".join(jq_r(x) for x in dig(json.loads(read(os.path.join(SRC, ".claude/settings.json"))), "permissions", "allow") or []), ".claude/scripts/gate-pack.py", "허용 목록에 gate-pack.py")
    ready(); os.makedirs(p(".claude/state/reports"), exist_ok=True)
    write(p(".claude/state/reports/1단계_qa_120000.md"), "# QA\n\n## 미실행\n- Edge 1024px | 환경 없음 | Windows 필요\n")
    write(p(".claude/state/reports/관문2_지적표.md"), "| 번호 | 문제 | 심각도 | 처리 | 이유 | 원문 위치 |\n|---|---|---|---|---|---|\n| 1 | 권한 누락 | 심각 | 버림 | 오탐 | a.py:1 |\n")
    want(to_o(script("gate-pack.py", "관문2", "30", merge=True)), 0, f"gate-pack.py 성공: {o()}")
    GP = cat(p(".claude/state/reports/관문2_요약팩.md"))
    has(GP, "Edge 1024px", "요약팩에 QA 미실행 포함")
    has(GP, "권한 누락", "요약팩에 버린 심각 지적 포함")


def v70_profile_lite():
    # profile: lite (관문 잠금 해제, 보호·위험명령·에이전트 범위는 유지) 및 잘못된 profile/review_skip 검사
    fresh(); json_edit(p(".claude/harness.json"), lambda d: d.update(profile="lite"))
    want(script("setup.py", "--check", merge=True).rc, 0, "profile=lite는 정상 설정")
    want(wr("설계.md"), 0, "lite: 관문 ⓪ 없이 설계 문서 쓰기 허용")
    want(wr("backend/a.py"), 0, "lite: 설계 확인 없이 앱 코드 쓰기 허용")
    want(wr("data/a.csv"), 2, "lite여도 원본 보호는 유지")
    want(wr(".env"), 2, "lite여도 .env 보호는 유지")
    want(sh_("git reset --hard"), 2, "lite여도 위험한 git 명령 차단 유지")
    want(wr("frontend/a.js", "backend-dev"), 2, "lite여도 에이전트 범위 차단 유지")
    json_edit(p(".claude/harness.json"), lambda d: d.update(profile="weird"))
    want(script("setup.py", "--check", merge=True).rc, 1, "잘못된 profile은 걸림")
    json_edit(p(".claude/harness.json"), lambda d: d.update(profile="full", review_skip=["unknown"]))
    want(script("setup.py", "--check", merge=True).rc, 1, "잘못된 review_skip은 걸림")


# ---------- v7.1: 둘째 창, 하네스 파일 확인 창, run.py 상태 파일, approve.py, chat.py 잠금 ----------
def sec_v7_1():
    v71_둘째_창()
    v71_확인_창()
    v71_approve()
    v71_run()
    v71_chat()
    v71_모델_크기()


def v71_둘째_창():
    # 둘째 창: 다른 claude 프로세스가 살아 있으면 기준 파일을 덮어쓰지 않고 알린다
    fresh(); start2("startup", "s1"); C0 = cx("start-commit")
    has(cx("owner"), "s1 ", "시작 훅이 세션 주인을 적음")
    append(p("docs/a.md"), "z\n"); commit()
    live = subprocess.Popen(["sleep", "300"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # 살아 있는 다른 세션 노릇
    try:
        LIVE = live.pid
        for _ in range(10):
            if pn(LIVE) == "sleep":
                break
            time.sleep(0.3)
        write(p(CTX, "owner"), f"other123456 {LIVE} sleep\n")
        OUT = start2("startup", "s2")
        has(OUT, "다른 Claude 세션", "둘째 창: 시작글에 알림")
        has(OUT, f"pid {LIVE}", "둘째 창: 열려 있는 세션의 pid를 알림")
        want(cx("start-commit"), C0, "둘째 창: 시작 커밋을 덮어쓰지 않음")
        want(cx("current-session"), "s1", "둘째 창: 지금 세션을 덮어쓰지 않음")
        has(cx("owner"), "other123456", "둘째 창: 세션 주인을 바꾸지 않음")
        has(start2("clear", "s2"), "다른 Claude 세션", "둘째 창: /clear 해도 다른 세션이 살아 있으면 다시 알림")
        want(cx("current-session"), "s1", "둘째 창: /clear 해도 지금 세션을 덮어쓰지 않음")
        OUT = start2("startup", "s3", env={"HARNESS_UNATTENDED": "1"})
        hasnt(OUT, "다른 Claude 세션", "무인 실행은 대화 창이 살아 있어도 알리지 않음")
        want(cx("current-session"), "s3", "무인 실행은 지금 세션을 이어받음")
        write(p(CTX, "owner"), f"other123456 {LIVE} 다른이름\n"); append(p("docs/a.md"), "z\n"); commit()
        hasnt(start2("startup", "s4"), "다른 Claude 세션", "pid가 살아 있어도 프로세스 이름이 다르면(pid 재사용) 알리지 않음")
        want(cx("current-session"), "s4", "이름이 다르면 이어받음")
        want(cx("start-commit"), cap(git("rev-parse", "HEAD").out), "이어받으면 시작 커밋을 새로 적음")
        write(p(CTX, "owner"), f"other123456 {LIVE} sleep\n"); live.terminate(); live.wait()
        hasnt(start2("startup", "s5"), "다른 Claude 세션", "앞 세션이 끝났으면 알리지 않음")
        want(cx("current-session"), "s5", "앞 세션이 끝났으면 이어받음")
        has(cx("owner"), "s5 ", "앞 세션이 끝났으면 세션 주인이 바뀜")
    finally:
        if live.poll() is None:
            live.kill(); live.wait()


def v71_확인_창():
    # 하네스 파일: 대화형에서는 막지 않고 사용자 확인 창을 띄운다
    fresh()
    want(wr(".claude/harness.json"), 0, "대화형: 하네스 파일 쓰기를 막지는 않음")
    want(dec(), "ask", "대화형: 하네스 파일은 사용자 확인 창")
    has(jq_file(t("o"), "hookSpecificOutput", "permissionDecisionReason"), ".claude/harness.json", "확인 창에 파일 이름이 나옴")
    want(jq_file(t("o"), "hookSpecificOutput", "hookEventName"), "PreToolUse", "확인 창 출력의 훅 이름")
    for f in ["CLAUDE.md", ".claude/settings.json", ".claude/hooks/protect.py", ".claude/hooks/ctx.conf", ".claude/scripts/run.py", ".claude/agents/qa.md", ".claude/prompts/lead.md", ".claude/docs/review.md", ".claude/handoff/_양식.md",
              ".claude/dashboard/server.py", ".claude/state/.gitignore"]:
        wr(f)
        want(dec(), "ask", f"하네스 파일은 확인 창: {f}")
    for f in ["docs/a.md", ".claude/handoff/인계.md", "요구사항.md"]:
        want(wr(f), 0, f"하네스 파일이 아니면 그대로 지나감: {f}")
        want(dec(), "", f"하네스 파일이 아니면 묻지 않음: {f}")
    want(sh_("echo x >> .claude/hooks/ctx.conf"), 0, "Bash로 하네스 파일을 고쳐도 막지는 않음")
    want(dec(), "ask", "Bash 리다이렉트도 확인 창")
    sh_("sed -i.bak s/a/b/ .claude/harness.json")
    want(dec(), "ask", "sed -i도 확인 창")
    sh_("rm -rf .claude/hooks")
    want(dec(), "ask", "하네스 폴더를 지워도 확인 창")
    sh_("mv .claude/agents docs/옮김")
    want(dec(), "ask", "하네스 폴더를 옮겨도 확인 창")
    sh_("cat .claude/harness.json")
    want(dec(), "", "하네스 파일 읽기는 묻지 않음")
    want(env_({"HARNESS_DEV": "1"}, wr, ".claude/harness.json"), 0, "HARNESS_DEV=1이면 지나감")
    want(dec(), "", "HARNESS_DEV=1이면 묻지 않음")
    want(env_({"HARNESS_UNATTENDED": "1"}, wr, ".claude/harness.json"), 2, "무인 실행에서는 확인 창이 아니라 막음")
    want(dec(), "", "막을 때는 확인 창 출력이 없음")
    want(wr(".claude/harness.json", "backend-dev"), 2, "서브에이전트의 하네스 파일 쓰기는 범위 밖이라 막음")


def v71_approve():
    # approve.py: 사용자가 터미널에서 승인 + CONTINUE. Claude 세션은 실행하지 못한다
    fresh()
    for c in [".claude/scripts/approve.py '관문 1'", "bash .claude/scripts/approve.py --run '관문 1'", "sh .claude/scripts/approve.py 설계 확인",
              "python3 .claude/scripts/approve.py '관문 1'", "/usr/bin/python3 -I .claude/scripts/approve.py --run '관문 1'"]:
        want(sh_(c), 2, f"Claude 세션은 approve.py를 실행 못 함: {c}")
    want(sh_("cat .claude/scripts/approve.py"), 0, "approve.py 읽기는 허용")
    want(script("approve.py", merge=True).rc, 2, "approve.py: 관문 이름이 없으면 사용법")
    want(script("approve.py", "없는 관문", merge=True).rc, 2, "approve.py: 모르는 관문은 거절")
    want(script("approve.py", "설계 확인", merge=True).rc, 2, "approve.py: 설계_요약.md가 없으면 설계 확인을 거절")
    write(p(".claude/state/status"), "GATE\n관문 ① 승인 대기\n")
    want(to_o(script("approve.py", "관문 1", "로고는 그대로", merge=True)), 0, f"approve.py 승인 성공: {o()}")
    want(head_n(p(".claude/state/status"), 1), "CONTINUE", "approve.py가 status를 CONTINUE로")
    has(tail_n(p(APPROVALS), 1), "| 관문 ① | 승인 |", "approve.py가 승인 기록을 남김")
    has(tail_n(p(APPROVALS), 1), "| 터미널", "승인 기록의 출처가 터미널")
    has(cat(p(USERLOG)), "채팅(터미널)", "사용자지시.md에 출처가 터미널로 남음")
    has(cat(p(USERLOG)), "> 로고는 그대로", "추가 지시도 남음")
    want(wr("backend/a.py"), 2, "관문 승인만으로는 앱 코드가 열리지 않음")
    write(p("설계_요약.md"), "요약\n")
    want(script("approve.py", "설계 확인", merge=True).rc, 0, "approve.py 설계 확인 승인")
    want(wr("backend/a.py"), 0, "approve.py 설계 확인 뒤 앱 코드 쓰기 열림")
    script("agy-bridge.py", "approve", "관문 2", merge=True)
    has(tail_n(p(APPROVALS), 1), "| agy", "agy-bridge.py를 직접 부르면 출처는 그대로 agy")


def v71_run():
    # run.py: 상태 파일이 없으면 CONTINUE로 만들어 시작하지 않는다
    fresh(); fake(t("fb", "claude"), "#!/usr/bin/env python3\nimport sys\nsys.exit(0)\n"); PATH = t("fb") + os.pathsep + os.environ.get("PATH", "")
    rm_f(p(".claude/state/status"))
    want(in_proj("run.py", "1", PATH=PATH), 2, "run.py: 상태 파일이 없으면 시작하지 않음")
    has(o(), "setup.py", "run.py: setup.py를 먼저 실행하라고 알림")
    say(not os.path.lexists(p(".claude/state/status")), "run.py: 상태 파일을 만들지 않음")
    write(p(".claude/state/status"), "GATE\n관문 ① 승인 대기\n"); os.makedirs(p(CTX), exist_ok=True); ME = os.getpid(); write(p(CTX, "owner"), f"s1 {ME} {pn(ME)}\n")   # 이 시험 프로세스가 열려 있는 대화 창 노릇
    want(in_proj("run.py", "1", PATH=PATH), 0, "run.py: GATE면 일하지 않고 끝남")
    has(o(), "status=GATE", "run.py: 멈춘 이유를 알림")
    has(o(), f"대화형 Claude 세션(pid {ME})", "run.py: 열려 있는 대화 창을 알림")
    say(not os.path.lexists(p(".claude/state/run.lock")), "run.py: 끝나면 잠금을 지움")


def v71_chat():
    # chat.py: 두 개 동시에 돌지 않는다
    fresh(); os.makedirs(p(".claude/state/chat.lock"), exist_ok=True); write(p(".claude/state/chat.lock/pid"), f"{os.getpid()}\n"); os.makedirs(p(CTX), exist_ok=True); write(p(CTX, "swap-requested"), '{"session_id":"s1"}\n')
    want(in_proj("chat.py", CHAT_CLAUDE="true"), 2, "chat.py: 이미 돌고 있으면 시작하지 않음")
    has(o(), "이미 chat.py", "chat.py: 이미 돌고 있다고 알림")
    say(os.path.isdir(p(".claude/state/chat.lock")) and os.path.isfile(p(CTX, "swap-requested")), "chat.py: 돌고 있는 chat.py의 잠금과 교대 표시를 건드리지 않음")
    dead = subprocess.Popen(["sleep", "0"], stdin=subprocess.DEVNULL); dead.wait(); write(p(".claude/state/chat.lock/pid"), f"{dead.pid}\n")   # 이미 끝난 프로세스의 번호
    want(in_proj("chat.py", CHAT_CLAUDE="true"), 0, f"chat.py: 죽은 잠금은 치우고 시작: {o()}")
    say(not os.path.lexists(p(".claude/state/chat.lock")), "chat.py: 끝나면 잠금을 지움")
    has(cat(p(".claude/state/.gitignore")), "chat.lock/", "chat.lock은 Git이 추적하지 않음")


def v71_모델_크기():
    # 모델 크기: 기준보다 일찍 압축되면 원인과 고칠 곳을 알린다
    fresh(); start2("startup", "s1"); os.makedirs(p(".claude/state/logs"), exist_ok=True); write(p(CTX, "s1.json"), '{"session_id":"s1","tokens":150000,"model":"시험-모델"}\n')
    append(p(".claude/state/logs/ctx-events.log"), "2026-12-11 10:00:00 | s1 | 150000 | 요약(auto, 대화형) | 변경 0개\n")
    OUT = start2("compact", "s1")
    has(OUT, "ctx.conf", "일찍 압축되면 ctx.conf를 낮추라고 알림")
    has(OUT, "시험-모델", "일찍 압축되면 지금 모델 이름을 알림")
    has(OUT, "100만 토큰", "일찍 압축되면 모델 크기 원인을 알림")
    has(cap(script("setup.py", merge=True).out), "100만 토큰 모델", "setup.py가 교대 기준의 모델 크기를 알림")


# ---------- 이 프로젝트 설정 ----------
def sec_이_프로젝트_설정():
    if "[채움]" not in read(os.path.join(SRC, ".claude/harness.json")):
        fresh(); shutil.copy(os.path.join(SRC, ".claude/harness.json"), p(".claude/harness.json"))
        try:
            hj = json.loads(read(p(".claude/harness.json")))
        except ValueError:
            hj = {}
        for k in [jq_r(x) for x in dig(hj, "protected") or []]:
            d = k[:-1] if k.endswith("/") else k; os.makedirs(p(d), exist_ok=True)
            want(wr(f"{d}/시험.txt"), 2, f"이 프로젝트의 보호 폴더: {k}")
        for k in [jq_r(x) for x in dig(hj, "app") or []]:
            f = f"{k}시험.txt" if k.endswith("/") else k.replace("*", "시험", 1)
            want(wr(f), 2, f"이 프로젝트의 앱 코드(승인 전): {k}")


# ---------- 파일 형식 ---------- (bash 시험에는 없던 것: 훅과 스크립트가 모두 파이썬으로 옮겨졌는지 본다)
def sec_파일_형식():
    fresh()
    found = []                                                 # (저장소 기준 경로, 실제 경로)
    for d in (".claude/hooks", ".claude/scripts"):
        for here, ds, fs in os.walk(p(d)):
            ds[:] = sorted(x for x in ds if x != "__pycache__")
            found += [(os.path.relpath(os.path.join(here, x), v.P), os.path.join(here, x)) for x in sorted(fs)]
    sh = [r for r, f in found if r.endswith(".sh")]
    say(not sh, "훅과 스크립트에 셸 파일이 없어야 함")
    pys = [(r, f) for r, f in found if r.endswith(".py")]
    lib = lambda r: os.path.basename(r) == "protect.py" or re.search(r"_(lib|ext)\.py$", r)   # 불러다 쓰는 파일(…_lib.py, 부가 기능의 …_ext.py)과 protect.py는 실행 파일이 아니다
    bad = [r for r, f in pys if not lib(r) and (mode(f) != "755" or (lines(read(f)) or [""])[0] != "#!/usr/bin/env python3")]
    say(not bad, f"실행 파일은 755이고 python3 첫 줄이 있어야 함: {' '.join(bad)}")
    bad = []
    for r, f in pys:
        try:
            with open(f, encoding="utf-8") as fh:
                ast.parse(fh.read(), r)
        except (OSError, SyntaxError, ValueError):
            bad.append(r)
    say(not bad, f"모든 파이썬 파일이 문법에 맞아야 함: {' '.join(bad)}")


# ════════════════════════════ 섹션 목록 ════════════════════════════
# (제목, 함수, 앞 섹션) — 위에서 아래로 돈다. 셋째 칸: 그 섹션이 만든 프로젝트(v.P)를 이어 쓰면 그 제목, 아니면 None.
# ════════════════════════════ 부가 기능 연결 (v9.1) ════════════════════════════
# 1인용에는 부가 기능이 없다. 연결 지점이 불리는지만 가짜 부가 기능(harness_ext.py)으로 본다. 팀 방식 자체의 시험은 팀 부가 기능의 team-test.py에 있다.
FAKE_EXT = r'''"""시험용 가짜 부가 기능"""
LABEL = "부가"
def active(root, conf=None): return True
def state(root, sid=None):
    import os
    return (not os.path.exists(os.path.join(root, "막음")), "시험용으로 막았습니다", {})
class Rules:
    sid = ""
    def write(self, r, how):
        if r == "docs/ext.md": P.block("부가 규칙: " + r)
    def read(self, r, kind):
        if r == "docs/secret.md": P.block("부가 규칙(읽기): " + r)
    def reads(self, name, args, cwd): pass
    def command(self, name, args, assigns, cwd):
        if name == "extcmd": P.block("부가 규칙(명령)")
    def git(self, sub, rest, gopt, gcwd, agent):
        if sub == "tag": P.block("부가 규칙(git)")
    def tree(self, p, cwd, how): pass
    def design_closed(self): return "부가: 설계 문서 잠김"
    def app_closed(self, st, h): return None
def protect(p):
    global P
    P = p
    return Rules()
def approval(root, info, name, kind, via="chat"): return (name != "관문 ③", "부가: 받지 않는 승인", " | 부가")
def session_head(root, ok, why, info): return "[부가] 머리글"
def head_part(root): return {"부가 머리글": 10}
def changed_files(root, start, git): return None
def record_skip(): return ()
def scope_fn(root, conf): return lambda p: True
def private_dirs(): return ()
def review_exclude(): return ()
def before_commit(root): return ""
def setup_problems(root, conf): return []
def setup_apply(root, conf, check): return []
def setup_notes(root, conf): pass
'''


def sec_부가_기능_연결():
    fresh()
    EXT = p(".claude/scripts/harness_ext.py")
    # 다른 명령을 대신 돌려 주는 명령은 벗겨서 본다(1인용의 위험 명령 차단이 뚫리지 않게)
    for c in ["timeout 5 git reset --hard", "nice git stash", "taskpolicy -b nice -n 15 git reset --hard", "bash -c 'git reset --hard'", "bash -euo pipefail -c 'git stash'",
              "sh -lc 'cat .env'", "eval 'git reset --hard'", "xargs git stash", "env git reset --hard", "nohup git clean -fd", "stdbuf -o L git stash", "env -S 'git status'"]:
        want(sh_(c), 2, f"감싼 명령도 막혀야 함: {c}")
    for c in ["timeout 60 git status", "taskpolicy -b nice -n 15 true", "bash -c 'echo hi'", "bash -euo pipefail -c 'echo hi'", "eval echo hi", "xargs grep a", "env FOO=1 ls",
              "find . -name a.md -exec cat {} +", "find docs -name '*.md' -exec grep -l a {} +", "timeout", "nice -n", "bash -c", "bash -o", "eval", "xargs"]:
        want(sh_(c), 0, f"감싼 명령이 지나가야 함: {c}")
    want(sh_("find .env -exec cat {} +"), 2, "find -exec로 .env를 읽는 것은 막는다")
    want(sh_("find data -name a.csv -exec rm {} +"), 2, "find -exec rm은 시작 폴더를 쓰기 대상으로 본다")
    # 부가 기능이 없으면 연결 지점은 아무 일도 하지 않는다
    if os.path.exists(EXT): os.remove(EXT)             # 팀 부가 기능을 얹은 저장소에서 돌려도 같은 것을 보게
    for f in ("team_lib.py", "task.py", "team-check.py", "team-test.py"):
        if os.path.exists(p(".claude/scripts", f)): os.remove(p(".claude/scripts", f))
    want(lib("print(h.ext(sys.argv[1]))"), "None", "부가 기능이 없으면 ext()는 None")
    want(wr("docs/ext.md"), 0, "부가 기능이 없으면 부가 규칙도 없다")
    # harness.json에 부가 기능의 절만 있고 설치가 빠졌으면: 그 규칙이 꺼진 채로 일하지 않게 모든 연결 지점이 멈춘다(읽기는 된다)
    def stopped(why, tag):
        want(wr("docs/a.md"), 2, f"{tag}: 쓰기를 막는다"); has(read(t("e")), why, f"{tag}: 이유를 알린다")
        want(rd("docs/a.md"), 0, f"{tag}: 읽기는 된다")
        for c in ["git commit --allow-empty -m x", "git add -A", "git mv docs/a.md docs/b.md", "git push origin main", "git switch -c x", "timeout 5 git commit -m x", "echo hi > docs/b.md", "rm docs/a.md",
                  "git diff --output=docs/pwn.md", "git diff --output docs/pwn.md", "git show HEAD:docs/a.md --output=docs/pwn.md", "git log -1 --outp=docs/pwn.md",
                  "git -c diff.external=x diff", "git -c core.fsmonitor=x status", "git --git-dir=.git status", "git grep -Ovim a", "git grep -nOvim a", "git help status", "bash -c 'git diff --output=docs/pwn.md'",
                  "GIT_DIR=.git git status", "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=diff.external GIT_CONFIG_VALUE_0=x git diff", "export GIT_WORK_TREE=."]:
            want(sh_(c), 2, f"{tag}: 막혀야 하는 명령: {c}")
        for c in ["git status", "git diff", "git log --oneline", "git -C . status", "git show HEAD", "ls docs", "cat docs/a.md"]:
            want(sh_(c), 0, f"{tag}: 읽기뿐인 명령은 지나간다: {c}")
        before = sorted(os.listdir(p(CTX))) if os.path.isdir(p(CTX)) else []
        has(start("startup"), why, f"{tag}: 시작글 맨 위에서 알린다")
        want(sorted(os.listdir(p(CTX))) if os.path.isdir(p(CTX)) else [], before, f"{tag}: 시작 훅이 기준 파일을 쓰지 않는다")
        log, ap = read(p(USERLOG)), read(p(APPROVALS))
        has(user("관문 ⓪ 승인"), why, f"{tag}: 사용자 말을 기록하지 않고 알린다")
        want(read(p(USERLOG)), log, f"{tag}: 사용자지시.md가 그대로다"); want(read(p(APPROVALS)), ap, f"{tag}: 승인기록.md가 그대로다")
        want(script("agy-bridge.py", "approve", "관문 ⓪", merge=True).rc, 2, f"{tag}: agy-bridge도 기록하지 않는다")
        want(read(p(APPROVALS)), ap, f"{tag}: agy-bridge 뒤에도 승인기록.md가 그대로다")
        r = script("handoff-commit.py", "x", merge=True)
        want(r.rc, 1, f"{tag}: 인계 커밋을 하지 않는다"); has(r.out, why, f"{tag}: 인계 커밋이 이유를 알린다")
        want(script("run.py", merge=True).rc, 2, f"{tag}: run.py가 시작하지 않는다")
        want(script("chat.py", merge=True).rc, 2, f"{tag}: chat.py가 시작하지 않는다")
        r = script("setup.py", "--check", merge=True)
        want(r.rc, 1, f"{tag}: setup.py --check가 걸린다"); has(r.out, why, f"{tag}: setup.py가 이유를 알린다")

    json_edit(p(".claude/harness.json"), lambda c: c.update(team={"base": "main", "maintainer": "a", "deputy": "b"}))
    stopped("설치돼 있지 않습니다", "team 절만 있음")
    json_edit(p(".claude/harness.json"), lambda c: c.update(team=None))
    want(wr("docs/a.md"), 2, "team 절의 값이 null이어도 절이 있는 것으로 본다")
    json_edit(p(".claude/harness.json"), lambda c: c.pop("team"))
    want(script("setup.py", "--check", merge=True).rc, 0, "절을 지우면 정상")
    hasnt(start("startup"), "설치돼 있지 않습니다", "절이 없으면 알리지 않는다")
    want(wr("docs/a.md"), 0, "절을 지우면 다시 쓸 수 있다")
    # 부가 기능 파일이 깨졌으면(문법 오류, 함께 있어야 할 파일이 없음) team 절이 없어도 같은 식으로 멈춘다
    write(EXT, "import 없는_모듈_xyz\n")
    stopped("읽지 못했습니다", "깨진 부가 기능")
    write(EXT, "def active(:\n")
    want(wr("docs/a.md"), 2, "문법 오류인 부가 기능도 쓰기를 막는다"); has(read(t("e")), "읽지 못했습니다", "문법 오류라고 알린다")
    write(EXT, "")
    want(wr("docs/a.md"), 2, "빈 부가 기능 파일(갖춰야 할 함수가 없음)도 쓰기를 막는다"); has(read(t("e")), "없는 것: LABEL", "무엇이 없는지 알린다")
    has(user("관문 ⓪ 승인"), "읽지 못했습니다", "빈 부가 기능 파일: 사용자 말을 기록하지 않고 알린다")
    r = script("setup.py", "--check", merge=True)
    want(r.rc, 1, "빈 부가 기능 파일: setup.py --check가 걸린다"); has(r.out, "읽지 못했습니다", "빈 부가 기능 파일: setup.py가 이유를 알린다"); hasnt(r.out, "Traceback", "빈 부가 기능 파일: setup.py가 오류 글 없이 알린다")
    write(EXT, FAKE_EXT.replace("def active(root, conf=None): return True", "def active(root, conf=None): raise RuntimeError('x')"))
    want(wr("docs/a.md"), 2, "켜져 있는지 답하지 못하는 부가 기능도 쓰기를 막는다"); has(read(t("e")), "온전하지 않습니다", "온전하지 않다고 알린다")
    os.remove(EXT)
    want(wr("docs/a.md"), 0, "깨진 파일을 지우면 다시 쓸 수 있다")
    # 부가 기능이 설치돼 있는데 harness.json을 읽지 못하면 켜져 있는지 알 수 없다: 꺼진 것으로 치지 않고 멈춘다
    good = read(p(".claude/harness.json"))
    write(EXT, FAKE_EXT.replace("def active(root, conf=None): return True", "def active(root, conf=None): return False"))
    want(wr("docs/a.md"), 0, "부가 기능이 설치돼 있어도 꺼져 있으면 1인용 그대로다")
    for body, tag in (("{ 깨진 json", "깨진 harness.json"), ("[]", "모양이 틀린 harness.json")):
        write(p(".claude/harness.json"), body)
        log, ap = read(p(USERLOG)), read(p(APPROVALS))
        has(user("관문 ⓪ 승인"), "켜져 있는지 알 수 없습니다", f"{tag} + 부가 기능: 사용자 말을 기록하지 않고 알린다")
        want(read(p(USERLOG)), log, f"{tag} + 부가 기능: 사용자지시.md가 그대로다"); want(read(p(APPROVALS)), ap, f"{tag} + 부가 기능: 승인기록.md가 그대로다")
        want(script("agy-bridge.py", "approve", "관문 ⓪", merge=True).rc, 2, f"{tag} + 부가 기능: agy-bridge도 기록하지 않는다")
        has(start("startup"), "켜져 있는지 알 수 없습니다", f"{tag} + 부가 기능: 시작글이 알린다")
        say(script("handoff-commit.py", "x", merge=True).rc != 0, f"{tag} + 부가 기능: 인계 커밋을 하지 않는다")
        say(script("run.py", merge=True).rc != 0, f"{tag} + 부가 기능: run.py가 시작하지 않는다")
        want(wr("docs/a.md"), 2, f"{tag} + 부가 기능: 쓰기는 보호 훅이 막는다(훅 고장)")
    os.remove(EXT)
    hasnt(user("이 말은 기록된다"), "알 수 없습니다", "부가 기능이 없는 1인용은 harness.json이 깨져도 예전처럼 사용자 말을 기록한다")
    has(read(p(USERLOG)), "이 말은 기록된다", "깨진 harness.json의 1인용: 사용자지시.md에 남는다")
    write(p(".claude/harness.json"), good)
    want(wr("docs/a.md"), 0, "harness.json을 되돌리면 다시 쓸 수 있다")
    # 가짜 부가 기능: 연결 지점이 불린다
    write(EXT, FAKE_EXT)
    want(wr("docs/ext.md"), 2, "연결: 쓰기 규칙"); has(read(t("e")), "부가 규칙: docs/ext.md", "부가 기능의 막는 글이 나온다")
    want(wr("docs/a.md"), 0, "부가 규칙에 안 걸리는 쓰기는 지나간다")
    want(rd("docs/secret.md"), 2, "연결: 읽기 규칙")
    want(sh_("extcmd x"), 2, "연결: 명령 규칙"); want(sh_("timeout 5 extcmd x"), 2, "연결: 감싼 명령도 부가 규칙을 받는다")
    want(sh_("git tag v1"), 2, "연결: git 규칙"); want(sh_("git status"), 0, "부가 규칙에 안 걸리는 git은 지나간다")
    want(wr("설계.md"), 2, "연결: 설계 문서 잠금의 글"); has(read(t("e")), "부가: 설계 문서 잠김", "부가 기능이 잠금의 글을 정한다")
    has(start("startup"), "[부가] 머리글", "연결: 시작글 머리")
    user("관문 ① 승인")
    has(read(p(APPROVALS)), "| 부가", "연결: 승인 줄 끝에 부가 기능이 준 글이 붙는다")
    has(user("관문 ③ 승인"), "부가: 받지 않는 승인", "연결: 부가 기능이 받지 않는 승인은 알리기만 한다")
    hasnt(read(p(APPROVALS)), "관문 ③", "받지 않은 승인은 기록하지 않는다")
    write(p("막음"), "")
    n = len(lines(read(p(USERLOG))))
    has(user("이 말은 기록되지 않는다"), "부가: 지금은 작업할 수 없는 상태", "연결: 쓸 수 없는 상태를 알린다")
    want(len(lines(read(p(USERLOG)))), n, "쓸 수 없는 상태에서는 사용자 말을 기록하지 않는다")
    r = script("run.py", merge=True)
    want(r.rc, 2, "연결: 쓸 수 없는 상태면 run.py가 돌지 않는다"); has(r.out, "시험용으로 막았습니다", "그 이유를 보여 준다")


SECTIONS = [
    ("보호", sec_보호, None),
    ("승인 전 앱 코드", sec_승인_전_앱_코드, "보호"),
    ("성공 기준", sec_성공_기준, "승인 전 앱 코드"),
    ("안 쓰는 담당", sec_안_쓰는_담당, "성공 기준"),
    ("훅 고장", sec_훅_고장, None),
    ("내 말 기록", sec_내_말_기록, None),
    ("교대 알림", sec_교대_알림, None),
    ("압축", sec_압축, None),
    ("인계", sec_인계, None),
    ("사라진 기록", sec_사라진_기록, None),
    ("시작글과 기록", sec_시작글과_기록, None),
    ("서브에이전트에게 조건 보내기", sec_서브에이전트에게_조건_보내기, None),
    ("거둠과 참고", sec_거둠과_참고, None),
    ("조건과 실패는 모두 사용자 말이 있어야 거둔다", sec_조건과_실패는_모두_사용자_말이_있어야_거둔다, None),
    ("사용자가 정한 조건", sec_사용자가_정한_조건, None),
    ("사용자 말의 인용", sec_사용자_말의_인용, None),
    ("하던 일과 검증", sec_하던_일과_검증, None),
    ("대조할 것", sec_대조할_것, None),
    ("옛 기록의 색인", sec_옛_기록의_색인, None),
    ("말 기록이 실패할 때", sec_말_기록이_실패할_때, None),
    ("멀쩡한 것을 막지 않기", sec_멀쩡한_것을_막지_않기, None),
    ("여러 번 교대해도 이어지는지", sec_여러_번_교대해도_이어지는지, None),
    ("승인 이름", sec_승인_이름, None),
    ("새 세션 비교표", sec_새_세션_비교표, None),
    ("교대 실행", sec_교대_실행, None),
    ("범위 비교", sec_범위_비교, None),
    ("검토", sec_검토, None),
    ("설정", sec_설정, None),
    ("v6.7: 명령 해석(주석·heredoc)과 볼륨", sec_v6_7_명령_해석과_볼륨, None),
    ("v6.7: 그 밖의 에이전트 쓰기 범위", sec_v6_7_그_밖의_에이전트_쓰기_범위, None),
    ("v6.7: 인계 커밋(handoff-commit.py)", sec_v6_7_인계_커밋, None),
    ("v6.7: 인계의 L번호와 2절 파일", sec_v6_7_인계의_L번호와_2절_파일, None),
    ("v6.7: 교대 표시(swap-now.py)와 Stop 훅", sec_v6_7_교대_표시와_Stop_훅, None),
    ("v6.7: 승인 말", sec_v6_7_승인_말, None),
    ("v6.7: 8절 통과 줄", sec_v6_7_8절_통과_줄, None),
    ("v6.7: 설정(source_files·test_by)과 원문 대조 검토", sec_v6_7_설정과_원문_대조_검토, None),
    ("v6.7: 버전", sec_v6_7_버전, None),
    ("v6.7.1: 따옴표 안 명령 치환, 승인 뒤 교대 알림, 파일 확장자", sec_v6_7_1_따옴표_안_명령_치환_승인_뒤_교대_알림_파일_확장자, None),
    ("v6.8: 관문 ⓪, _성공기준 보호, setup 양방향/ignore, SubagentStart 필터링, 커밋 안전 점검, 긴 검토 파일명", sec_v6_8, None),
    ("v7.1: 둘째 창, 하네스 파일 확인 창, run.py 상태 파일, approve.py, chat.py 잠금", sec_v7_1, None),
    ("v9.1: 감싼 명령과 부가 기능 연결", sec_부가_기능_연결, None),
    ("이 프로젝트 설정", sec_이_프로젝트_설정, None),
    ("파일 형식", sec_파일_형식, None),
]


def chosen(only):
    """--only로 고른 섹션과, 그 섹션이 이어 쓰는 앞 섹션들(순서는 SECTIONS대로)"""
    if not only:
        return list(SECTIONS)
    by_title = {s[0]: s for s in SECTIONS}
    pick = set()
    for title, _, before in SECTIONS:
        if any(x in title for x in only):
            while title and title not in pick:
                pick.add(title)
                title = by_title[title][2]
    return [s for s in SECTIONS if s[0] in pick]


def main():
    ap = argparse.ArgumentParser(description="하네스 시험")
    ap.add_argument("--only", action="append", metavar="제목", help="제목에 이 글이 든 섹션만 본다(여러 번 적을 수 있다)")
    ap.add_argument("-v", "--verbose", action="store_true", help="섹션마다 몇 가지를 봤는지 보여 준다")
    a = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    todo = chosen(a.only)
    if not todo:
        print("그런 섹션이 없습니다: " + ", ".join(a.only), file=sys.stderr)
        sys.exit(2)
    print("하네스 시험 시작", flush=True)
    for title, fn, _ in todo:
        n0, f0, t0 = OK + NG, NG, time.time()
        try:
            fn()
        except Exception as e:      # 시험 코드가 멈추면 실패 하나로 세고 다음 섹션으로 간다
            traceback.print_exc()
            say(False, f"[{title}] 시험 코드가 멈췄습니다: {e!r}")
        if a.verbose:
            print(f"  {title}: {OK + NG - n0}가지, 실패 {NG - f0}, {time.time() - t0:.0f}초", flush=True)
    print(f"시험 {OK + NG}가지: 통과 {OK}, 실패 {NG}")
    if NG > 0:
        print("실패한 것:" + "".join("\n  - " + x for x in FAILS))
        sys.exit(1)


if __name__ == "__main__":
    main()
