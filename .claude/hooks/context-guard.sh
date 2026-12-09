#!/usr/bin/env bash
# PostToolUse 훅: 도구를 쓸 때마다 컨텍스트 크기를 재고, 기준(.claude/hooks/ctx.conf)을 넘으면 알린다.
#   첫 기준(CTX_SOFT_TOKENS): 커밋이 없어도 한 번, 그 뒤 CTX_STEP_TOKENS만큼 늘 때마다 "인계부터 고치라"고 알린다. 세션은 닫지 않는다.
#   첫 기준을 넘은 뒤 커밋(git commit·handoff-commit.sh): 단계가 끝났으면 교대하라고 알린다. 방금 handoff-commit.sh --swap으로
#     인계를 커밋하고 검사를 통과했으면(ctx/handoff-ok = HEAD, 교대 행 준비됨) 긴 절차 대신 한 줄만 낸다.
#   안전망(CTX_TOKENS): 하던 작은 일까지만 하고 교대. 2만 늘 때마다 다시.
#   서브에이전트: CTX_AGENT_TOKENS를 넘으면 하던 파일까지만. 2만 늘 때마다 다시.
#   메인이 Chrome 도구를 20번 쓰면 에이전트에게 맡기라고 알린다(그 뒤 60번마다).
#   연달아 세 번 못 재면 사용자에게 한 번 알린다. 압축되면 session-start.sh가 알림 기록을 지운다.
# 기록: .claude/state/ctx/<세션>.jsonl(추이) · <세션>.json(마지막) · transcripts(토큰 합계용 경로) · .claude/state/logs/ctx-events.log
# 크기 = 대화 기록(transcript)의 마지막 응답 usage 합계(input + cache_read + cache_creation). 공식 문서에 없는 형식이다.
# chat.sh 아래(HARNESS_CHAT=1)면 교대 표시 .claude/state/ctx/swap-requested를 남긴다 → swap-on-stop.sh가 처리.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
INPUT="$(cat)"
AGENT="$(jq -r '.agent_id // empty' <<<"$INPUT")"
SID="$(jq -r '.session_id // empty' <<<"$INPUT")"
TP="$(jq -r '.transcript_path // empty' <<<"$INPUT")"
TOOL="$(jq -r '.tool_name // empty' <<<"$INPUT")"
CMD="$(jq -r '.tool_input.command // empty' <<<"$INPUT")"
[[ "$SID" =~ ^[A-Za-z0-9_-]+$ ]] || exit 0
STATE="$ROOT/.claude/state/ctx"; mkdir -p "$STATE" "$ROOT/.claude/state/logs"
missed() {  # 메인의 토큰을 못 쟀다. 연달아 세 번째에 한 번만 사용자에게 알린다.
  local n; n="$(cat "$STATE/$SID.miss" 2>/dev/null)"; [[ "$n" =~ ^[0-9]+$ ]] || n=0
  n=$((n+1)); echo "$n" > "$STATE/$SID.miss"
  (( n == 3 )) && jq -n '{systemMessage:"컨텍스트 크기를 세 번 연달아 재지 못했습니다. 교대 알림이 안 나올 수 있으니 /context로 직접 확인해 주세요."}'
  exit 0
}
if [[ -z "$TP" || ! -f "$TP" ]]; then [[ -n "$AGENT" ]] && exit 0; missed; fi
grep -qxF -- "$TP" "$STATE/transcripts" 2>/dev/null || echo "$TP" >> "$STATE/transcripts"

CONF="$ROOT/.claude/hooks/ctx.conf"
conf_num() { sed -n "s/^$1=\([0-9]*\)[[:space:]]*\$/\1/p" "$CONF" 2>/dev/null | tail -n 1; }
if [[ -f "$CONF" ]]; then
  v="$(conf_num CTX_TOKENS)";      [[ "$v" =~ ^[1-9][0-9]*$ ]] && CTX_TOKENS="$v"
  v="$(conf_num CTX_SOFT_TOKENS)"; [[ "$v" =~ ^[1-9][0-9]*$ ]] && CTX_SOFT_TOKENS="$v"
  v="$(conf_num CTX_STEP_TOKENS)"; [[ "$v" =~ ^[1-9][0-9]*$ ]] && CTX_STEP_TOKENS="$v"
  v="$(conf_num CTX_AGENT_TOKENS)"; [[ "$v" =~ ^[1-9][0-9]*$ ]] && CTX_AGENT_TOKENS="$v"
