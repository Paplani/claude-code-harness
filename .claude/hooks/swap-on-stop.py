#!/usr/bin/env python3
"""Stop 훅: chat.py 아래 대화형 세션이 교대 준비를 마치고 응답을 끝냈으면 그 claude를 끝낸다.
chat.py가 교대 표시를 보고 새 세션을 띄운다. chat.py 밖(일반 대화형·run.py)에서는 아무것도 하지 않는다.
끝내는 조건(모두):
  1) HARNESS_CHAT=1, HARNESS_CHAT_PID 있음(chat.py가 띄운 세션)
  2) 교대 표시(.claude/state/ctx/swap-requested)가 있고 그 session_id가 이 세션
  3) 이 세션이 시작된 뒤 인계.md가 커밋됐고(교대 표시는 그 커밋 뒤에 생기므로 표시 시각이 아니라 세션 시작 시각과 비교),
     인계 '교대' 행이 '준비됨'이고, 인계.md에 커밋 안 한 수정이 없음. 단 swap-now.py가 남긴 표시(kind manual)는 표시 뒤의 인계 커밋만 인정한다
  4) 1초 기다린 뒤에도 새 사용자 입력이 없고(대기열 메시지가 처리되기 시작했으면 취소) claude가 아직 살아 있음
조건이 안 되면 그대로 둔다(사용자와 대화 계속). 다음 경고에서 다시 절차를 지시받는다.
표시의 stopped_at은 실제로 SIGTERM을 보낼 때만 적는다 → chat.py는 stopped_at이 있을 때만 새 세션을 띄운다.
교대를 미루려면 표시를 지운다(rm .claude/state/ctx/swap-requested). 40만을 넘은 뒤 다음 커밋, 또는 48만을 넘은 뒤 2만마다 다시 생긴다.
CHAT_CLAUDE 대체 명령은 claude를 exec하는 래퍼만 쓴다(끝낼 대상 = 부모가 chat.py인 프로세스).
1초 뒤의 처리는 이 파일을 --finish로 다시 띄운 별도 프로세스가 한다(훅이 끝난 뒤에도 남는다).
"""
import json, os, re, signal, subprocess, sys, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

MARK = os.path.join(ROOT, ".claude/state/ctx/swap-requested")
LOG = os.path.join(ROOT, ".claude/state/logs/chat.log")
H = ".claude/handoff/인계.md"


def jstr(v):
    """jq -r '… // empty'와 같다: null·false는 빈 글자, 글자는 그대로, 나머지는 JSON(jq처럼 2칸 들여쓰기)."""
    if v is None or v is False: return ""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=2)


def digits(s):
    return bool(re.fullmatch(r"[0-9]+", s))


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f: f.write(f"{harness_lib.now()} | Stop 훅: {msg}\n")
    except OSError:
        pass


def git(*a):
    try: return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, errors="replace")
    except OSError: return subprocess.CompletedProcess(a, 1, "", "")


def finish(tp, lines, target, sid):
    """훅이 끝난 뒤 처리(훅 실행 중에 부모를 죽이지 않도록 1초 뒤). 그사이 새 사용자 입력이 대화 기록에 생기면 취소."""
    time.sleep(1)
    try:
        with open(tp, "rb") as f: new = f.read().split(b"\n")[lines:]
    except OSError:
        new = []
    for x in new:
        try: d = json.loads(x.decode("utf-8", "replace"))
        except ValueError: continue
        if isinstance(d, dict) and d.get("type") == "user":
            log(f"새 사용자 입력이 있어 교대 취소(session {sid})"); return
    if not harness_lib.alive(target):
        log(f"claude가 이미 끝나 있어 교대하지 않음(session {sid})"); return
    d, ok = harness_lib.read_json(MARK), False
    if isinstance(d, dict):
        d["stopped_at"] = harness_lib.now_iso()
        try:
            with open(MARK + ".tmp", "w", encoding="utf-8") as f: f.write(harness_lib.compact(d) + "\n")
            if os.path.isfile(MARK):
                os.replace(MARK + ".tmp", MARK); ok = True
        except OSError:
            pass
    if not ok:
        try: os.remove(MARK + ".tmp")
        except OSError: pass
        log(f"교대 표시가 없어져 교대 취소(session {sid})"); return
    try: os.kill(target, signal.SIGTERM)
    except OSError: pass


