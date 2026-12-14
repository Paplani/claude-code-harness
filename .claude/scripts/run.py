#!/usr/bin/env python3
"""무인 실행기: 새 세션을 차례로 띄워 인계 파일로 이어 간다. 세션 하나 = `claude -p` 한 번.
사용법: .claude/scripts/run.py [최대 세션 수(기본 12)]
  멈추는 조건: status 첫 단어가 CONTINUE가 아님(GATE·DONE·BLOCKED·그 밖의 값) / 인계 검사(handoff-check.py)에 걸림
               / 두 세션 연속 진척 없음(커밋·status 변화 없음, 정상 종료 기준)
               / 비정상 종료(rc≠0) 3회 연속 / 최대 세션 수
  다시 시작: 관문 확인 후 터미널에서 .claude/scripts/approve.py --run "<관문>"(승인 기록 + CONTINUE + 다시 실행).
             대화 창에서 승인했다면 status 첫 줄을 CONTINUE로 바꾸고 다시 실행. 답·반려는 대화 창에서 말한다(승인은 훅과 approve.py가 적은 것만 센다).
  status 파일이 없으면 시작하지 않는다(setup.py가 GATE로 만든다).
환경변수: RUN_MODEL(기본 opus) RUN_EFFORT(기본 high). 교대 기준은 .claude/hooks/ctx.conf에서만 바꾼다(환경변수보다 우선).
  RUN_RETRY_SLEEP(기본 300): 비정상 종료 뒤 다시 시도하기 전에 쉬는 초.
잠금: .claude/state/run.lock — run.py가 두 개 동시에 돌지 않게 한다(남아 있으면 그 pid가 살아 있는지 보고 지운다).
"""
import glob, json, os, re, shutil, signal, subprocess, sys, time

sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

MAX = (sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else "12")
MODEL = os.environ.get("RUN_MODEL") or "opus"
EFFORT = os.environ.get("RUN_EFFORT") or "high"
STATE = os.path.join(ROOT, ".claude/state")
STATUS = os.path.join(STATE, "status")
RLOG = os.path.join(STATE, "logs/runner.log")       # 실행기 기록 (Git 추적 안 함)
LOCK = os.path.join(STATE, "run.lock")


def log(msg):
    """화면에 쓰고 runner.log에도 덧붙인다."""
    line = f"{harness_lib.now()} | {msg}"
    try:
        with open(RLOG, "a", encoding="utf-8") as f: f.write(line + "\n")
    except OSError:
        pass
    print(line, flush=True)


def word():
    return harness_lib.status_word(ROOT)


def status_text():
    return harness_lib.read_text(STATUS).rstrip("\n")


def stop_blocked(why):
    """status를 BLOCKED로 바꾼다: BLOCKED, 이유(시각), 그리고 옛 파일의 2줄부터."""
    tmp = STATUS + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(f"BLOCKED\n{why} ({harness_lib.now()})\n".encode("utf-8"))
            with open(STATUS, "rb") as old: rest = old.read()      # 옛 파일을 못 읽으면 바꾸지 않는다
            f.write(rest.split(b"\n", 1)[1] if b"\n" in rest else b"")
        os.replace(tmp, STATUS)
    except OSError:
        pass
    log(f"멈춤: {why}")
    sys.exit(1)


def preflight_fail(why):
    log(f"시작 안 함(status는 그대로): {why}")
    sys.exit(2)


def git_out(*a, quiet=False):
    """git 출력(바이트). 실패하면 빈 값."""
    try:
        return subprocess.run(["git", *a], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL if quiet else None).stdout
    except OSError:
        return b""


def head():
    return git_out("rev-parse", "HEAD", quiet=True).decode("utf-8", "replace").rstrip("\n")


def last_tokens():
    """(가장 최근 ctx/*.jsonl 경로, 그 마지막 줄의 tokens 글자). 없으면 ""."""
    files = glob.glob(os.path.join(STATE, "ctx", "*.jsonl"))
    def mt(p):
        try: return os.stat(p).st_mtime_ns
        except OSError: return 0
    files.sort(key=lambda p: (-mt(p), p))
    lastf = files[0] if files else ""
    tok = ""
    if lastf:
        last = harness_lib.tail_lines(lastf, 1)
        try: d = json.loads(last[0]) if last else None
        except ValueError: d = None
        v = d.get("tokens") if isinstance(d, dict) else None
        if v is not None and v is not False:
            tok = (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)).rstrip("\n")
    return lastf, tok


def on_term(signum, frame):
    raise SystemExit(128 + signum)                  # finally에서 잠금을 지우고 끝난다


def run_session(logfile):
    """세션 하나. 출력은 모두 logfile로. 종료 코드는 셸과 같게(신호면 128+번호)."""
    prompt = harness_lib.read_text(os.path.join(ROOT, ".claude/prompts/lead.md")).rstrip("\n")
    cmd = ["claude", "-p", prompt, "--model", MODEL, "--effort", EFFORT,
           "--permission-mode", "auto", "--permission-prompts", "none",
           "--output-format", "stream-json", "--verbose"]
    with open(logfile, "wb") as f:
        try:
            p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT)
        except FileNotFoundError:
            f.write("run.py: claude: 명령을 찾을 수 없습니다\n".encode("utf-8")); return 127
        except OSError as e:
            f.write(f"run.py: claude: 실행할 수 없습니다({e.strerror})\n".encode("utf-8")); return 126
        rc = p.wait()
    return 128 - rc if rc < 0 else rc