fi
SOFT="${CTX_SOFT_TOKENS:-400000}"; HARD="${CTX_TOKENS:-480000}"; GAP="${CTX_STEP_TOKENS:-50000}"

if [[ -n "$AGENT" ]]; then
  [[ "$AGENT" =~ ^[A-Za-z0-9_-]+$ ]] || exit 0
  ATP="${TP%.jsonl}/subagents/agent-$AGENT.jsonl"
  [[ -f "$ATP" ]] || exit 0
  ATOK="$(tail -n 200 "$ATP" 2>/dev/null \
    | jq -r 'select(.type=="assistant" and .message.usage != null)
             | .message.usage | ((.input_tokens//0)+(.cache_read_input_tokens//0)+(.cache_creation_input_tokens//0))' 2>/dev/null | tail -n 1)"
  [[ "$ATOK" =~ ^[0-9]+$ ]] || exit 0
  ALIM="${CTX_AGENT_TOKENS:-200000}"; AT="$(jq -r '.agent_type // "?"' <<<"$INPUT")"
  AMODEL="$(tail -n 200 "$ATP" 2>/dev/null | jq -r 'select(.type=="assistant" and .message.model != null) | .message.model' 2>/dev/null | tail -n 1)"
  AEFFORT="$(tail -n 200 "$ATP" 2>/dev/null | jq -r 'select(.type=="assistant") | (.effort // .message.effort // empty)' 2>/dev/null | tail -n 1)"
  [[ -n "$AEFFORT" ]] || AEFFORT="${CLAUDE_CODE_EFFORT_LEVEL:-${RUN_EFFORT:-}}"
  # 대시보드용 현재 작업 요약(파일명 또는 명령 첫 낱말만, .env·비밀 패턴은 비움)
  ATARGET="$(jq -r '(.tool_input.file_path // .tool_input.path // .tool_input.pattern // empty)' <<<"$INPUT")"
  if [[ -n "$ATARGET" ]]; then
    ATARGET="$(basename -- "$ATARGET" 2>/dev/null || echo "")"
    [[ "$ATARGET" == .env* || "$ATARGET" == *secret* || "$ATARGET" == *key* ]] && ATARGET=""
  elif [[ "$TOOL" == "Bash" && -n "$CMD" ]]; then
    ATARGET="$(awk '{print $1}' <<<"$CMD" | xargs basename 2>/dev/null || echo "")"
  fi
  AD="$ROOT/.claude/state/ctx/agents"; mkdir -p "$AD" "$ROOT/.claude/state/logs"
  jq -nc --arg agent "$AGENT" --arg type "$AT" --arg session "$SID" --argjson tokens "$ATOK" \
    --arg at "$(date '+%Y-%m-%dT%H:%M:%S%z')" --arg model "${AMODEL:-}" --arg effort "${AEFFORT:-}" \
    --arg tool "${TOOL:-}" --arg target "${ATARGET:-}" \
    '{agent:$agent,type:$type,session:$session,tokens:$tokens,at:$at}
     + (if $model != "" then {model:$model} else {} end)
     + (if $effort != "" then {effort:$effort} else {} end)
     + (if $tool != "" then {tool:$tool} else {} end)
     + (if $target != "" then {target:$target} else {} end)' \
    > "$AD/$AGENT.json"
  (( ATOK >= ALIM )) || exit 0
  STEP=$(( (ATOK - ALIM) / 20000 )); LAST="$(cat "$AD/$AGENT.warned" 2>/dev/null || echo -1)"
  (( STEP > LAST )) || exit 0
  echo "$STEP" > "$AD/$AGENT.warned"
  echo "$(date '+%F %T') | ${SID:0:8} | ${ATOK} | 에이전트 기준 넘음($AT ${AGENT:0:8}, 기준 ${ALIM})" >> "$ROOT/.claude/state/logs/ctx-events.log"
  jq -n --arg m "[에이전트 컨텍스트 ${ATOK} 토큰, 기준 ${ALIM}] 지금 하던 파일까지만 끝내고 새 일은 시작하지 마세요. 보고서에 끝낸 것과 '남은 일'을 적고, 한 줄 판정은 'FAIL — 남은 일 있음 — 질문 n건 — 보고서 경로'로 돌려주세요. 남은 일은 메인이 새 에이전트에게 맡깁니다." \
    '{hookSpecificOutput:{hookEventName:"PostToolUse",additionalContext:$m}}'
  exit 0
fi

TOKENS="$(tail -n 400 "$TP" 2>/dev/null \
  | jq -r 'select(.type=="assistant" and .isSidechain != true and .message.usage != null)
           | .message.usage | ((.input_tokens//0)+(.cache_read_input_tokens//0)+(.cache_creation_input_tokens//0))' 2>/dev/null \
  | tail -n 1)"
[[ "$TOKENS" =~ ^[0-9]+$ ]] || missed
rm -f "$STATE/$SID.miss"

# 방금 커밋했는가: Bash의 git commit이나 handoff-commit.sh이고 HEAD가 2분 안에 만들어졌으면 작업 경계로 본다
COMMIT=0
if [[ "$TOOL" == "Bash" ]] && [[ "$CMD" =~ git([[:space:]]+-C[[:space:]]+[^[:space:]]+)?[[:space:]]+commit || "$CMD" =~ handoff-commit\.sh ]]; then
  CT="$(git -C "$ROOT" log -1 --format=%ct 2>/dev/null)"
  [[ "$CT" =~ ^[0-9]+$ ]] && (( $(date +%s) - CT <= 120 )) && COMMIT=1
fi

NOW="$(date '+%Y-%m-%dT%H:%M:%S%z')"
MMODEL="$(tail -n 400 "$TP" 2>/dev/null | jq -r 'select(.type=="assistant" and .isSidechain != true and .message.model != null) | .message.model' 2>/dev/null | tail -n 1)"
MEFFORT="$(tail -n 400 "$TP" 2>/dev/null | jq -r 'select(.type=="assistant" and .isSidechain != true) | (.effort // .message.effort // empty)' 2>/dev/null | tail -n 1)"
[[ -n "$MEFFORT" ]] || MEFFORT="${CLAUDE_CODE_EFFORT_LEVEL:-${RUN_EFFORT:-}}"
jq -nc --arg session_id "$SID" --argjson tokens "$TOKENS" --arg at "$NOW" \
  --arg model "${MMODEL:-}" --arg effort "${MEFFORT:-}" \
  '{session_id:$session_id,tokens:$tokens,at:$at} + (if $model != "" then {model:$model} else {} end) + (if $effort != "" then {effort:$effort} else {} end)' \
  > "$STATE/$SID.json"
printf '{"at":"%s","tokens":%s,"tool":"%s","commit":%s}\n' "$NOW" "$TOKENS" "$TOOL" "$COMMIT" >> "$STATE/$SID.jsonl"
EVENTS="$ROOT/.claude/state/logs/ctx-events.log"
event() {  # 시각 | 세션 | 토큰 | 사건 | 작업 트리 변경 수(0이면 커밋된 상태)
  local dirty; dirty="$(git -C "$ROOT" status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
  echo "$(date '+%F %T') | ${SID:0:8} | ${TOKENS} | $1 | 변경 ${dirty}개" >> "$EVENTS"
}

rise() {  # $1 = 기록 파일, $2 = 지금 단계. 전에 알린 단계보다 높으면 기록하고 참
  local last; last="$(cat "$1" 2>/dev/null)"; [[ "$last" =~ ^[0-9]+$ ]] || last=-1
  (( $2 > last )) && echo "$2" > "$1"
}
KIND=""
if (( TOKENS >= HARD )); then
  rise "$STATE/$SID.hard" $(( (TOKENS - HARD) / 20000 )) && KIND="hard"
elif (( TOKENS >= SOFT )); then
  if (( COMMIT == 1 )); then KIND="edge"; rise "$STATE/$SID.soft" $(( (TOKENS - SOFT) / GAP ))
  elif rise "$STATE/$SID.soft" $(( (TOKENS - SOFT) / GAP )); then KIND="early"; fi
fi
if [[ "$TOOL" == mcp__claude-in-chrome__* ]]; then  # 화면 그림이 메인을 가장 빨리 채운다
  n="$(cat "$STATE/$SID.chrome" 2>/dev/null)"; [[ "$n" =~ ^[0-9]+$ ]] || n=0
  n=$((n+1)); echo "$n" > "$STATE/$SID.chrome"
  if [[ -z "$KIND" ]] && (( n == 20 || n % 60 == 0 )); then
    jq -n --arg m "[이 세션의 Chrome 도구 ${n}번, 컨텍스트 ${TOKENS} 토큰] 화면 그림이 이 세션을 빨리 채웁니다. 남은 Chrome 작업은 작은 덩어리로 나눠 에이전트 하나(general-purpose)에게 맡기고, 결과는 .claude/state/reports/에 쓰게 한 뒤 결론만 받으세요. 캡처보다 글로 읽게 하세요(get_page_text, read_page). 로그인과 비밀번호 입력은 맡기지 않습니다. 맡길 수 없는 작업이면 이어서 하되 캡처를 줄이세요." \
      '{hookSpecificOutput:{hookEventName:"PostToolUse",additionalContext:$m}}'
    exit 0
  fi
fi
[[ -z "$KIND" ]] && exit 0
case "$KIND" in
  hard) event "안전망 교대 알림(기준 ${HARD})" ;;
  edge) event "커밋 뒤 교대 알림(기준 ${SOFT})" ;;
  early) event "인계 먼저 고치기 알림(기준 ${SOFT})" ;;
