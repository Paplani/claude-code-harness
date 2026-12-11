#!/usr/bin/env bash
# 무인 실행기: 새 세션을 차례로 띄워 인계 파일로 이어 간다. 세션 하나 = `claude -p` 한 번.
# 사용법: .claude/scripts/run.sh [최대 세션 수(기본 12)]
#   멈추는 조건: status 첫 단어가 CONTINUE가 아님(GATE·DONE·BLOCKED·그 밖의 값) / 인계 검사(handoff-check.sh)에 걸림
#                / 두 세션 연속 진척 없음(커밋·status 변화 없음, 정상 종료 기준)
#                / 비정상 종료(rc≠0) 3회 연속 / 최대 세션 수
#   다시 시작: 관문 확인 후 터미널에서 .claude/scripts/approve.sh --run "<관문>"(승인 기록 + CONTINUE + 다시 실행).
#              대화 창에서 승인했다면 status 첫 줄을 CONTINUE로 바꾸고 다시 실행. 답·반려는 대화 창에서 말한다(승인은 훅과 approve.sh가 적은 것만 센다).
#   status 파일이 없으면 시작하지 않는다(setup.sh가 GATE로 만든다).
# 환경변수: RUN_MODEL(기본 opus) RUN_EFFORT(기본 high). 교대 기준은 .claude/hooks/ctx.conf에서만 바꾼다(환경변수보다 우선).
# 잠금: .claude/state/run.lock — run.sh가 두 개 동시에 돌지 않게 한다(남아 있으면 그 pid가 살아 있는지 보고 지운다).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
cd "$ROOT"
MAX="${1:-12}"
MODEL="${RUN_MODEL:-opus}"
EFFORT="${RUN_EFFORT:-high}"
STATE="$ROOT/.claude/state"; mkdir -p "$STATE/logs" "$STATE/reports"
STATUS="$STATE/status"
RLOG="$STATE/logs/runner.log"          # 실행기 기록 (Git 추적 안 함)

log() { echo "$(date '+%F %T') | $*" | tee -a "$RLOG"; }
word() { head -n 1 "$STATUS" 2>/dev/null | tr -d '`*' | awk '{print $1}'; }
stop_blocked() { { echo BLOCKED; echo "$1 ($(date '+%F %T'))"; tail -n +2 "$STATUS"; } > "$STATUS.tmp" && mv "$STATUS.tmp" "$STATUS"; log "멈춤: $1"; exit 1; }
preflight_fail() { log "시작 안 함(status는 그대로): $1"; exit 2; }

# ---- 잠금 ----
LOCK="$STATE/run.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  op="$(cat "$LOCK/pid" 2>/dev/null)"
  [[ -n "$op" ]] || { sleep 2; op="$(cat "$LOCK/pid" 2>/dev/null)"; }   # 다른 run.sh가 막 만든 잠금일 수 있다
  if [[ "$op" =~ ^[0-9]+$ ]] && kill -0 "$op" 2>/dev/null; then echo "이미 run.sh가 실행 중입니다(pid $op)" >&2; exit 2; fi
  rm -rf "$LOCK"; mkdir "$LOCK" || exit 2
fi
echo $$ > "$LOCK/pid"; trap 'rm -rf "$LOCK"' EXIT

