#!/usr/bin/env python3
"""대화형 자동 교대 실행기: 대화형 claude를 띄우고, 교대 조건이 되면 새 세션으로 바꿔 띄운다.
사용법: .claude/scripts/chat.py [claude 옵션...]   (예: --model opus. 프롬프트·--continue·--resume는 받지 않음)
  흐름: context-guard.py가 교대 기준(ctx.conf: 작업 경계 CTX_SOFT_TOKENS·안전망 CTX_TOKENS)을 넘으면 교대 표시(.claude/state/ctx/swap-requested)를 남기고 교대 절차를 지시
        → 세션이 인계.md를 갱신·커밋하고 응답을 끝냄 → swap-on-stop.py(Stop 훅)가 그 claude를 끝냄
        → 이 스크립트가 표시를 지우고 새 세션을 띄움(SessionStart 훅이 인계 파일을 넣음)
  멈춤: 사용자가 직접 claude를 끝냄(표시 없음) / 교대가 CHAT_MAX_SWAPS(기본 10)회에 닿음
  잠금: .claude/state/chat.lock — chat.py가 두 개 동시에 돌지 않게 한다.
환경변수: CHAT_MAX_SWAPS(교대 기준은 .claude/hooks/ctx.conf에서만 바꾼다), CHAT_CLAUDE(시험용 대체 명령)
"""
import json, os, signal, subprocess, sys, time

sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

CTX = os.path.join(ROOT, ".claude/state/ctx")
MARK = os.path.join(CTX, "swap-requested")
LOG = os.path.join(ROOT, ".claude/state/logs/chat.log")
LOCK = os.path.join(ROOT, ".claude/state/chat.lock")
MAX_SWAPS = os.environ.get("CHAT_MAX_SWAPS") or "10"
CLAUDE_BIN = os.environ.get("CHAT_CLAUDE") or "claude"
RESUME_PROMPT = "자동 교대(chat.py)로 이어진 새 세션입니다. 시작 훅이 넣어 준 인계 파일의 '다음 첫 행동'부터 사용자 확인 없이 이어서 진행하세요. 단, 비교표에 '다름'이 있으면 진행하지 말고 사용자에게 알리세요. 다른 것이 '반영한 내 말'뿐이면 그 말부터 읽고 반영한 뒤 이어서 진행하세요."
# 교대 때 옵션이 매번 다시 들어가므로, 이전 세션을 다시 여는 옵션은 받지 않는다. 프롬프트 인수도 넘기지 않는다(옵션만).
REJECT = ("-c", "--continue", "-r", "--resume", "--session-id", "--fork-session", "-p", "--print")

child_running = False


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f: f.write(f"{harness_lib.now()} | {msg}\n")
    except OSError:
        pass


def on_int(signum, frame):
    """Ctrl-C는 claude가 받는다. claude가 떠 있는 동안 이 실행기는 죽지 않는다(세션 사이에서는 끝낸다)."""
    if not child_running:
        raise SystemExit(130)


def on_term(signum, frame):
    raise SystemExit(128 + signum)                  # finally에서 잠금을 지우고 끝난다


def mark_text(missing=""):
    """교대 표시 파일의 글(끝 줄바꿈은 뗀다). 못 읽으면 missing."""
    try:
        with open(MARK, encoding="utf-8", errors="replace") as f: return f.read().rstrip("\n")
    except OSError:
        return missing


def stopped_at():
    """표시의 stopped_at(없거나 null·false·빈 글이면 ""). Stop 훅이 끝낸 경우에만 있다."""
    d = harness_lib.read_json(MARK)
    v = d.get("stopped_at") if isinstance(d, dict) else None
    if v is None or v is False:
        return ""
    return (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)).rstrip("\n")


def rm_mark():
    try: os.remove(MARK)
    except OSError: pass


def run_claude(args):
    """claude를 이 프로세스의 직접 자식으로 띄운다(터미널 그대로). 종료 코드는 셸과 같게(신호면 128+번호)."""
    global child_running
    sys.stdout.flush(); sys.stderr.flush()
    child_running = True
    try:
        try:
            p = subprocess.Popen([CLAUDE_BIN, *args])
        except FileNotFoundError:
            print(f"chat.py: {CLAUDE_BIN}: 명령을 찾을 수 없습니다", file=sys.stderr); return 127
        except OSError as e:
            print(f"chat.py: {CLAUDE_BIN}: 실행할 수 없습니다({e.strerror})", file=sys.stderr); return 126
        rc = p.wait()
    finally:
        child_running = False
    return 128 - rc if rc < 0 else rc