def body():
    # ---- 사전 점검 (사람만 할 수 있는 준비) ----
    if not shutil.which("claude"):
        print("claude 명령이 없습니다", file=sys.stderr); return 2
    chk = harness_lib.run_py(ROOT, ".claude/scripts/setup.py", "--check", capture_output=False, stdout=subprocess.DEVNULL)
    if chk.returncode != 0:
        preflight_fail("harness.json이 덜 채워졌습니다(.claude/scripts/setup.py --check)")
    # 상태 파일은 setup.py가 GATE로 만든다. 없으면 설치를 덜 한 것이므로 CONTINUE로 만들어 시작하지 않는다
    if not os.path.isfile(STATUS):
        preflight_fail("상태 파일(.claude/state/status)이 없습니다. .claude/scripts/setup.py를 먼저 실행하고 대화형 세션(.claude/scripts/chat.py)에서 시작하세요")
    # 대화 창이 열려 있으면 알린다(막지는 않는다: 관문에서 승인한 창을 열어 둔 채 다시 돌리는 것이 보통이다)
    own = (harness_lib.read_text(os.path.join(STATE, "ctx/owner")).split("\n")[0]).split(None, 2)
    if len(own) >= 2:
        opid, oname = own[1], (own[2].rstrip() if len(own) > 2 else "")
        if re.fullmatch(r"[0-9]+", opid) and harness_lib.alive(opid) and harness_lib.pname(opid) == oname:
            log(f"경고: 대화형 Claude 세션(pid {opid})이 이 폴더에 열려 있습니다. run.py가 도는 동안 그 창에서는 작업하지 말고, 끝난 뒤 그 창에서 /clear 하세요")
    if not os.path.isfile(os.path.join(ROOT, ".env")):
        log("경고: .env 없음 — 앱 실행이 필요한 검수는 못 할 수 있음")
    if git_out("status", "--porcelain").strip(b"\n"):
        log("경고: 커밋 안 된 변경이 있는 상태로 시작")

    # 절전 방지 (이 스크립트가 끝나면 함께 풀림)
    if shutil.which("caffeinate"):
        try: subprocess.Popen(["caffeinate", "-dims", "-w", str(os.getpid())], stdin=subprocess.DEVNULL)
        except OSError: pass

    os.environ["HARNESS_UNATTENDED"] = "1"          # protect.py: 무인 실행 중 하네스 파일 보호

    try: max_n = int(MAX)
    except ValueError: max_n = 0
    try: retry_sleep = int(os.environ.get("RUN_RETRY_SLEEP", "300"))
    except ValueError: retry_sleep = 300
    stall = fails = 0
    for i in range(1, max_n + 1):
        w = word()
        if w != "CONTINUE":
            lines = harness_lib.read_text(STATUS).split("\n")
            log(f"멈춤: status={w} — {lines[1] if len(lines) > 1 else ''}"); return 0
        before_head, before_status = head(), status_text()
        L = os.path.join(STATE, "logs", f"session_{time.strftime('%Y%m%d-%H%M%S')}.jsonl")
        log(f"세션 {i}/{MAX} 시작 (model={MODEL} effort={EFFORT}) → {L}")
        rc = run_session(L)
        after_head, after_status = head(), status_text()
        lastf, lasttok = last_tokens()
        log(f"세션 {i} 종료 rc={rc} status={word()} 커밋={after_head[:7]} 마지막토큰={lasttok or '?'}")
        sid = (os.path.basename(lastf)[:-len(".jsonl")] if lastf else "?")[:8]
        changed = git_out("status", "--porcelain").count(b"\n")
        try:
            with open(os.path.join(STATE, "logs/ctx-events.log"), "a", encoding="utf-8") as f:
                f.write(f"{harness_lib.now()} | {sid} | {lasttok or '?'} | 세션 종료(run.py, status={word()}) | 변경 {changed}개\n")
        except OSError:
            pass
        if rc != 0:
            fails += 1
            if fails >= 3:
                stop_blocked(f"세션 비정상 종료 3회 연속 (마지막 rc={rc}, 사용량 한도·네트워크 의심). 로그: {L}")
            log(f"비정상 종료 {fails}회 — 5분 쉬고 다시 시도"); time.sleep(retry_sleep); continue
        fails = 0
        if word() == "CONTINUE":
            hc = harness_lib.run_py(ROOT, ".claude/scripts/handoff-check.py", capture_output=False,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if hc.returncode != 0:
                stop_blocked("인계 검사에 걸림: " + (hc.stdout or "").rstrip("\n").replace("\n", ";") + ";")
        if before_head == after_head and before_status == after_status:
            stall += 1
            if stall >= 2:
                stop_blocked(f"두 세션 연속 진척 없음(커밋·status 변화 없음). 마지막 로그: {L}")
        else:
            stall = 0
    log(f"최대 세션 수({MAX}) 도달")
    return 0


def main():
    harness_lib.utf8_stdio()
    os.chdir(ROOT)
    ext = harness_lib.ext(ROOT)
    if ext:                                          # 부가 기능(팀 방식 등): 쓸 수 없는 상태면 돌리지 않는다
        okay, why, _ = ext.state(ROOT, None)
        if not okay:
            print(f"시작 안 함: {why}", file=sys.stderr); return 2
    os.makedirs(os.path.join(STATE, "logs"), exist_ok=True); os.makedirs(os.path.join(STATE, "reports"), exist_ok=True)
    # ---- 잠금 ----
    try:
        op = harness_lib.take_lock(LOCK)
    except OSError:
        return 2
    if op:
        print(f"이미 run.py가 실행 중입니다(pid {op})", file=sys.stderr); return 2
    try:
        signal.signal(signal.SIGTERM, on_term)
        signal.signal(signal.SIGHUP, on_term)
        return body()
    except KeyboardInterrupt:
        return 130
    finally:
        harness_lib.release_lock(LOCK)


if __name__ == "__main__":
    sys.exit(main())
