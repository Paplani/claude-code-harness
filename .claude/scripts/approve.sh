#!/usr/bin/env bash
# 사용자가 터미널에서 관문을 승인한다. 승인 기록과 status=CONTINUE를 한 번에 하고, --run이면 run.sh까지 이어서 실행한다.
# 사용법: .claude/scripts/approve.sh [--run] "<관문 이름>" ["추가 지시"]
#   예: .claude/scripts/approve.sh "관문 1"                          승인을 적고 status를 CONTINUE로
#       .claude/scripts/approve.sh --run "설계 확인" "로고는 그대로"   이어서 run.sh 실행
# 대화 창 첫 줄에 "관문 1 승인"이라고 치는 것과 같은 기록을 남긴다(agy-bridge.sh approve --continue, 출처는 "터미널").
# 관문 이름: 관문 0~3(⓪~③), 설계 확인, 성공 기준. 설계 확인은 설계_요약.md가 있어야 한다.
# Claude 세션은 protect.py가 이 스크립트의 실행을 막는다(자체 승인 방지). 사용자가 터미널에서 직접 실행한다.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
RUN=0; [[ "${1:-}" == "--run" ]] && { RUN=1; shift; }
[[ -n "${1:-}" ]] || { echo '사용법: approve.sh [--run] "<관문 이름>" ["추가 지시"]   (예: approve.sh --run "관문 1")' >&2; exit 2; }
BRIDGE_SOURCE=터미널 "$ROOT/.claude/scripts/agy-bridge.sh" approve --continue "$@" || exit $?
if (( RUN )); then exec "$ROOT/.claude/scripts/run.sh"; fi
echo "이어서 돌리려면: .claude/scripts/run.sh"
