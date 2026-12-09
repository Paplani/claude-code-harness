#!/usr/bin/env bash
# 맥락을 모르는 새 세션으로 산출물을 독립 검토한다. 검토자는 문제만 쓰고 고칠 방법은 쓰지 않는다(고칠 방법은 메인이 정한다).
# 사용법: .claude/scripts/claude-review.sh "<대상>[,<대상>...]" <관점> ["추가 지시"]
#         .claude/scripts/claude-review.sh "<대상>[,<대상>...]" 재확인 <고친 지적 파일> <고치기 전 커밋>
#         .claude/scripts/claude-review.sh --wait <작업 이름>     ("아직 검토 중"이라고 나오면 이것으로 이어서 기다린다)
#   관점: 문서(요구사항+설계+검수 시나리오) | 구현(코드+보안+원문 대조) | 재확인 | 인계 | 일반
#   검토는 세 번이다: 문서 한 번, 구현 한 번, 재확인 한 번. 같은 관점을 또 하거나, 세 번에 들지 않는 인계·일반 관점을 하려면
#   (첫 번이어도) 사용자에게 이유를 말하고 허락받은 뒤 REVIEW_MORE="사용자지시 N줄"을 앞에 붙여 실행한다(그 줄에 사용자의 말이 있어야 한다).
#   구현 관점의 대상에 harness.json source_files(고객 원문·답의 글 사본)가 있으면 원문 대조 항목(7)을 더한다.
# 검토 모델(사용자 2026-12-04): 문서 = Neon(agy) · 구현·재확인 = Codex · 인계·일반 = Opus(claude).
#   못 쓰거나(명령 없음, Gemini 한도 REVIEW_AGY_MIN% 미만) 실패하면 Codex·Neon 중 다른 쪽, 그다음 Opus로 넘기고 알린다.
#   REVIEW_ENGINE=neon|codex|opus 로 하나만 쓸 수 있다(넘기지 않음).
#   모델 이름: REVIEW_AGY_MODEL(기본 gemini-4-neon-high) REVIEW_CODEX_MODEL(기본 gpt-6.1-sol) REVIEW_MODEL(기본 opus)
# 시간: 검토는 뒤에서 돌고, 이 명령은 REVIEW_WAIT초(기본 540)까지 기다린다. 그 안에 안 끝나면 exit 3과 --wait 명령을 알려 준다.
#   모델 하나가 REVIEW_TIMEOUT초(기본 1800)를 넘으면 실패로 보고 다음 모델로 넘긴다.
# 결과:   .claude/reviews/<대상>_<관점>_<모델>_<시각>_<번호>.md   (모두 실패하면 ..._FAILED.md)
# 대상 경로는 저장소 루트 기준이다. 여러 개면 쉼표로 나눈다(빈칸으로 나눠도 모두 있는 경로면 받는다).
#
# 사용량: 모델을 부를 때마다 .claude/state/logs/review-usage.log 에 JSON 한 줄. engine: claude | codex | agy,
#   status: ok | failed | skipped. codex·agy 토큰은 그 계정(OpenAI·Google) 한도에서 나가므로 token-report.sh가 따로 보여 준다.
#   모르는 값은 null. cost_usd는 Claude Code가 계산한 값이라 실제 청구액과 다를 수 있다. 로그 쓰기 실패는 경고만 한다.
#
# 격리 1: 커밋된 파일(HEAD)만 저장소 밖 임시 폴더에 꺼내 그 복사본을 검토한다. 대상에 커밋 안 된 변경이 있으면 시작하지 않는다.
#   복사본에는 .env(커밋되지 않음), Git 이력(최근 커밋 제목이 검토자에게 보이는 것을 막음), 작성자의 결론
#   (.claude/handoff·reviews·state)이 없다. 대상으로 직접 준 것만 남긴다.
# 격리 2: claude는 --safe-mode 로 CLAUDE.md·플러그인(claude-mem 등)·훅·MCP·자동 메모리를 끈다.
#   (2026-12-01 확인: 끄지 않은 실행은 메모리·claude-mem 기록·CLAUDE.md·MCP가 모두 보였고, 끈 실행은 모두 안 보였다)
#   codex·agy는 CLAUDE.md를 저절로 읽지 않는다(2026-12-04 시험). codex는 AGENTS.md를 읽는데 하네스에는 없다.
#   codex는 읽기 전용 샌드박스(-s read-only, 기록 안 남김), agy는 --sandbox 로 돈다.
# 한계: 원본 저장소의 절대 경로를 알면 검토자는 복사본 밖을 읽을 수 있다. 검토자에게 원본 경로를 주지 않는다.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
SELF="$ROOT/.claude/scripts/claude-review.sh"
HC="$ROOT/.claude/harness.json"
USAGE_LOG="$ROOT/.claude/state/logs/review-usage.log"
JOBS="$ROOT/.claude/state/review-jobs"
WAIT_MAX="${REVIEW_WAIT:-540}"
TO="${REVIEW_TIMEOUT:-1800}"
command -v jq > /dev/null || { echo "jq가 필요합니다" >&2; exit 2; }
conf() { jq -r "$1" "$HC"; }