def main():
    chat_pid = os.environ.get("HARNESS_CHAT_PID", "")
    if not (os.environ.get("HARNESS_CHAT") == "1" and digits(chat_pid)): sys.exit(0)
    try: d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError: d = None
    if not isinstance(d, dict): d = {}
    if jstr(d.get("agent_id")): sys.exit(0)
    sid, tp = jstr(d.get("session_id")).rstrip("\n"), jstr(d.get("transcript_path")).rstrip("\n")
    if not (sid and os.path.isfile(MARK)): sys.exit(0)
    ext = harness_lib.ext(ROOT)
    if ext and not ext.state(ROOT, sid)[0]: sys.exit(0)   # 부가 기능(팀 방식 등): 쓸 수 없는 상태면 아무것도 하지 않는다
    mark = harness_lib.read_json(MARK)
    if not isinstance(mark, dict): mark = {}
    if jstr(mark.get("session_id")).rstrip("\n") != sid: sys.exit(0)
    epoch = (jstr(mark.get("epoch")) or "0").rstrip("\n")
    st = harness_lib.read_text(os.path.join(ROOT, ".claude/state/ctx", sid + ".start")).rstrip("\n")
    if not digits(st): st = epoch
    st = int(st) if digits(st) else 0
    old = False
    ct = git("log", "-1", "--format=%ct", "--", H).stdout.strip()
    if jstr(mark.get("kind")) == "manual":           # swap-now.py: 표시를 남긴 뒤 인계를 커밋해야 한다
        if digits(epoch) and int(epoch) > st: st = int(epoch)
        mh, lc = jstr(mark.get("head")).rstrip("\n"), git("log", "-1", "--format=%H", "--", H).stdout.strip()
        if mh and lc and git("merge-base", "--is-ancestor", lc, mh).returncode == 0: old = True   # 표시할 때 이미 있던 인계 커밋(같은 초여도)
    ready = any(re.match(r"\|[ \t\r\f\v]*교대[ \t\r\f\v]*\|[ \t\r\f\v]*준비됨", x) for x in harness_lib.read_text(os.path.join(ROOT, H)).split("\n"))
    if not digits(ct) or int(ct) < st or old or not ready or git("status", "--porcelain", "--", H).stdout.strip():
        harness_lib.emit({"systemMessage": "교대 대기: 하던 단계를 끝내고 .claude/scripts/handoff-commit.py --swap \"메시지\"로 인계를 커밋하면, 응답이 끝날 때 새 세션으로 바꿉니다. 미루려면 .claude/state/ctx/swap-requested를 지우세요."})
        sys.exit(0)

    # 인계 검사: 걸리면 교대하지 않고 인계부터 고치게 한다. 이미 한 번 막았으면(stop_hook_active) 반복하지 않고 알리기만 한다.
    try:
        r = harness_lib.run_py(ROOT, ".claude/scripts/handoff-check.py", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, capture_output=False)
        rc, why = r.returncode, (r.stdout or "").rstrip("\n")
    except Exception as e:
        rc, why = 1, f"handoff-check.py를 실행하지 못했습니다: {e}"
    if rc != 0:
        log(f"인계 검사에 걸려 교대 안 함(session {sid}): {why.replace(chr(10), ';')};")
        if jstr(d.get("stop_hook_active")) == "true":
            harness_lib.emit({"systemMessage": f"교대 대기: 인계 검사에 걸렸습니다. {why}"})
        else:
            harness_lib.emit({"decision": "block", "reason": f"인계 검사에 걸려 교대하지 않았습니다. 아래를 고치고 인계.md를 다시 커밋한 뒤 응답을 끝내세요.\n{why}"})
        sys.exit(0)

    # 이 훅의 조상 중 부모가 chat.py인 프로세스 = 끝낼 claude
    p, target = os.getpid(), 0
    for _ in range(15):
        pp = harness_lib.ppid(p)
        if pp <= 1: break
        if str(pp) == chat_pid:
            target = p; break
        p = pp
    if not target:
        log(f"끝낼 claude를 찾지 못함(session {sid})")
        harness_lib.emit({"systemMessage": "자동 교대 실패: 끝낼 claude 프로세스를 찾지 못했습니다. /exit 한 뒤 chat.py가 멈추면 다시 실행하세요."})
        sys.exit(0)

    try:
        with open(tp, "rb") as f: lines = f.read().count(b"\n")
    except OSError:
        lines = 0
    subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "--finish", tp, str(lines), str(target), sid],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    harness_lib.emit({"systemMessage": "교대 준비 완료 — 1초 뒤 이 세션을 닫고 chat.py가 새 세션을 띄웁니다(그사이 입력하면 취소)."})
    sys.exit(0)


if len(sys.argv) == 6 and sys.argv[1] == "--finish":
    finish(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
else:
    main()