esac

if [[ "$KIND" == "early" ]]; then
  jq -n --arg m "[컨텍스트 ${TOKENS} 토큰, 기준 ${SOFT}] 압축에 대비해 지금 인계부터 고치세요.
1. 정한 것과 이유를 .claude/state/decisions.md 맨 아래에 더하고, .claude/handoff/인계.md를 지금 상태로 고친 뒤 .claude/scripts/handoff-commit.sh \"메시지\"로 커밋합니다('교대' 행은 '진행 중'). 세션은 아직 닫지 않습니다.
2. 하던 단계를 이어서 끝냅니다. 새 단계는 시작하지 않습니다.
3. 단계가 끝나면 인계를 다시 고치고 handoff-commit.sh --swap \"메시지\"로 커밋해 교대합니다." \
    '{hookSpecificOutput:{hookEventName:"PostToolUse",additionalContext:$m}}'
  exit 0
fi

# 방금 handoff-commit.sh --swap이 인계를 커밋하고 검사를 통과했으면 긴 절차를 다시 내지 않는다
if [[ "$KIND" == "edge" && -n "$(cat "$STATE/handoff-ok" 2>/dev/null)" && "$(cat "$STATE/handoff-ok" 2>/dev/null)" == "$(git -C "$ROOT" rev-parse -q --verify HEAD 2>/dev/null)" ]] \
   && grep -qE '^\|[[:space:]]*교대[[:space:]]*\|[[:space:]]*준비됨' "$ROOT/.claude/handoff/인계.md" 2>/dev/null; then
  if [[ "${HARNESS_CHAT:-}" == "1" ]]; then
    SWAP="$STATE/swap-requested"
    [[ "$(jq -r '.session_id // empty' "$SWAP" 2>/dev/null)" == "$SID" ]] || printf '{"session_id":"%s","epoch":%s,"kind":"edge","at":"%s"}\n' "$SID" "$(date +%s)" "$NOW" > "$SWAP"
    M="[교대 — 컨텍스트 ${TOKENS} 토큰] 인계가 커밋되고 검사를 통과했습니다. 이 세션이 띄운 백그라운드 서버·작업을 끝냈으면 사용자에게 한 줄로 알리고 응답을 끝내세요. Stop 훅이 이 세션을 닫고 chat.sh가 새 세션을 띄웁니다. 질문으로 끝내지 마세요."
  elif [[ "${HARNESS_UNATTENDED:-}" == "1" ]]; then
    M="[교대 — 컨텍스트 ${TOKENS} 토큰] 인계가 커밋되고 검사를 통과했습니다. status 첫 줄이 맞는지 보고 응답을 끝내세요. 실행기가 새 세션을 띄웁니다."
  else
    M="[교대 — 컨텍스트 ${TOKENS} 토큰] 인계가 커밋되고 검사를 통과했습니다. 사용자에게 '/clear 하면 인계 파일로 이어집니다'라고 알리세요."
  fi
  jq -n --arg m "$M" '{hookSpecificOutput:{hookEventName:"PostToolUse",additionalContext:$m}}'
  exit 0
