#!/usr/bin/env bash
# SessionStart 훅 (startup · clear · compact · resume): 인계와 실행 상태를 넣고, 인계와 실제를 비교한 표를 보여 준다.
#   startup·clear : 이 세션의 시작 커밋과 시각을 적는다(고친 파일을 뽑는 기준). compact·resume은 바꾸지 않는다.
#                   앞 세션의 시작 커밋은 prev-start에 남긴다("대조할 것"을 뽑는 기준). 그사이 커밋이 없었으면 바꾸지 않는다.
#   compact       : 교대 알림 기록을 지우고, 인계가 옛것일 수 있다고 알린다.
# 보여 줄 글은 records.sh가 9,000자 아래로 만든다(훅이 넣는 글이 10,000자를 넘으면 앞 2,000자만 보인다). 이것이 시작글 1/3이고, 조건과 실패(2/3, 3/3)는 session-conds.sh가 보여 준다.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
IN="$(cat)"
SRC="$(jq -r '.source // "startup"' 2>/dev/null <<<"$IN")"
SID="$(jq -r '.session_id // empty' 2>/dev/null <<<"$IN")"; [[ "$SID" =~ ^[A-Za-z0-9_-]+$ ]] || SID=""
H="$ROOT/.claude/handoff/인계.md"; U="$ROOT/.claude/handoff/사용자지시.md"
C="$ROOT/.claude/state/ctx"
mkdir -p "$C"
if [[ "$SRC" == "startup" || "$SRC" == "clear" || ! -s "$C/start-commit" ]]; then
  OLD="$(cat "$C/start-commit" 2>/dev/null)"
  [[ "$OLD" =~ ^[0-9a-f]{40}$ && "$OLD" != "$(git -C "$ROOT" rev-parse -q --verify HEAD 2>/dev/null)" ]] && printf '%s\n' "$OLD" > "$C/prev-start"
  git -C "$ROOT" rev-parse -q --verify HEAD > "$C/start-commit" 2>/dev/null || echo 없음 > "$C/start-commit"
fi
[[ -n "$SID" && ! -s "$C/$SID.start" ]] && date +%s > "$C/$SID.start"
[[ -n "$SID" ]] && printf '%s\n' "$SID" > "$C/current-session"   # swap-now.sh가 지금 세션을 찾는다

if [[ "$SRC" == "compact" ]]; then
  [[ -n "$SID" ]] && rm -f "${C:?}/${SID:?}.soft" "${C:?}/${SID:?}.hard" "${C:?}/${SID:?}.miss"
  HEAD="=== 방금 대화가 압축됐습니다. 아래 인계는 옛것일 수 있습니다. 커밋 안 한 변경과 맞춰 보기 전에는 파일을 고치지 마세요. ==="
  LINE="$(grep '요약(' "$ROOT/.claude/state/logs/ctx-events.log" 2>/dev/null | tail -n 1)"   # 방금 압축 직전에 pre-compact.sh가 적은 줄
  LAST="$(awk -F' [|] ' '{print $3}' <<<"$LINE")"
  SOFT="$(sed -n 's/^CTX_SOFT_TOKENS=\([0-9]*\).*/\1/p' "$ROOT/.claude/hooks/ctx.conf" | tail -n 1)"
  if [[ "$LAST" =~ ^[0-9]+$ && "$SOFT" =~ ^[0-9]+$ ]] && (( LAST < SOFT )) && [[ "$LINE" == *"요약(auto"* ]]; then
    HEAD="$HEAD
!! 교대 기준(${SOFT})보다 작은 ${LAST} 토큰에서 자동 압축됐습니다. .claude/settings.json의 autoCompactWindow·idleCompaction이 듣지 않는 것 같으니 사용자에게 알리세요."
  fi
else
  HEAD="=== 세션 시작($SRC): 아래 인계가 앞 세션이 남긴 상태입니다. 대화 기억보다 파일과 Git을 믿되, 비교표에서 다른 것이 있으면 멈추고 사용자에게 알리세요. ==="
fi
OUT="$("$ROOT/.claude/scripts/records.sh" start "$HEAD" 2>/dev/null)"
if [[ -n "$OUT" ]]; then printf '%s\n' "$OUT"
else
  printf '%s\n' "$HEAD"
  echo "!! 시작글을 만들지 못했습니다(records.sh 고장). 사용자에게 알리고, 아래 파일을 직접 읽으세요."
  echo "$H · $U · $ROOT/.claude/state/decisions.md · $ROOT/.claude/handoff/승인기록.md · $ROOT/.claude/state/status"
fi
exit 0