# ---- 기다리기: 끝나면 결과 경로(exit 0) 또는 실패(exit 1). 시간이 다 되면 exit 3 ----
wait_job() {
  local j="$1" t=0 st res pid
  while :; do
    if [[ -f "$j/done" ]]; then
      st="$(sed -n 1p "$j/done")"; res="$(sed -n 2p "$j/done")"
      [[ -s "$j/notes" ]] && cat "$j/notes" >&2
      [[ "$st" == ok ]] && { echo "$res"; exit 0; }
      echo "검토 실패: $res" >&2; exit 1
    fi
    pid="$(cat "$j/pid" 2> /dev/null || true)"
    if [[ -n "$pid" ]] && ! kill -0 "$pid" 2> /dev/null; then
      sleep 1; [[ -f "$j/done" ]] && continue
      res="$ROOT/.claude/reviews/$(basename "$j")_FAILED.md"; mkdir -p "$ROOT/.claude/reviews"
      { echo "# REVIEW FAILED (검토 작업이 결과 없이 끝남)"; echo; echo "작업 기록: ${j#"$ROOT"/}/log"; echo; tail -20 "$j/log" 2> /dev/null; } > "$res"
      printf 'failed\n%s\n' "$res" > "$j/done"; continue
    fi
    (( t >= WAIT_MAX )) && break
    sleep 1; t=$((t + 1))
  done
  echo "아직 검토 중입니다. 다른 일을 하지 말고 이 명령을 다시 실행하세요(Bash timeout 600000): .claude/scripts/claude-review.sh --wait $(basename "$j")"
  exit 3
}

# ---- 모델 ----
PICK='(if type == "array" then (map(select(.type? == "result")) | last) else . end)'
model_of() { case "$1" in claude) echo "${REVIEW_MODEL:-opus}";; codex) echo "${REVIEW_CODEX_MODEL:-gpt-6.1-sol}";; agy) echo "${REVIEW_AGY_MODEL:-gemini-4-neon-high}";; esac; }
name_of() { case "$1" in claude) echo Claude;; codex) echo Codex;; agy) echo Neon;; esac; }
limit() { perl -e 'alarm shift; exec @ARGV' "$TO" "$@"; }
avail() {  # 쓸 수 있으면 0. 못 쓰면 WHY에 이유
  WHY=""
  # REVIEW_SKIP 환경변수 또는 harness.json의 review_skip 목록에 있으면 바로 건너뛴다(미구독 엔진 등)
  local skip_env=",${REVIEW_SKIP:-},"
  if [[ "$skip_env" == *",$1,"* ]] || jq -e --arg e "$1" '(.review_skip // []) | index($e) != null' "$HC" >/dev/null 2>&1; then
    WHY="설정(review_skip)에서 건너뜀"; return 1
  fi
  command -v "$1" > /dev/null || { WHY="$1 명령이 없음"; return 1; }
  if [[ "$1" == agy ]]; then
    local left
    left="$(perl -e 'alarm 60; exec @ARGV' agy usage 2> /dev/null | awk -F'\t' '/^Gemini/ && /Remaining/ { gsub(/%/, "", $3); print $3 }' | sort -n | head -1)" || left=""
    if [[ "$left" =~ ^[0-9]+$ ]] && (( left < ${REVIEW_AGY_MIN:-5} )); then WHY="Gemini 한도가 ${left}% 남음"; return 1; fi
  fi
  return 0
}