fi

# chat.sh 아래면 교대 표시를 남긴다. 같은 세션의 표시가 있으면 그대로 둔다. 실제로 닫는 것은 인계 '교대' 행이 '준비됨'일 때뿐이다.
SWAP="$STATE/swap-requested"
if [[ "${HARNESS_CHAT:-}" == "1" ]] && [[ "$(jq -r '.session_id // empty' "$SWAP" 2>/dev/null)" != "$SID" ]]; then
  printf '{"session_id":"%s","epoch":%s,"kind":"%s","at":"%s"}\n' "$SID" "$(date +%s)" "$KIND" "$NOW" > "$SWAP"
fi
if [[ "${HARNESS_CHAT:-}" == "1" ]]; then
  STEP6="6. 이 세션은 chat.sh(대화형 자동 교대) 아래에서 돌고 있습니다. 커밋 전에 이 세션이 띄운 백그라운드 서버·작업(앱 서버, 백그라운드 검토 등)을 끝내거나 결과를 인계.md에 적으세요(세션이 닫힘).
   1~5를 끝냈으면 사용자에게 한 줄로 알리고 응답을 끝내세요. 응답이 끝나면 Stop 훅이 이 세션을 닫고 chat.sh가 새 세션을 띄웁니다(5가 통과해야 함). 질문으로 응답을 끝내지 마세요.
   사용자가 교대를 미루라고 하면 .claude/state/ctx/swap-requested를 지우세요."
