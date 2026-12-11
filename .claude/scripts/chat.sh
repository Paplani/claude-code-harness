#!/usr/bin/env bash
# 대화형 자동 교대 실행기: 대화형 claude를 띄우고, 교대 조건이 되면 새 세션으로 바꿔 띄운다.
# 사용법: .claude/scripts/chat.sh [claude 옵션...]   (예: --model opus. 프롬프트·--continue·--resume는 받지 않음)
#   흐름: context-guard.sh가 교대 기준(ctx.conf: 작업 경계 CTX_SOFT_TOKENS·안전망 CTX_TOKENS)을 넘으면 교대 표시(.claude/state/ctx/swap-requested)를 남기고 교대 절차를 지시
#         → 세션이 인계.md를 갱신·커밋하고 응답을 끝냄 → swap-on-stop.sh(Stop 훅)가 그 claude를 끝냄
#         → 이 스크립트가 표시를 지우고 새 세션을 띄움(SessionStart 훅이 인계 파일을 넣음)
#   멈춤: 사용자가 직접 claude를 끝냄(표시 없음) / 교대가 CHAT_MAX_SWAPS(기본 10)회에 닿음
#   잠금: .claude/state/chat.lock — chat.sh가 두 개 동시에 돌지 않게 한다.
# 환경변수: CHAT_MAX_SWAPS(교대 기준은 .claude/hooks/ctx.conf에서만 바꾼다), CHAT_CLAUDE(시험용 대체 명령)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
cd "$ROOT"
CTX="$ROOT/.claude/state/ctx"; mkdir -p "$CTX" "$ROOT/.claude/state/logs"
MARK="$CTX/swap-requested"
LOG="$ROOT/.claude/state/logs/chat.log"
MAX_SWAPS="${CHAT_MAX_SWAPS:-10}"
CLAUDE_BIN="${CHAT_CLAUDE:-claude}"
RESUME_PROMPT="자동 교대(chat.sh)로 이어진 새 세션입니다. 시작 훅이 넣어 준 인계 파일의 '다음 첫 행동'부터 사용자 확인 없이 이어서 진행하세요. 단, 비교표에 '다름'이 있으면 진행하지 말고 사용자에게 알리세요. 다른 것이 '반영한 내 말'뿐이면 그 말부터 읽고 반영한 뒤 이어서 진행하세요."

log() { echo "$(date '+%F %T') | $*" >> "$LOG"; }

export HARNESS_CHAT=1                   # context-guard.sh·swap-on-stop.sh가 chat.sh 아래인지 아는 표시
export HARNESS_CHAT_PID=$$              # swap-on-stop.sh가 끝낼 claude = 이 프로세스의 자식
[[ -n "${CTX_WINDOW:-}" ]] && export CTX_WINDOW
[[ -n "${CTX_TOKENS:-}" ]] && export CTX_TOKENS

# 교대 때 "$@"가 매번 다시 들어가므로, 이전 세션을 다시 여는 옵션은 받지 않는다. 프롬프트 인수도 넘기지 않는다(옵션만).
for a in "$@"; do
  case "$a" in
    -c|--continue|-r|--resume|--resume=*|--session-id|--session-id=*|--fork-session|-p|--print)
      echo "chat.sh: '$a'는 쓸 수 없습니다(교대 때마다 다시 적용됨). 모델 등 옵션만 넘기세요." >&2; exit 2 ;;
  esac
done

# ---- 잠금: chat.sh가 두 개 동시에 돌지 않게 한다(run.sh의 run.lock과 같은 방식. 남아 있으면 그 pid가 살아 있는지 보고 지운다) ----
LOCK="$ROOT/.claude/state/chat.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  op="$(cat "$LOCK/pid" 2>/dev/null)"
  [[ -n "$op" ]] || { sleep 2; op="$(cat "$LOCK/pid" 2>/dev/null)"; }   # 다른 chat.sh가 막 만든 잠금일 수 있다
  if [[ "$op" =~ ^[0-9]+$ ]] && kill -0 "$op" 2>/dev/null; then
    echo "chat.sh: 이 폴더에서 이미 chat.sh가 실행 중입니다(pid $op). 메인 세션은 한 번에 하나만 엽니다." >&2; exit 2
  fi
  rm -rf "$LOCK"; mkdir "$LOCK" || exit 2
fi
echo $$ > "$LOCK/pid"; trap 'rm -rf "$LOCK"' EXIT

[[ -f "$MARK" ]] && { log "시작 시 남아 있던 교대 표시 삭제: $(cat "$MARK")"; rm -f "$MARK"; }

swaps=0
while :; do
  if (( swaps == 0 )); then
    log "세션 시작(첫 세션)"
    "$CLAUDE_BIN" "$@"
  else
    # 관문(GATE)·완료(DONE)·막힘(BLOCKED)이면 확인 없이 진행시키지 않는다
    st="$(head -n 1 "$ROOT/.claude/state/status" 2>/dev/null | tr -d '`*' | awk '{print $1}')"
    if [[ "$st" == "CONTINUE" ]]; then prompt="$RESUME_PROMPT"
    else prompt="자동 교대(chat.sh)로 이어진 새 세션입니다. .claude/state/status가 '${st:-없음}'이므로 작업을 진행하지 말고, 인계 파일 기준으로 현재 상태와 다음 첫 행동을 사용자에게 보고한 뒤 지시를 기다리세요."; fi
    log "세션 시작(교대 $swaps/$MAX_SWAPS, status=${st:-없음})"
    "$CLAUDE_BIN" "$@" "$prompt"
  fi
  rc=$?
  stty sane 2>/dev/null || true         # 신호로 끝난 claude가 터미널을 raw 모드로 남겼을 때 복구
  # Stop 훅이 끝낸 경우에만 표시에 stopped_at이 있다. 경고만 받고 사용자가 끝냈으면 교대하지 않는다.
  if [[ ! -f "$MARK" || -z "$(jq -r '.stopped_at // empty' "$MARK" 2>/dev/null)" ]]; then
    log "세션 종료 rc=$rc, 교대 완료 표시 없음 — 사용자가 끝낸 것으로 보고 멈춤 (남은 표시: $(cat "$MARK" 2>/dev/null || echo 없음))"
    rm -f "$MARK"
    exit "$rc"
  fi
  info="$(cat "$MARK")"; rm -f "$MARK"
  swaps=$((swaps+1))
  log "세션 종료 rc=$rc, 교대 요청($info) → 새 세션"
  if (( swaps > MAX_SWAPS )); then
    log "교대 횟수 한도($MAX_SWAPS) — 멈춤"
    echo "chat.sh: 교대 횟수 한도($MAX_SWAPS)에 닿아 멈춥니다. 다시 실행하면 이어집니다." >&2
    exit 0
  fi
  echo; echo "=== chat.sh: 컨텍스트 교대 — 인계 파일로 새 세션을 띄웁니다 ($swaps/$MAX_SWAPS) ==="; echo
  sleep 1
done