def loop(args):
    try: max_swaps = int(MAX_SWAPS)
    except ValueError: max_swaps = 0
    swaps = 0
    while True:
        if swaps == 0:
            log("세션 시작(첫 세션)")
            rc = run_claude(args)
        else:
            # 관문(GATE)·완료(DONE)·막힘(BLOCKED)이면 확인 없이 진행시키지 않는다
            st = harness_lib.status_word(ROOT)
            if st == "CONTINUE":
                prompt = RESUME_PROMPT
            else:
                prompt = f"자동 교대(chat.py)로 이어진 새 세션입니다. .claude/state/status가 '{st or '없음'}'이므로 작업을 진행하지 말고, 인계 파일 기준으로 현재 상태와 다음 첫 행동을 사용자에게 보고한 뒤 지시를 기다리세요."
            log(f"세션 시작(교대 {swaps}/{MAX_SWAPS}, status={st or '없음'})")
            rc = run_claude([*args, prompt])
        try: subprocess.call(["stty", "sane"], stderr=subprocess.DEVNULL)   # 신호로 끝난 claude가 터미널을 raw 모드로 남겼을 때 복구
        except OSError: pass
        # Stop 훅이 끝낸 경우에만 표시에 stopped_at이 있다. 경고만 받고 사용자가 끝냈으면 교대하지 않는다.
        if not os.path.isfile(MARK) or not stopped_at():
            log(f"세션 종료 rc={rc}, 교대 완료 표시 없음 — 사용자가 끝낸 것으로 보고 멈춤 (남은 표시: {mark_text('없음')})")
            rm_mark()
            return rc
        info = mark_text(); rm_mark()
        swaps += 1
        log(f"세션 종료 rc={rc}, 교대 요청({info}) → 새 세션")
        if swaps > max_swaps:
            log(f"교대 횟수 한도({MAX_SWAPS}) — 멈춤")
            print(f"chat.py: 교대 횟수 한도({MAX_SWAPS})에 닿아 멈춥니다. 다시 실행하면 이어집니다.", file=sys.stderr)
            return 0
        print(f"\n=== chat.py: 컨텍스트 교대 — 인계 파일로 새 세션을 띄웁니다 ({swaps}/{MAX_SWAPS}) ===\n", flush=True)
        time.sleep(1)


def main():
    harness_lib.utf8_stdio()
    args = sys.argv[1:]
    os.chdir(ROOT)
    ext = harness_lib.ext(ROOT)
    if ext:                                          # 부가 기능(팀 방식 등): 쓸 수 없는 상태면 돌리지 않는다
        okay, why, _ = ext.state(ROOT, None)
        if not okay:
            print(f"시작 안 함: {why}", file=sys.stderr); return 2
    os.makedirs(CTX, exist_ok=True); os.makedirs(os.path.dirname(LOG), exist_ok=True)
    os.environ["HARNESS_CHAT"] = "1"                    # context-guard.py·swap-on-stop.py가 chat.py 아래인지 아는 표시
    os.environ["HARNESS_CHAT_PID"] = str(os.getpid())   # swap-on-stop.py가 끝낼 claude = 이 프로세스의 자식

    for a in args:
        if a in REJECT or a.startswith("--resume=") or a.startswith("--session-id="):
            print(f"chat.py: '{a}'는 쓸 수 없습니다(교대 때마다 다시 적용됨). 모델 등 옵션만 넘기세요.", file=sys.stderr)
            return 2

    # ---- 잠금: chat.py가 두 개 동시에 돌지 않게 한다(run.py의 run.lock과 같은 방식. 남아 있으면 그 pid가 살아 있는지 보고 지운다) ----
    try:
        op = harness_lib.take_lock(LOCK)
    except OSError:
        return 2
    if op:
        print(f"chat.py: 이 폴더에서 이미 chat.py가 실행 중입니다(pid {op}). 메인 세션은 한 번에 하나만 엽니다.", file=sys.stderr)
        return 2
    try:
        signal.signal(signal.SIGINT, on_int)
        signal.signal(signal.SIGTERM, on_term)
        signal.signal(signal.SIGHUP, on_term)
        if os.path.isfile(MARK):
            log(f"시작 시 남아 있던 교대 표시 삭제: {mark_text()}"); rm_mark()
        return loop(args)
    finally:
        harness_lib.release_lock(LOCK)


if __name__ == "__main__":
    sys.exit(main())
