#!/usr/bin/env bash
# Stop 훅: chat.sh 아래 대화형 세션이 교대 준비를 마치고 응답을 끝냈으면 그 claude를 끝낸다.
# chat.sh가 교대 표시를 보고 새 세션을 띄운다. chat.sh 밖(일반 대화형·run.sh)에서는 아무것도 하지 않는다.
# 끝내는 조건(모두):
#   1) HARNESS_CHAT=1, HARNESS_CHAT_PID 있음(chat.sh가 띄운 세션)
#   2) 교대 표시(.claude/state/ctx/swap-requested)가 있고 그 session_id가 이 세션
#   3) 이 세션이 시작된 뒤 인계.md가 커밋됐고(교대 표시는 그 커밋 뒤에 생기므로 표시 시각이 아니라 세션 시작 시각과 비교),
#      인계 '교대' 행이 '준비됨'이고, 인계.md에 커밋 안 한 수정이 없음. 단 swap-now.sh가 남긴 표시(kind manual)는 표시 뒤의 인계 커밋만 인정한다
#   4) 1초 기다린 뒤에도 새 사용자 입력이 없고(대기열 메시지가 처리되기 시작했으면 취소) claude가 아직 살아 있음
# 조건이 안 되면 그대로 둔다(사용자와 대화 계속). 다음 경고에서 다시 절차를 지시받는다.
# 표시의 stopped_at은 실제로 SIGTERM을 보낼 때만 적는다 → chat.sh는 stopped_at이 있을 때만 새 세션을 띄운다.
# 교대를 미루려면 표시를 지운다(rm .claude/state/ctx/swap-requested). 40만을 넘은 뒤 다음 커밋, 또는 48만을 넘은 뒤 2만마다 다시 생긴다.
# CHAT_CLAUDE 대체 명령은 claude를 exec하는 래퍼만 쓴다(끝낼 대상 = 부모가 chat.sh인 프로세스).
set -uo pipefail
[[ "${HARNESS_CHAT:-}" == "1" && "${HARNESS_CHAT_PID:-}" =~ ^[0-9]+$ ]] || exit 0
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
INPUT="$(cat)"
[[ -n "$(jq -r '.agent_id // empty' <<<"$INPUT")" ]] && exit 0
SID="$(jq -r '.session_id // empty' <<<"$INPUT")"
TP="$(jq -r '.transcript_path // empty' <<<"$INPUT")"
MARK="$ROOT/.claude/state/ctx/swap-requested"
LOG="$ROOT/.claude/state/logs/chat.log"
[[ -n "$SID" && -f "$MARK" ]] || exit 0
[[ "$(jq -r '.session_id // empty' "$MARK" 2>/dev/null)" == "$SID" ]] || exit 0
H=".claude/handoff/인계.md"
ST="$(cat "$ROOT/.claude/state/ctx/$SID.start" 2>/dev/null)"; [[ "$ST" =~ ^[0-9]+$ ]] || ST="$(jq -r '.epoch // 0' "$MARK" 2>/dev/null)"
OLD=0
CT="$(git -C "$ROOT" log -1 --format=%ct -- "$H" 2>/dev/null)"
if [[ "$(jq -r '.kind // empty' "$MARK" 2>/dev/null)" == "manual" ]]; then   # swap-now.sh: 표시를 남긴 뒤 인계를 커밋해야 한다
  EP="$(jq -r '.epoch // 0' "$MARK" 2>/dev/null)"; [[ "$EP" =~ ^[0-9]+$ ]] && (( EP > ST )) && ST="$EP"
  MH="$(jq -r '.head // empty' "$MARK" 2>/dev/null)"; LC="$(git -C "$ROOT" log -1 --format=%H -- "$H" 2>/dev/null)"
  [[ -n "$MH" && -n "$LC" ]] && git -C "$ROOT" merge-base --is-ancestor "$LC" "$MH" 2>/dev/null && OLD=1   # 표시할 때 이미 있던 인계 커밋(같은 초여도)