# ---- 사전 점검 (사람만 할 수 있는 준비) ----
command -v claude >/dev/null || { echo "claude 명령이 없습니다" >&2; exit 2; }
command -v jq >/dev/null || preflight_fail "jq가 없습니다(교대·측정 훅이 꺼짐)"
command -v python3 >/dev/null || preflight_fail "python3가 없습니다(보호 훅이 꺼짐)"
"$ROOT/.claude/scripts/setup.sh" --check >/dev/null || preflight_fail "harness.json이 덜 채워졌습니다(.claude/scripts/setup.sh --check)"
# 상태 파일은 setup.sh가 GATE로 만든다. 없으면 설치를 덜 한 것이므로 CONTINUE로 만들어 시작하지 않는다
[[ -f "$STATUS" ]] || preflight_fail "상태 파일(.claude/state/status)이 없습니다. .claude/scripts/setup.sh를 먼저 실행하고 대화형 세션(.claude/scripts/chat.sh)에서 시작하세요"
# 대화 창이 열려 있으면 알린다(막지는 않는다: 관문에서 승인한 창을 열어 둔 채 다시 돌리는 것이 보통이다)
OWNF="$STATE/ctx/owner"; opid=""; oname=""
if [[ -s "$OWNF" ]] && read -r _osid opid oname < "$OWNF" && [[ "$opid" =~ ^[0-9]+$ ]] && kill -0 "$opid" 2>/dev/null \
   && [[ "$(ps -o comm= -p "$opid" 2>/dev/null | sed 's|.*/||; s|^-||')" == "$oname" ]]; then
  log "경고: 대화형 Claude 세션(pid $opid)이 이 폴더에 열려 있습니다. run.sh가 도는 동안 그 창에서는 작업하지 말고, 끝난 뒤 그 창에서 /clear 하세요"
fi
[[ -f "$ROOT/.env" ]] || log "경고: .env 없음 — 앱 실행이 필요한 검수는 못 할 수 있음"
[[ -n "$(git status --porcelain)" ]] && log "경고: 커밋 안 된 변경이 있는 상태로 시작"

# 절전 방지 (이 스크립트가 끝나면 함께 풀림)
command -v caffeinate >/dev/null && caffeinate -dims -w $$ &

export HARNESS_UNATTENDED=1            # protect.py: 무인 실행 중 하네스 파일 보호

stall=0; fails=0
for ((i=1; i<=MAX; i++)); do
  w="$(word)"
  if [[ "$w" != "CONTINUE" ]]; then log "멈춤: status=$w — $(sed -n 2p "$STATUS")"; exit 0; fi
  before_head="$(git rev-parse HEAD 2>/dev/null)"; before_status="$(cat "$STATUS")"
  L="$STATE/logs/session_$(date +%Y%m%d-%H%M%S).jsonl"
  log "세션 $i/$MAX 시작 (model=$MODEL effort=$EFFORT) → $L"
  claude -p "$(cat "$ROOT/.claude/prompts/lead.md")" \
    --model "$MODEL" --effort "$EFFORT" \
    --permission-mode auto --permission-prompts none \
    --output-format stream-json --verbose > "$L" 2>&1
  rc=$?
  after_head="$(git rev-parse HEAD 2>/dev/null)"; after_status="$(cat "$STATUS")"
  lastf="$(ls -t "$STATE"/ctx/*.jsonl 2>/dev/null | head -n 1)"
  lasttok="$(tail -n 1 "$lastf" 2>/dev/null | jq -r '.tokens // empty' 2>/dev/null)"
  log "세션 $i 종료 rc=$rc status=$(word) 커밋=${after_head:0:7} 마지막토큰=${lasttok:-?}"
  echo "$(date '+%F %T') | $(basename "${lastf:-?}" .jsonl | cut -c1-8) | ${lasttok:-?} | 세션 종료(run.sh, status=$(word)) | 변경 $(git status --porcelain | wc -l | tr -d ' ')개" >> "$STATE/logs/ctx-events.log"
  if (( rc != 0 )); then
    fails=$((fails+1))
    (( fails >= 3 )) && stop_blocked "세션 비정상 종료 3회 연속 (마지막 rc=$rc, 사용량 한도·네트워크 의심). 로그: $L"
    log "비정상 종료 ${fails}회 — 5분 쉬고 다시 시도"; sleep 300; continue
  fi
  fails=0
  if [[ "$(word)" == "CONTINUE" ]] && ! why="$("$ROOT/.claude/scripts/handoff-check.sh" 2>&1)"; then
    stop_blocked "인계 검사에 걸림: $(tr '\n' ';' <<<"$why")"
  fi
  if [[ "$before_head" == "$after_head" && "$before_status" == "$after_status" ]]; then
    stall=$((stall+1))
    (( stall >= 2 )) && stop_blocked "두 세션 연속 진척 없음(커밋·status 변화 없음). 마지막 로그: $L"
  else
    stall=0
  fi
done
log "최대 세션 수($MAX) 도달"