else
  STEP6="6. 무인 실행(run.sh) 중이면 여기서 응답을 끝내세요. 실행기가 새 세션을 띄웁니다.
   사용자와 대화 중이면 사용자에게 '/clear 하면 인계 파일로 이어집니다'라고 알리세요."
fi
STEPS="2. 정한 것과 이유, 지킬 조건, 실패한 방법, 끝난 질문은 .claude/state/decisions.md 맨 아래에 '| 날짜 | [정함|조건|실패|끝남|취소][주제] 내용 | 이유와 근거 |'로 더하세요(있던 줄은 지우거나 고치지 않음. 앞 줄을 거두면 [끝남]이나 [취소] 줄에 (거둠 L줄번호). 조건과 실패는 그 뒤에 사용자가 한 말의 인용이 있어야 거둘 수 있고, 자리를 줄이려고 지우거나 합치지 않음. 사용자가 정한 것은 (사용자지시 37줄 \"그 줄의 말 일부\")). 다시 쓸 스크립트와 결과는 tools/나 docs/로 옮기세요(임시 폴더는 사라짐).
3. .claude/state/status 첫 줄을 CONTINUE로 쓰세요(관문이면 GATE, 전부 끝났으면 DONE). status는 Git 추적 대상이 아닙니다.
4. .claude/handoff/인계.md와 사용자지시.md를 다시 읽은 뒤, 인계.md를 양식(.claude/handoff/_양식.md)대로 덮어쓰세요. 사용자의 말은 사용자지시.md의 글자 그대로만 옮기고, 반영한 줄 번호를 첫 표에 적으세요. 다음 첫 행동은 파일·명령 수준으로, 파일은 저장소 기준 경로로(만들 파일은 뒤에 (새 파일)). 3절은 '- 일 이름 | 상태 | 남은 것 | 파일', 8절은 '- 대상 | 통과·실패·미검증 | 남은 문제'로 한 줄에 하나씩 적으세요. 작성·Git·교대 행과 9절은 다음 스크립트가 채웁니다.
5. .claude/scripts/handoff-commit.sh --swap \"메시지\"로 커밋하세요(채우기 → 검사 → git add -A·커밋 → 다시 검사). 검사에 걸리면 커밋하지 않으니 고치고 다시 실행하세요. 메시지는 한국어로.
$STEP6"

if [[ "$KIND" == "hard" ]]; then
  MSG="[컨텍스트 안전망 — ${TOKENS} 토큰, 기준 ${HARD}] 세션 교대 절차를 시작하세요.
1. 지금 하던 작업 단위(파일 하나·서브에이전트 하나)까지만 끝내고 새 작업은 시작하지 마세요.
$STEPS"
else
  MSG="[작업 경계 교대 — 방금 커밋했고 컨텍스트 ${TOKENS} 토큰(기준 ${SOFT} 이상)]
1. 이 커밋이 단계(또는 문서 하나·관문 준비)를 끝낸 커밋이면 지금 교대하세요(아래 2~6). 단계 중간 커밋이면 그 단계를 끝내고 커밋한 직후 교대하세요. 새 단계는 시작하지 마세요.
   이미 handoff-commit.sh --swap으로 인계를 커밋했으면 이 알림은 무시하고 6으로 가세요.
$STEPS"
fi
jq -n --arg m "$MSG" '{hookSpecificOutput:{hookEventName:"PostToolUse",additionalContext:$m}}'
exit 0