fi
READY="$(sed -n 's/^|[[:space:]]*교대[[:space:]]*|[[:space:]]*\(준비됨\).*/\1/p' "$ROOT/$H" 2>/dev/null | head -n 1)"
if [[ ! "$CT" =~ ^[0-9]+$ ]] || (( CT < ST || OLD )) || [[ "$READY" != "준비됨" ]] || [[ -n "$(git -C "$ROOT" status --porcelain -- "$H" 2>/dev/null)" ]]; then
  jq -n '{systemMessage:"교대 대기: 하던 단계를 끝내고 .claude/scripts/handoff-commit.sh --swap \"메시지\"로 인계를 커밋하면, 응답이 끝날 때 새 세션으로 바꿉니다. 미루려면 .claude/state/ctx/swap-requested를 지우세요."}'
  exit 0
fi

# 인계 검사: 걸리면 교대하지 않고 인계부터 고치게 한다. 이미 한 번 막았으면(stop_hook_active) 반복하지 않고 알리기만 한다.
if ! WHY="$("$ROOT/.claude/scripts/handoff-check.sh" 2>&1)"; then
  echo "$(date '+%F %T') | Stop 훅: 인계 검사에 걸려 교대 안 함(session $SID): $(tr '\n' ';' <<<"$WHY")" >> "$LOG"
  if [[ "$(jq -r '.stop_hook_active // false' <<<"$INPUT")" == "true" ]]; then
    jq -n --arg m "교대 대기: 인계 검사에 걸렸습니다. $WHY" '{systemMessage:$m}'
  else
    jq -n --arg r "인계 검사에 걸려 교대하지 않았습니다. 아래를 고치고 인계.md를 다시 커밋한 뒤 응답을 끝내세요.
$WHY" '{decision:"block",reason:$r}'
  fi
  exit 0
fi

# 이 훅의 조상 중 부모가 chat.sh인 프로세스 = 끝낼 claude
p=$$; target=""
for _ in $(seq 1 15); do
  pp="$(ps -o ppid= -p "$p" 2>/dev/null | tr -d ' ')"
  [[ "$pp" =~ ^[0-9]+$ ]] && (( pp > 1 )) || break
  if [[ "$pp" == "$HARNESS_CHAT_PID" ]]; then target="$p"; break; fi
  p="$pp"
done
if [[ -z "$target" ]]; then
  echo "$(date '+%F %T') | Stop 훅: 끝낼 claude를 찾지 못함(session $SID)" >> "$LOG"
  jq -n '{systemMessage:"자동 교대 실패: 끝낼 claude 프로세스를 찾지 못했습니다. /exit 한 뒤 chat.sh가 멈추면 다시 실행하세요."}'
  exit 0
fi

# 훅이 끝난 뒤 처리(훅 실행 중에 부모를 죽이지 않도록 1초 뒤). 그사이 새 사용자 입력이 대화 기록에 생기면 취소.
LINES="$(wc -l < "$TP" 2>/dev/null | tr -d ' ')"; [[ "$LINES" =~ ^[0-9]+$ ]] || LINES=0
(
  sleep 1
  if [[ -f "$TP" ]] && tail -n +"$((LINES + 1))" "$TP" 2>/dev/null | jq -e -s 'any(.[]; .type=="user")' >/dev/null 2>&1; then
    echo "$(date '+%F %T') | Stop 훅: 새 사용자 입력이 있어 교대 취소(session $SID)" >> "$LOG"; exit 0
  fi
  kill -0 "$target" 2>/dev/null || { echo "$(date '+%F %T') | Stop 훅: claude가 이미 끝나 있어 교대하지 않음(session $SID)" >> "$LOG"; exit 0; }
  jq -c --arg t "$(date '+%Y-%m-%dT%H:%M:%S%z')" '. + {stopped_at:$t}' "$MARK" > "$MARK.tmp" 2>/dev/null && [[ -f "$MARK" ]] && mv "$MARK.tmp" "$MARK" || { rm -f "$MARK.tmp"; echo "$(date '+%F %T') | Stop 훅: 교대 표시가 없어져 교대 취소(session $SID)" >> "$LOG"; exit 0; }
  kill -TERM "$target" 2>/dev/null
) </dev/null >/dev/null 2>&1 &
disown 2>/dev/null || true
jq -n '{systemMessage:"교대 준비 완료 — 1초 뒤 이 세션을 닫고 chat.sh가 새 세션을 띄웁니다(그사이 입력하면 취소)."}'
exit 0
