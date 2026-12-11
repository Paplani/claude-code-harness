#!/usr/bin/env bash
# SessionStart 훅 (startup · clear · compact · resume): 인계와 실행 상태를 넣고, 인계와 실제를 비교한 표를 보여 준다.
#   startup·clear : 이 세션의 시작 커밋과 시각을 적는다(고친 파일을 뽑는 기준). compact·resume은 바꾸지 않는다.
#                   앞 세션의 시작 커밋은 prev-start에 남긴다("대조할 것"을 뽑는 기준). 그사이 커밋이 없었으면 바꾸지 않는다.
#   compact       : 교대 알림 기록을 지우고, 인계가 옛것일 수 있다고 알린다.
# 다른 claude 프로세스가 이 폴더에서 살아 있으면(둘째 창) 기준 파일을 덮어쓰지 않고 맨 위에 알린다(ctx/owner).
# 보여 줄 글은 records.sh가 9,000자 아래로 만든다(훅이 넣는 글이 10,000자를 넘으면 앞 2,000자만 보인다). 이것이 시작글 1/3이고, 조건과 실패(2/3, 3/3)는 session-conds.sh가 보여 준다.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
IN="$(cat)"
SRC="$(jq -r '.source // "startup"' 2>/dev/null <<<"$IN")"
SID="$(jq -r '.session_id // empty' 2>/dev/null <<<"$IN")"; [[ "$SID" =~ ^[A-Za-z0-9_-]+$ ]] || SID=""
H="$ROOT/.claude/handoff/인계.md"; U="$ROOT/.claude/handoff/사용자지시.md"
C="$ROOT/.claude/state/ctx"
mkdir -p "$C"
# 세션 주인: 이 폴더에서 일하는 claude 프로세스 하나를 ctx/owner에 "세션 pid 이름"으로 적는다.
#   다른 claude가 살아 있으면(둘째 창) 시작 커밋·지금 세션·주인을 덮어쓰지 않고 시작글 맨 위에 알린다.
#   무인 실행(run.sh)은 run.lock이 하나만 돌게 하므로 살아 있는 대화 창이 있어도 이어받는다(run.sh가 시작할 때 따로 알린다).
#   claude = 이 훅의 조상 중 셸이 아닌 가장 가까운 프로세스(훅은 sh -c로 실행된다). 못 찾으면 가장 먼 조상 셸.
pname() { local n; n="$(ps -o comm= -p "$1" 2>/dev/null)"; n="${n##*/}"; printf '%s' "${n#-}"; }
owner_me() {
  local p=$$ pp
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    pp="$(ps -o ppid= -p "$p" 2>/dev/null | tr -d ' ')"
    [[ "$pp" =~ ^[0-9]+$ ]] && (( pp > 1 )) || break
    p="$pp"
    case "$(pname "$p")" in sh|bash|zsh|dash|ksh|fish|"") ;; *) break ;; esac
  done
  (( p != $$ )) && printf '%s %s\n' "$p" "$(pname "$p")"
}
OWN="$C/owner"; OTHER=""; OSID=""; OPID=""; ONAME=""
ME="$(owner_me)"; MYPID="${ME%% *}"; MYNAME="${ME#* }"
if [[ -n "$MYPID" && -s "$OWN" && "${HARNESS_UNATTENDED:-}" != "1" ]]; then
  read -r OSID OPID ONAME < "$OWN" || true
  if [[ "$OPID" =~ ^[0-9]+$ && "$OPID" != "$MYPID" ]] && kill -0 "$OPID" 2>/dev/null && [[ "$(pname "$OPID")" == "$ONAME" ]]; then
    OTHER="${OSID:0:8} (pid $OPID)"
  fi
