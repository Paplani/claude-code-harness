#!/usr/bin/env bash
# SessionStart 훅: 조건과 실패를 글자 그대로 보여 준다. settings.json이 두 번 부른다(2와 3 = 시작글 2/3과 3/3).
# SubagentStart 훅: 서브에이전트에게 같은 글을 보낸다(a1과 a2). 부를 때마다 decisions.md를 새로 읽는다.
#   규칙 파일(.claude/rules/)은 쓰지 않는다: 서브에이전트가 세션을 시작할 때의 옛 내용을 받는다(2026-12-04에 시험함).
# 왜 나누나: 훅이 넣는 글의 한도(10,000자)가 훅 하나마다 따로다. 1/3(session-start.sh)에 함께 넣으면 조건이 늘 때 자리가 없다.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
IN="$(cat)"
AGENT_TYPE=""
case "${1:-2}" in
  a*) AGENT_TYPE="$(jq -r '.agent_type // empty' <<<"$IN" 2>/dev/null || true)" ;;
esac
OUT="$("$ROOT/.claude/scripts/records.sh" conds "${1:-2}" "$AGENT_TYPE" 2>/dev/null)"
[[ -n "$OUT" ]] || OUT="!! 조건과 실패(${1:-2})를 만들지 못했습니다(records.sh 고장). 사용자나 메인에 알리고, 일하기 전에 $ROOT/.claude/state/decisions.md에서 [조건]과 [실패] 줄을 직접 읽으세요."
case "${1:-2}" in
  a*) jq -n --arg m "$OUT" '{hookSpecificOutput:{hookEventName:"SubagentStart",additionalContext:$m}}' ;;
  *) printf '%s\n' "$OUT" ;;
esac
exit 0