prompt() {  # $1 = 엔진
  local tools
  if [[ "$1" == claude ]]; then tools="- 쓸 수 있는 도구: Read, Grep, Glob, 그리고 Bash의 ${BASH_ALLOWED}. 다른 명령은 거부된다."
  else tools="- 명령은 읽기와 계산(${BASH_ALLOWED}, cat, grep)만 쓴다. 파일을 만들거나 고치는 명령, 네트워크를 쓰는 명령은 쓰지 마라."; fi
  cat <<EOF
너는 이 프로젝트의 독립 검토자다. 다른 사람이 만든 산출물을 처음 보는 입장에서 비판적으로 검사한다.
작성자의 의도나 요약은 일부러 주지 않았다. 파일 자체만 보고 판단하라.

## 프로젝트 맥락
- 무엇을 만드나: $(conf .project) — $(conf .about)
- 언어와 기술: $(conf .stack)
- 고객 원문과 데이터: $(conf .sources)
- 프로젝트 문서: 요구사항.md(무엇, 검수 시나리오 포함), 설계.md(어떻게), 설계_프로젝트구조.md(코드 구조·단계), CLAUDE.md(규칙)
- 지금 폴더는 커밋된 파일만 꺼낸 복사본이다. 여기 있는 파일이 곧 커밋 대상이다.
- 원칙: 고객이 정하지 않은 부분은 개발자가 임의로 확정하지 않는다. 업무 해석(지표·경계값·데이터 의미·범위·권한 규칙·오류 처리)은 질문(Q)으로 묻고, 가정(DEC)은 기술 세부에만 쓴다.

## 검토 대상
${TARGET}

## 관점: ${LENS}
${CHECK}

${EXTRA}

## 규칙
- 파일을 절대 수정하지 마라. 읽기와 계산만 한다.
- 이 폴더 밖의 파일은 읽지 마라. 비밀번호 파일(.env)은 어디에 있든 열지 마라.
- 검토 대상 밖의 파일은 이해하는 데만 쓰고, 지적은 검토 대상 안의 것만 하라.
${tools}
- 지적마다 근거(파일:줄 인용, 계산 결과)를 붙여라. 근거를 못 대면 지적하지 말고 '확인 필요'로 따로 모아라.
- 위치는 \`파일:줄\`(이 폴더 기준 상대 경로)로만 적어라. 링크나 절대 경로는 쓰지 마라. 이 복사본은 검토 뒤 지워진다.
- 사소한 문체 지적은 빼라.

## 출력 형식 (한국어, 마크다운)
- 지적마다 "### 지적 N [심각|중요|경미] 제목"으로 시작하고(N은 1부터), 위치 / 문제 / 근거 / 실제로 생기는 일을 적어라. 심각한 것부터.
- 고칠 방법은 쓰지 마라. 앞뒤 사정을 아는 담당이 정한다.
- 이어서 '확인 필요'(근거 부족)와 '검증 통과'(확인했더니 문제없던 주요 주장)를 짧게 적는다.
- 맨 마지막 줄에 "지적 합계: N"을 적는다. 없으면 0이다.
EOF
}

run_claude() {
  local parsed
  set +e
  (cd "$COPY" && limit claude -p "$(prompt claude)" \
    --model "$(model_of claude)" \
    --safe-mode \
    --strict-mcp-config \
    --tools "Read,Grep,Glob,Bash" \
    --allowedTools "${ALLOW[@]}" \
    --disallowedTools "Read(/$ROOT/**)" "Bash(git:*)" "Bash(rm:*)" "Bash(mv:*)" "Bash(cp:*)" \
    --no-session-persistence \
    --output-format json < /dev/null) > "$TMP" 2> "$ERR"
  CODE=$?
  # 검토 글만 꺼낸다. JSON이 깨졌거나, 오류 표시가 있거나, 글이 비면 실패로 본다
  jq -er "$PICK | select(.type == \"result\" and .is_error == false) | .result | select(type == \"string\" and test(\"[^[:space:]]\"))" "$TMP" > "$TMP.md" 2>> "$ERR"
  parsed=$?
  set -e
  [[ $CODE -eq 0 && $parsed -eq 0 && -s "$TMP.md" ]]
}
run_codex() {
  set +e
  prompt codex | (cd "$COPY" && limit codex exec -m "$(model_of codex)" -s read-only --skip-git-repo-check --ephemeral -C "$COPY" --json -o "$TMP.md" -) > "$TMP" 2> "$ERR"
  CODE=$?
  set -e
  [[ $CODE -eq 0 && -s "$TMP.md" ]] && grep -q '[^[:space:]]' "$TMP.md"
}
run_agy() {
  local parsed
  set +e
  (cd "$COPY" && limit agy --model "$(model_of agy)" --sandbox --output-format json -p "$(prompt agy)" < /dev/null) > "$TMP" 2> "$ERR"
  CODE=$?
  jq -er 'select(.status == "SUCCESS") | .response | select(type == "string" and test("[^[:space:]]"))' "$TMP" > "$TMP.md" 2>> "$ERR"
  parsed=$?
  set -e
  [[ $CODE -eq 0 && $parsed -eq 0 && -s "$TMP.md" ]]
}

usage_of() {  # 엔진마다 다른 출력에서 사용량을 같은 모양으로 꺼낸다
  local u=""
  case "$1" in
    claude) u="$(jq -c 'def tot($u; k): if ($u.modelUsage | type) == "object" then ([$u.modelUsage[][k]] | add) else null end;
        '"$PICK"' | (if type == "object" then . else {} end) as $u
        | {turns: $u.num_turns, input: (tot($u; "inputTokens") // $u.usage.input_tokens), output: (tot($u; "outputTokens") // $u.usage.output_tokens),
           cache_write: (tot($u; "cacheCreationInputTokens") // $u.usage.cache_creation_input_tokens),
           cache_read: (tot($u; "cacheReadInputTokens") // $u.usage.cache_read_input_tokens), cost_usd: $u.total_cost_usd}' "$TMP" 2> /dev/null)" || u="" ;;
    codex) u="$(grep '"turn.completed"' "$TMP" 2> /dev/null | tail -1 | jq -c '.usage as $u | {turns: null,
        input: (($u.input_tokens // 0) - ($u.cached_input_tokens // 0)), output: $u.output_tokens, reasoning: $u.reasoning_output_tokens,
        cache_write: 0, cache_read: $u.cached_input_tokens, cost_usd: null}' 2> /dev/null)" || u="" ;;
    agy) u="$(jq -c '{turns: (.num_turns | tonumber? // null), input: .usage.input_tokens, output: .usage.output_tokens,
        reasoning: .usage.thinking_tokens, cache_write: 0, cache_read: .usage.cache_read_tokens, cost_usd: null}' "$TMP" 2> /dev/null)" || u="" ;;
  esac
  if [[ -n "$u" ]]; then echo "$u"; else echo '{}'; fi
}
log_usage() {  # $1 = 엔진, $2 = ok | failed | skipped, $3 = 메모
  local u='{}'
  [[ "$2" == skipped ]] || u="$(usage_of "$1")"
  { mkdir -p "$(dirname "$USAGE_LOG")" && jq -nc --argjson u "$u" --arg time "$(date '+%Y-%m-%d %H:%M:%S')" \
      --arg target "$TARGET" --arg lens "$LENS" --arg engine "$1" --arg model "$(model_of "$1")" --arg status "$2" \
      --arg note "${3:-}" --argjson seconds "$SECONDS" '
      {$time, $target, $lens, $engine, $model, $status, $seconds} + $u + (if $note == "" then {} else {$note} end)' >> "$USAGE_LOG"; } 2> /dev/null \
    || echo "경고: 사용량 기록 실패 ($USAGE_LOG)" >&2
}

# ---- 이어서 기다리기 ----
if [[ "${1:-}" == "--wait" ]]; then
  J="$JOBS/${2:?기다릴 작업 이름이 필요합니다}"
  [[ "$2" != */* && -d "$J" ]] || { echo "없는 검토 작업: $2" >&2; exit 2; }
  wait_job "$J"
fi

# ---- 뒤에서 도는 검토 작업 (직접 부르지 않는다) ----
if [[ "${1:-}" == "--run" ]]; then
  J="$2"
  # shellcheck disable=SC1091
  source "$J/env"
  echo $$ > "$J/pid"
  trap 'rm -rf "${WORK:?}"' EXIT
  TMP="$WORK/out"; ERR="$WORK/err"; notes=""; fails=""; CODE=0
  for e in "${CHAIN[@]}"; do
    SECONDS=0
    if ! avail "$e"; then notes+="- $(name_of "$e") 건너뜀: $WHY"$'\n'; log_usage "$e" skipped "$WHY"; continue; fi
    : > "$TMP"; : > "$ERR"; rm -f "$TMP.md"
    if "run_$e"; then
      M="$(model_of "$e")"; OUT="$ROOT/.claude/reviews/${NAME}_${LENS}_${M}_${ID}.md"
      { echo "<!-- 대상: $TARGET · 관점: $LENS · 엔진: $e · 모델: $M · 시각: ${ID%_*} -->"; echo; cat "$TMP.md"; } > "$OUT"
      log_usage "$e" ok
      [[ -z "$notes" ]] || { echo "정한 모델로 검토하지 못해 다른 모델로 넘겼습니다(사용자에게 알리세요):"; printf '%s' "$notes"; echo "- $(name_of "$e")($M)가 검토함"; } > "$J/notes"
      printf 'ok\n%s\n' "$OUT" > "$J/done"; exit 0
    fi
    log_usage "$e" failed
    notes+="- $(name_of "$e")($(model_of "$e")) 실패: exit $CODE"$'\n'
    fails+="## $(name_of "$e") ($(model_of "$e")), exit $CODE"$'\n\n'"### stdout (끝 4000자)"$'\n'"$(tail -c 4000 "$TMP")"$'\n\n'"### stderr (끝 4000자)"$'\n'"$(tail -c 4000 "$ERR")"$'\n\n'
  done
  FAIL="$ROOT/.claude/reviews/${NAME}_${LENS}_${ID}_FAILED.md"
  { echo "# REVIEW FAILED (모든 모델 실패)"; echo; printf '%s\n' "$notes"; printf '%s' "$fails"; } > "$FAIL"
  printf 'failed\n%s\n' "$FAIL" > "$J/done"; exit 1
fi

# ---- 새 검토 ----
command -v git > /dev/null || { echo "git 명령이 없습니다" >&2; exit 2; }
TARGET_IN="${1:?검토할 파일 또는 폴더를 지정하세요 (저장소 루트 기준, 여러 개면 쉼표로 나눔)}"
LENS="${2:-일반}"
EXTRA="${3:-}"
case "$LENS" in 문서|구현|재확인|인계|일반) ;; *) echo "관점은 문서|구현|재확인|인계|일반 중 하나: $LENS" >&2; exit 2;; esac
case "${REVIEW_ENGINE:-}" in
  "") case "$LENS" in 문서) CHAIN=(agy codex claude);; 구현|재확인) CHAIN=(codex agy claude);; *) CHAIN=(claude);; esac ;;
  neon|agy) CHAIN=(agy) ;; codex) CHAIN=(codex) ;; opus|claude) CHAIN=(claude) ;;
  *) echo "REVIEW_ENGINE은 neon | codex | opus 중 하나: $REVIEW_ENGINE" >&2; exit 2 ;;
esac
DONE="$(jq -r --arg l "$LENS" 'select(.lens == $l and .status == "ok") | .time' "$USAGE_LOG" 2> /dev/null | wc -l | tr -d ' ' || true)"
if (( DONE > 0 )) || [[ "$LENS" == 인계 || "$LENS" == 일반 ]]; then
  N="$(sed -n 's/^사용자지시 \([0-9][0-9]*\)줄$/\1/p' <<< "${REVIEW_MORE:-}")"
  if [[ -z "$N" ]] || ! sed -n "${N}p" "$ROOT/.claude/handoff/사용자지시.md" 2> /dev/null | grep -q '^> .'; then
    if (( DONE > 0 )); then echo "'$LENS' 검토는 이미 ${DONE}번 했습니다(검토는 문서·구현·재확인 한 번씩). 더 하려면 사용자에게 이유를 말하고 허락받은 뒤 REVIEW_MORE=\"사용자지시 N줄\"을 붙이세요" >&2
    else echo "'$LENS' 검토는 정해진 세 번(문서·구현·재확인)에 들지 않아 첫 번부터 사용자 허락이 필요합니다(Opus로 돌아 비용이 큼). 사용자에게 이유를 말하고 허락받은 뒤 REVIEW_MORE=\"사용자지시 N줄\"을 붙이세요" >&2; fi
    exit 2
  fi
fi
for j in "$JOBS"/*/; do  # 같은 관점이 돌고 있으면 그것을 기다리게 한다
  [[ -d "$j" && ! -f "$j/done" && "$(cat "$j/lens" 2> /dev/null)" == "$LENS" ]] || continue
  if kill -0 "$(cat "$j/pid" 2> /dev/null || echo 0)" 2> /dev/null; then
    echo "'$LENS' 검토가 이미 돌고 있습니다. 새로 시작하지 말고 기다리세요: .claude/scripts/claude-review.sh --wait $(basename "$j")" >&2; exit 2
  fi
done
jq -e . "$HC" > /dev/null || { echo "harness.json을 읽지 못했습니다" >&2; exit 2; }

# ---- 대상 ----
TARGETS=()
if [[ -e "$ROOT/$TARGET_IN" ]]; then TARGETS=("$TARGET_IN")
elif [[ "$TARGET_IN" == *,* ]]; then IFS=',' read -r -a TARGETS <<< "$TARGET_IN"
else read -r -a TARGETS <<< "$TARGET_IN"; fi
for i in "${!TARGETS[@]}"; do
  x="${TARGETS[$i]}"; x="${x#"${x%%[![:space:]]*}"}"; x="${x%"${x##*[![:space:]]}"}"; x="${x#"$ROOT"/}"; while [[ "$x" == ./* ]]; do x="${x#./}"; done; x="${x%/}"; TARGETS[$i]="$x"
  [[ "$x" != /* && "$x" != *..* ]] || { echo "대상은 저장소 안의 상대 경로로 적으세요: $x" >&2; exit 2; }
  git -C "$ROOT" cat-file -e "HEAD:./$x" 2> /dev/null || { echo "커밋된 대상이 아닙니다: $x (커밋한 뒤 다시 실행하세요)" >&2; exit 2; }
done
DIRTY="$(git -C "$ROOT" -c core.quotepath=false status --porcelain -- "${TARGETS[@]}")"
[[ -z "$DIRTY" ]] || { echo "대상에 커밋 안 된 변경이 있습니다. 커밋한 뒤 다시 실행하세요:" >&2; echo "$DIRTY" >&2; exit 2; }
TARGET="$(IFS=','; echo "${TARGETS[*]}")"

# ---- 재확인 입력 ----
if [[ "$LENS" == 재확인 ]]; then
  FIXED="${3:?재확인은 고친 지적 파일이 필요합니다}"; BASE_COMMIT="${4:?재확인은 고치기 전 커밋이 필요합니다}"
  EXTRA=""
  [[ "$FIXED" = /* ]] || FIXED="$ROOT/$FIXED"
  [[ -s "$FIXED" ]] || { echo "고친 지적 파일이 없거나 비었습니다: $FIXED" >&2; exit 2; }
  BASE_COMMIT="$(git -C "$ROOT" rev-parse --verify -q "$BASE_COMMIT^{commit}")" || { echo "없는 커밋: $4" >&2; exit 2; }
fi

# ---- 복사본 ----
WORK="$(mktemp -d)"; COPY="$WORK/repo"; mkdir -p "$COPY"
trap 'rm -rf "${WORK:?}"' EXIT
GIT_INDEX_FILE="$WORK/index" git -C "$ROOT" read-tree HEAD
GIT_INDEX_FILE="$WORK/index" git -C "$ROOT" checkout-index -a --prefix="$COPY/"
keep() { local t; for t in "${TARGETS[@]}"; do [[ "$t" == "$1" || "$t" == "$1"/* ]] && return 0; done; return 1; }
for d in .claude/handoff .claude/reviews .claude/state; do
  if keep "$d"; then  # 대상으로 준 것만 남긴다
    [[ " ${TARGETS[*]} " == *" $d "* ]] && continue
    mkdir -p "$WORK/keep"
    for t in "${TARGETS[@]}"; do [[ "$t" == "$d"/* ]] && { mkdir -p "$WORK/keep/$(dirname "$t")"; cp -R "$COPY/$t" "$WORK/keep/$t"; }; done
    rm -rf "${COPY:?}/$d"; cp -R "$WORK/keep/." "$COPY/"
  else rm -rf "${COPY:?}/$d"; fi
done
find "$COPY" \( -name '.env' -o -name '.env.*' \) ! -name '.env.example*' -type f -delete
rm -f "$WORK/index"
if [[ "$LENS" == 재확인 ]]; then
  mkdir -p "$COPY/재확인"; cp "$FIXED" "$COPY/재확인/고친지적.md"
  git -C "$ROOT" diff "$BASE_COMMIT" HEAD -- "${TARGETS[@]}" > "$COPY/재확인/바뀐것.diff"
  [[ -s "$COPY/재확인/바뀐것.diff" ]] || { echo "그 커밋 뒤로 대상이 바뀌지 않았습니다" >&2; exit 2; }
fi

case "$LENS" in
  문서) CHECK="[요구사항]
1. 고객 원문과 어긋나거나 빠진 요구사항 (원문 줄을 인용)
2. 데이터에 관한 주장(건수·비율·형식)이 실제 데이터와 맞는지 — python3로 직접 계산해서 확인
3. 고객 확인 없이 확정한 사항(답변끼리 다른데 한쪽이 우선이라고 정한 것 포함), 빠진 질문, 업무 해석이 가정으로 처리된 것
4. 모호한 점과 해석이 둘 이상인 점이 남았는지
[설계]
5. 요구사항과 설계가 어긋나거나 빠진 곳, 문서끼리의 모순
6. 기술 사실의 정확성(버전은 설계.md에 적힌 것 기준). 확신이 없으면 '확인 필요'로 표시
7. 검수 시나리오를 이 설계로 통과할 수 있는지
[검수 시나리오 — 시험하는 담당(qa)이 이것만 보고 시험한다]
8. 요구사항.md의 검수 시나리오에서 빠지거나 흐린 것: 경계값(같음·넘음), 역할마다 막혀야 할 것, 오류 처리(상태 코드·오류 코드·문구·화면 동작), 중복 제출·동시 요청, 빈 데이터.
   이 항목만은 빠진 시나리오를 '전제 / 단계 / 기대값'으로 구체적으로 적어라(그것이 지적 내용이다). 기대값은 요구사항·설계에 있는 값만 쓰고, 없으면 지어내지 말고 '확인 필요'에 적어라." ;;
  구현) CHECK="[코드]
1. 버그와 예외 처리 누락 (재현 입력과 함께)
2. 요구사항·설계와 다른 동작
3. 테스트가 실제로 검증하는 것과 빠진 경우
[보안]
4. 권한 우회 경로와 입력 검증 누락 (공격 순서를 구체적으로)
5. 인증·세션 처리 (있는 경우)
6. 비밀번호·접속 정보 노출 (코드, 설정, 문서, 커밋 대상)"
    SRCS=()   # 대상 가운데 고객 원문·답의 글 사본(harness.json source_files)
    while IFS= read -r s; do
      while [[ "$s" == ./* ]]; do s="${s#./}"; done; s="${s%/}"; [[ -n "$s" ]] || continue
      for t in "${TARGETS[@]}"; do [[ "$t" == "$s" || "$t" == "$s"/* || "$s" == "$t"/* ]] && { SRCS+=("$s"); break; }; done
    done < <(jq -r '.source_files // [] | .[]' "$HC")
    for s in ${SRCS[@]+"${SRCS[@]}"}; do
      git -C "$ROOT" cat-file -e "HEAD:./$s" 2> /dev/null || { echo "원문 대조에 쓸 파일이 커밋돼 있지 않습니다: $s (harness.json source_files를 고치거나 커밋한 뒤 다시 실행하세요)" >&2; exit 2; }
      [[ -z "$(git -C "$ROOT" status --porcelain -- "$s")" ]] || { echo "원문 대조에 쓸 파일에 커밋 안 된 변경이 있습니다: $s (커밋한 뒤 다시 실행하세요)" >&2; exit 2; }
    done
    if (( ${#SRCS[@]} )); then CHECK="$CHECK
[원문 대조]
7. 고객 원문·답 파일($(IFS=','; echo "${SRCS[*]}"))에 적힌 요구와 답마다 구현과 시험 근거가 있는지. 빠지거나 다르게 만든 것을 원문 파일:줄과 코드 위치로 적어라."; fi ;;
  재확인) CHECK="재확인/고친지적.md의 지적을 하나씩, 재확인/바뀐것.diff와 지금 코드를 열어 확인하라.
1. 지적마다 '고쳐짐' / '안 고쳐짐' / '알 수 없음' 중 하나로 판정하고 근거(파일:줄)를 적어라.
2. 바뀐 줄 때문에 새로 생긴 문제만 '새 문제'로 적어라. 바뀌지 않은 곳은 검토하지 마라." ;;
  인계) CHECK="너는 이 프로젝트를 처음 맡은 새 세션이다. 대상 인계 파일과, 그 파일이 직접 가리키는 문서만 읽고 아래에 답하라.
1. 지금 프로젝트는 어느 단계이고 무엇이 끝났나?
2. 다음에 할 첫 행동은 정확히 무엇인가? (파일·명령 수준으로)
3. 하지 말아야 할 것, 이미 실패한 방법은?
4. 사용자 결정을 기다리는 것은?
5. 마감은 언제이고 그때까지 무엇을 내야 하나?
6. 고객과 주고받을 것은?
답하지 못했거나 추측해야 했던 항목을 [중요]로 지적하라. 오래됐거나 서로 맞지 않는 정보도 지적하라." ;;
  *) CHECK="1. 사실 오류 2. 내부 모순 3. 빠진 것 4. 초보자가 읽기 어려운 곳" ;;
esac

# python3는 임의 명령을 실행할 수 있으므로(subprocess 등) 데이터 계산이 필요한 '문서' 관점에서만 허용한다.
ALLOW=("Read" "Grep" "Glob" "Bash(wc:*)" "Bash(ls:*)" "Bash(head:*)")
[[ "$LENS" = "문서" ]] && ALLOW+=("Bash(python3:*)")
BASH_ALLOWED="wc, ls, head"; [[ "$LENS" = "문서" ]] && BASH_ALLOWED="wc, ls, head, python3"

# ---- 뒤에서 돌리고 기다린다 (Bash 한 번의 시간 제한 10분을 넘는 검토도 끝까지 가게) ----
# 결과 파일명이 OS 한도(255바이트, 한글은 3바이트/자)를 넘지 않게 60바이트를 넘으면 앞부분 + 해시로 줄인다
NAME="$(python3 -I - "${TARGETS[@]}" <<'PYEOF'
import hashlib, os, sys
raw = "+".join(os.path.basename(x).replace(" ", "_").replace("/", "_") for x in sys.argv[1:])
if len(raw.encode("utf-8")) <= 60:
    print(raw)
else:
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:6]
    out, used = [], 0
    for ch in raw:
        b = len(ch.encode("utf-8"))
        if used + b > 50: break
        out.append(ch); used += b
    print("".join(out).rstrip("+_-") + "_" + h)
PYEOF
)"
ID="$(date +%Y%m%d-%H%M%S)_$$"; J="$JOBS/$ID"
mkdir -p "$J" "$ROOT/.claude/reviews"; echo "$LENS" > "$J/lens"
declare -p ROOT HC USAGE_LOG TO LENS TARGET TARGETS EXTRA CHECK ALLOW BASH_ALLOWED CHAIN WORK COPY NAME ID > "$J/env"
trap - EXIT  # 복사본은 이제 작업이 지운다
perl -e 'use POSIX qw(setsid); setsid(); exec @ARGV' bash "$SELF" --run "$J" < /dev/null > "$J/log" 2>&1 &
echo $! > "$J/pid"
wait_job "$J"