fi
if [[ -z "$OTHER" ]]; then
  [[ -n "$MYPID" && -n "$SID" ]] && printf '%s %s %s\n' "$SID" "$MYPID" "$MYNAME" > "$OWN"
  if [[ "$SRC" == "startup" || "$SRC" == "clear" || ! -s "$C/start-commit" ]]; then
    OLD="$(cat "$C/start-commit" 2>/dev/null)"
    [[ "$OLD" =~ ^[0-9a-f]{40}$ && "$OLD" != "$(git -C "$ROOT" rev-parse -q --verify HEAD 2>/dev/null)" ]] && printf '%s\n' "$OLD" > "$C/prev-start"
    git -C "$ROOT" rev-parse -q --verify HEAD > "$C/start-commit" 2>/dev/null || echo 없음 > "$C/start-commit"
  fi
  [[ -n "$SID" ]] && printf '%s\n' "$SID" > "$C/current-session"   # swap-now.sh가 지금 세션을 찾는다
fi
[[ -n "$SID" && ! -s "$C/$SID.start" ]] && date +%s > "$C/$SID.start"

if [[ "$SRC" == "compact" ]]; then
  [[ -n "$SID" ]] && rm -f "${C:?}/${SID:?}.soft" "${C:?}/${SID:?}.hard" "${C:?}/${SID:?}.miss"
  HEAD="=== 방금 대화가 압축됐습니다. 아래 인계는 옛것일 수 있습니다. 커밋 안 한 변경과 맞춰 보기 전에는 파일을 고치지 마세요. ==="
  LINE="$(grep '요약(' "$ROOT/.claude/state/logs/ctx-events.log" 2>/dev/null | tail -n 1)"   # 방금 압축 직전에 pre-compact.sh가 적은 줄
  LAST="$(awk -F' [|] ' '{print $3}' <<<"$LINE")"
  SOFT="$(sed -n 's/^CTX_SOFT_TOKENS=\([0-9]*\).*/\1/p' "$ROOT/.claude/hooks/ctx.conf" | tail -n 1)"
  if [[ "$LAST" =~ ^[0-9]+$ && "$SOFT" =~ ^[0-9]+$ ]] && (( LAST < SOFT )) && [[ "$LINE" == *"요약(auto"* ]]; then
    MODEL="$(jq -r '.model // empty' "$C/$SID.json" 2>/dev/null)"
    HEAD="$HEAD
!! 교대 기준(${SOFT})보다 작은 ${LAST} 토큰에서 자동 압축됐습니다. 이대로는 교대가 일어나지 않고 압축만 반복됩니다. 사용자에게 알리세요. 원인은 둘 중 하나입니다.
   (1) 지금 모델(${MODEL:-이름 모름})의 컨텍스트가 100만 토큰보다 작다 → .claude/hooks/ctx.conf의 CTX_SOFT_TOKENS·CTX_TOKENS·CTX_GATE_TOKENS를 압축이 일어난 ${LAST}보다 충분히 작게 낮춘다(사용자가 고친다).
   (2) .claude/settings.json의 autoCompactWindow·idleCompaction이 적용되지 않았다."
  fi
else
  HEAD="=== 세션 시작($SRC): 아래 인계가 앞 세션이 남긴 상태입니다. 대화 기억보다 파일과 Git을 믿되, 비교표에서 다른 것이 있으면 멈추고 사용자에게 알리세요. ==="
fi
if [[ -n "$OTHER" ]]; then
  HEAD="!! 이 폴더에 다른 Claude 세션이 열려 있습니다: 세션 ${OTHER}. 하네스는 메인 세션을 한 번에 하나만 씁니다.
   이 창에서는 파일을 고치거나 커밋하지 말고, 먼저 사용자에게 이 사실을 알리세요. 다른 창을 닫은 뒤 이 창에서 /clear 하면 이 창이 이어받습니다.
$HEAD"
fi
OUT="$("$ROOT/.claude/scripts/records.sh" start "$HEAD" 2>/dev/null)"
if [[ -n "$OUT" ]]; then printf '%s\n' "$OUT"
else
  printf '%s\n' "$HEAD"
  echo "!! 시작글을 만들지 못했습니다(records.sh 고장). 사용자에게 알리고, 아래 파일을 직접 읽으세요."
  echo "$H · $U · $ROOT/.claude/state/decisions.md · $ROOT/.claude/handoff/승인기록.md · $ROOT/.claude/state/status"
fi
exit 0
