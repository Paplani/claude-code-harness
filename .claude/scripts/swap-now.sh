#!/usr/bin/env bash
# 세션이 스스로 교대를 시작한다. 관문 승인 뒤 다음 단계를 시작하기 전(--if-over)이나 사용자가 교대하라고 할 때 쓴다.
# 사용법: .claude/scripts/swap-now.sh [--if-over]
#   --if-over  이 세션의 컨텍스트가 ctx.conf의 CTX_GATE_TOKENS(기본 300000) 이상일 때만 교대한다.
# chat.sh 아래(HARNESS_CHAT=1)에서만 교대 표시(.claude/state/ctx/swap-requested, kind manual)를 남긴다.
#   표시를 남긴 뒤 handoff-commit.sh --swap으로 인계를 커밋하고 응답을 끝내면 Stop 훅이 교대한다(swap-on-stop.sh).
# 지금 세션은 session-start.sh가 적은 .claude/state/ctx/current-session, 크기는 context-guard.sh가 적은 <세션>.json에서 읽는다.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
C="$ROOT/.claude/state/ctx"
IFOVER=0; [[ "${1:-}" == "--if-over" ]] && IFOVER=1
SID="$(cat "$C/current-session" 2>/dev/null)"
[[ "$SID" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "지금 세션을 찾지 못했습니다(.claude/state/ctx/current-session 없음). 사용자에게 알리세요." >&2; exit 1; }
TOK="$(jq -r '.tokens // empty' "$C/$SID.json" 2>/dev/null)"; [[ "$TOK" =~ ^[0-9]+$ ]] || TOK=""
GATE="$(sed -n 's/^CTX_GATE_TOKENS=\([0-9]*\)[[:space:]]*$/\1/p' "$ROOT/.claude/hooks/ctx.conf" 2>/dev/null | tail -n 1)"; [[ "$GATE" =~ ^[1-9][0-9]*$ ]] || GATE=300000

if (( IFOVER )); then
  if [[ -z "$TOK" ]]; then echo "컨텍스트 크기를 모릅니다. 교대하지 않고 이어서 진행합니다(관문 승인 뒤면 status 첫 줄을 CONTINUE로)."; exit 0; fi
  if (( TOK < GATE )); then echo "컨텍스트 ${TOK} 토큰으로 기준 ${GATE} 아래입니다. 교대하지 않고 이어서 진행합니다(관문 승인 뒤면 status 첫 줄을 CONTINUE로)."; exit 0; fi
fi
SIZE="컨텍스트 ${TOK:-모름} 토큰"
STEPS="1. 관문 승인 뒤라면 사용자의 말을 반영하고 .claude/state/status 첫 줄을 CONTINUE로 씁니다.
2. 정한 것과 이유, 조건, 실패한 방법을 .claude/state/decisions.md 맨 아래에 더합니다.
3. 인계.md를 양식대로 덮어씁니다(작성·Git·교대 행과 9절은 스크립트가 채움).
4. .claude/scripts/handoff-commit.sh --swap \"메시지\" (검사에 걸리면 커밋하지 않으니 고치고 다시)"
if [[ "${HARNESS_CHAT:-}" != "1" ]]; then
  if [[ "${HARNESS_UNATTENDED:-}" == "1" ]]; then
    echo "[교대 — ${SIZE}] 무인 실행(run.sh)입니다. 아래대로 하고 응답을 끝내면 실행기가 새 세션을 띄웁니다.
$STEPS"
  else
    echo "[교대 — ${SIZE}] chat.sh 밖의 대화형 세션이라 이 세션을 저절로 닫지 못합니다. 아래대로 한 뒤 사용자에게 '/clear 하면 인계 파일로 이어집니다'라고 알리세요.
$STEPS"
  fi
  exit 0
fi
MARK="$C/swap-requested"
# 이미 표시가 있어도(같은 세션의 자동 표시 포함) manual로 새로 쓴다. head는 지금 HEAD: Stop 훅은 이 뒤의 인계 커밋만 인정한다
printf '{"session_id":"%s","epoch":%s,"kind":"manual","head":"%s","at":"%s"}\n' "$SID" "$(date +%s)" "$(git -C "$ROOT" rev-parse -q --verify HEAD 2>/dev/null)" "$(date '+%Y-%m-%dT%H:%M:%S%z')" > "$MARK"
echo "[교대 — ${SIZE}] 교대 표시를 남겼습니다. 아래대로 하세요.
$STEPS
5. 이 세션이 띄운 백그라운드 서버·작업을 끝내고 사용자에게 한 줄로 알린 뒤 응답을 끝냅니다. Stop 훅이 이 세션을 닫고 chat.sh가 새 세션을 띄웁니다. 질문으로 끝내지 마세요.
   교대를 미루려면 .claude/state/ctx/swap-requested를 지웁니다."
