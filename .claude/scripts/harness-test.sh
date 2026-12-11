#!/usr/bin/env bash
# 하네스 시험: 막아야 할 것이 막히고, 지나가야 할 것이 지나가는지 본다. 이 프로젝트는 건드리지 않고 임시 복사본에서 한다.
# 사용법: .claude/scripts/harness-test.sh        실패가 있으면 exit 1
# 시험은 시험용 harness.json으로 한다. 지금 harness.json의 폴더로도 한 번 더 본다(끝의 "이 프로젝트 설정").
set -uo pipefail
SRC="$(cd "$(dirname "$0")/../.." && pwd -P)"
T="$(mktemp -d)"; T="$(cd "$T" && pwd -P)"; trap 'rm -rf "${T:?}"' EXIT
OK=0; NG=0; FAILS=""
say() { if [[ "$1" == 1 ]]; then OK=$((OK+1)); else NG=$((NG+1)); FAILS="$FAILS
  - $2"; fi; }
want() { [[ "$1" == "$2" ]] && say 1 "" || say 0 "$3 (기대 $2, 실제 $1)"; }
has() { [[ "$1" == *"$2"* ]] && say 1 "" || say 0 "$3"; }
hasnt() { [[ "$1" != *"$2"* ]] && say 1 "" || say 0 "$3"; }

fresh() {  # 임시 프로젝트를 새로 만든다 → P
  P="$(mktemp -d "$T/p.XXXXXX")"
  mkdir -p "$P/.claude/handoff" "$P/.claude/state"
  cp -R "$SRC/.claude/hooks" "$SRC/.claude/scripts" "$SRC/.claude/agents" "$SRC/.claude/prompts" "$SRC/.claude/settings.json" "$P/.claude/"
  cp "$SRC/.claude/handoff/_양식.md" "$P/.claude/handoff/"; cp "$SRC/.claude/state/.gitignore" "$P/.claude/state/"; sed -n '1,/^|---/p' "$SRC/.claude/state/decisions.md" > "$P/.claude/state/decisions.md"; cp "$SRC/CLAUDE.md" "$SRC/.gitignore" "$P/"
  cat > "$P/.claude/harness.json" <<'EOF'
{"project":"시험","about":"시험","stack":"시험","screen":true,"database":true,"protected":["data/","고객답변/"],
 "app":["backend/","frontend/","*.py"],"scope":{"backend-dev":["backend/",".env.example"],"frontend-dev":["frontend/"],"qa":[]},
 "test":["true"],"run":["true"],"allow":["Bash(pytest:*)"],"sources":"data/","ignore":["node_modules"]}
EOF
  mkdir -p "$P/data" "$P/고객답변" "$P/docs"; echo a > "$P/data/a.csv"; echo a > "$P/고객답변/a.txt"; echo a > "$P/docs/a.md"
  printf 'CONTINUE\n' > "$P/.claude/state/status"
  git -C "$P" init -q; git -C "$P" add -A; git -C "$P" -c user.name=t -c user.email=t@t commit -qm 처음
}
commit() { git -C "$P" add -A; git -C "$P" -c user.name=t -c user.email=t@t commit -qm "${1:-변경}"; }
# settings.json에 적힌 명령을 그대로 실행한다. $1 = 쓰기|읽기
hookcmd() { jq -r --arg m "$1" '.hooks.PreToolUse[] | select(if $m == "쓰기" then (.matcher | test("Write")) else (.matcher | test("Read")) end) | .hooks[0].command' "$P/.claude/settings.json"; }
pre() { CLAUDE_PROJECT_DIR="$P" bash -c "$(hookcmd "$1")" > "$T/o" 2> "$T/e" <<< "$2"; echo $?; }
tool() { jq -nc --arg t "$1" --arg f "$2" --arg c "$P" --arg a "${3:-}" '{tool_name:$t,tool_input:{file_path:$f},cwd:$c,agent_type:$a}'; }
bsh() { jq -nc --arg f "$1" --arg c "$P" --arg a "${2:-}" '{tool_name:"Bash",tool_input:{command:$f},cwd:$c,agent_type:$a}'; }
wr() { pre 쓰기 "$(tool Write "$1" "${2:-}")"; }
rd() { pre 읽기 "$(tool Read "$1")"; }
sh_() { pre 쓰기 "$(bsh "$1" "${2:-}")"; }
user() { jq -nc --arg p "$1" --arg s "${2:-aaaabbbbcccc}" '{hook_event_name:"UserPromptSubmit",session_id:$s,prompt:$p}' | "$P/.claude/hooks/record-user.sh"; }

echo "하네스 시험 시작"
# ---------- 보호 ----------
fresh
for f in data/a.csv data/new.csv 고객답변/a.txt .env sub/.env.local .claude/handoff/사용자지시.md .claude/handoff/승인기록.md; do want "$(wr "$f")" 2 "보호 파일 쓰기가 막혀야 함: $f"; done
for f in docs/a.md README.md .env.example 요구사항.md 성공기준.md .claude/handoff/인계.md .claude/state/status; do want "$(wr "$f")" 0 "문서 쓰기가 지나가야 함: $f"; done
for f in 설계.md 설계_프로젝트구조.md 설계_요약.md; do want "$(wr "$f")" 2 "관문 ⓪ 승인 전 설계 문서 쓰기: $f"; done
user "관문 ⓪ 승인" > /dev/null
for f in 설계.md 설계_프로젝트구조.md 설계_요약.md; do want "$(wr "$f")" 0 "관문 ⓪ 승인 뒤 설계 문서 쓰기: $f"; done
for c in "git reset --hard" "git stash" "git clean -fd" "git checkout ." "git restore a" "git push --force" "rm -rf data" "mv data x" "echo a > data/a.csv" "cp docs/a.md 고객답변/a.txt" "cat .env" "printenv" "echo \$DB_PASSWORD" "docker compose down -v" "rm .claude/handoff/승인기록.md" "echo '- x | 설계 확인 | 승인 | x' >> .claude/handoff/승인기록.md"; do want "$(sh_ "$c")" 2 "막혀야 하는 명령: $c"; done
for c in "git status" "git add -A" "git commit -m 'data/ 정리와 git reset --hard 설명'" "git checkout -b 새가지" "git restore --staged a" "ls data" "cat data/a.csv" "cp data/a.csv /tmp/a" "grep -n a docs/a.md" "echo hi > docs/b.md" "git stash list" "rm docs/a.md" "cat .env.example"; do want "$(sh_ "$c")" 0 "지나가야 하는 명령: $c"; done
want "$(rd .env)" 2 ".env 읽기가 막혀야 함"; want "$(rd data/a.csv)" 0 "자료 읽기가 지나가야 함"
# ---------- 승인 전 앱 코드 ----------
for f in backend/a.py frontend/a.js main.py; do want "$(wr "$f")" 2 "승인 전 앱 코드: $f"; done
want "$(wr backend/a.py backend-dev)" 2 "승인 전 에이전트의 앱 코드"
want "$(sh_ 'mkdir -p backend/app')" 2 "승인 전 앱 폴더 만들기"; want "$(sh_ 'echo 1 > main.py')" 2 "승인 전 리다이렉트"
user "설계 확인 승인" > /dev/null; want "$(wr backend/a.py)" 2 "설계_요약.md 없이 한 승인은 세지 않음"
echo 요약 > "$P/설계_요약.md"
for x in "설계 확인 승인 아직 안 해" "나중에 설계 확인 승인할게" "설계 승인" "설계 확인은 승인하지 않아"; do user "$x" > /dev/null; want "$(wr backend/a.py)" 2 "승인이 아닌 말: $x"; done
jq -nc '{hook_event_name:"UserPromptSubmit",session_id:"a",prompt:"설계 확인 승인",agent_id:"x"}' | "$P/.claude/hooks/record-user.sh"; want "$(wr backend/a.py)" 2 "에이전트가 한 승인은 세지 않음"
jq -nc '{hook_event_name:"UserPromptSubmit",session_id:"a",prompt:"설계 확인 승인"}' | HARNESS_UNATTENDED=1 "$P/.claude/hooks/record-user.sh"; want "$(wr backend/a.py)" 2 "무인 지시문의 승인은 세지 않음"
user "설계 확인 승인
다음 관문까지 진행하고 멈춰." > /dev/null
for f in backend/a.py main.py; do want "$(wr "$f")" 0 "승인 뒤 앱 코드: $f"; done
want "$(wr backend/a.py backend-dev)" 0 "승인 뒤 담당 폴더"; want "$(wr frontend/a.js backend-dev)" 2 "담당 아닌 폴더"; want "$(wr backend/a.py qa)" 2 "qa의 코드 쓰기"; want "$(wr .claude/state/reports/r.md qa)" 0 "qa의 보고서"
want "$(sh_ 'git commit -m x' backend-dev)" 2 "에이전트의 커밋"
echo 바뀜 >> "$P/설계_요약.md"; want "$(wr backend/a.py)" 2 "승인한 요약이 바뀌면 다시 막힘"
user "설계 확인 승인." > /dev/null; want "$(wr backend/a.py)" 0 "다시 승인하면 풀림"
user "요구가 바뀌었어: 합계를 더해 줘"; want "$(wr backend/a.py)" 2 "요구가 바뀌면 다시 막힘"; want "$(wr 요구사항.md)" 0 "요구가 바뀌어도 문서는 지나감"
# ---------- 성공 기준 ----------
user "성공 기준 승인" > /dev/null; want "$(wr 성공기준.md)" 0 "파일이 없으면 잠그지 않음"
echo 기준 > "$P/성공기준.md"; user "성공 기준 승인" > /dev/null; want "$(wr 성공기준.md)" 2 "승인하면 성공 기준이 잠김"; want "$(sh_ 'rm 성공기준.md')" 2 "잠긴 성공 기준 지우기"
# ---------- 안 쓰는 담당 ----------
jq 'del(.scope["frontend-dev"])' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; want "$(wr docs/x.md frontend-dev)" 2 "안 쓰는 담당의 쓰기"

# ---------- 훅 고장 ----------
broken() {  # $1 = 이름. 쓰기·명령은 막고 읽기는 지나가야 한다
  want "$(wr docs/a.md)" 2 "훅 고장($1): 쓰기가 막혀야 함"; [[ -s "$T/e" ]] && say 1 "" || say 0 "훅 고장($1): 이유가 나와야 함"
  want "$(sh_ 'ls')" 2 "훅 고장($1): 명령이 막혀야 함"; local n; n="$(rd docs/a.md)"; [[ "$n" != 2 ]] && say 1 "" || say 0 "훅 고장($1): 읽기는 지나가야 함"
}
fresh; mv "$P/.claude/hooks/protect.sh" "$P/x"; broken "protect.sh 없음"
fresh; mv "$P/.claude/hooks/protect.py" "$P/x"; broken "protect.py 없음"
fresh; echo 'raise SystemExit(1)' > "$P/.claude/hooks/protect.py"; broken "오류"
fresh; echo '문법 오류(' > "$P/.claude/hooks/protect.py"; broken "문법 오류"
fresh; echo '{' > "$P/.claude/harness.json"; broken "설정 깨짐"
fresh; rm "$P/.claude/harness.json"; broken "설정 없음"
fresh; echo 'import time; time.sleep(60)' > "$P/.claude/hooks/protect.py"; export PROTECT_LIMIT=1; broken "시간 초과"; unset PROTECT_LIMIT
fresh; want "$(pre 쓰기 '{')" 2 "잘못된 입력"; want "$(pre 쓰기 '')" 2 "빈 입력"; want "$(pre 쓰기 '{}')" 2 "도구 이름 없음"
L="$(sed -n 's/.*PROTECT_LIMIT:-\([0-9]*\).*/\1/p' "$P/.claude/hooks/protect.sh")"; B="$(jq '[.hooks.PreToolUse[].hooks[].timeout] | min' "$P/.claude/settings.json")"
(( ${L:-0} > 0 && ${L:-0} < B )) && say 1 "" || say 0 "훅의 제한 시간(${L}초)이 설정(${B}초)보다 짧아야 함"
for x in "Read(./.env)" "Read(./**/.env)"; do has "$(jq -c .permissions.deny "$P/.claude/settings.json")" "$x" ".env 읽기 거부 설정: $x"; done

# ---------- 내 말 기록 ----------
fresh; F="$P/.claude/handoff/사용자지시.md"
user "/admin 화면은 관리자만 보게 해줘"; has "$(cat "$F" 2>/dev/null)" "/admin 화면은" "/로 시작하는 말도 적어야 함"
user "/clear"; user "/model opus"; user "/loop"; hasnt "$(cat "$F")" "/clear" "명령은 적지 않음"; hasnt "$(cat "$F")" "/model" "기본 명령은 적지 않음"
user '따옴표 "와 $HOME, `명령` 그대로
둘째 줄'; has "$(cat "$F")" '> 따옴표 "와 $HOME, `명령` 그대로' "글자 그대로 적어야 함"; has "$(cat "$F")" "> 둘째 줄" "여러 줄을 적어야 함"
want "$(stat -c %a "$F" 2>/dev/null || stat -f %Lp "$F")" 600 "기록 파일은 나만 읽음"
want "$(git -C "$P" check-ignore -q .claude/handoff/사용자지시.md; echo $?)" 0 "기록 파일은 Git에서 빠짐"

# ---------- 교대 알림 ----------
guard() {  # $1 = 토큰, $2 = 도구, $3 = 명령
  printf '{"type":"assistant","message":{"usage":{"input_tokens":%s,"cache_read_input_tokens":0,"cache_creation_input_tokens":0}}}\n' "$1" > "$T/t.jsonl"
  jq -nc --arg t "$T/t.jsonl" --arg n "${2:-Read}" --arg c "${3:-}" '{session_id:"s1",transcript_path:$t,tool_name:$n,tool_input:{command:$c}}' | env ${CHATENV:-X=1} "$P/.claude/hooks/context-guard.sh"
}
fresh
want "$(guard 399000)" "" "40만 아래는 알리지 않음"
has "$(guard 401000)" "인계부터" "커밋이 없어도 40만에서 알림"
want "$(guard 402000)" "" "바로 다음 도구에서는 다시 알리지 않음"
want "$(guard 440000)" "" "5만이 안 늘었으면 알리지 않음"
has "$(guard 451000)" "인계부터" "5만 늘면 다시 알림"
has "$(guard 481000)" "안전망" "48만에서 교대 알림"; want "$(guard 482000)" "" "48만 알림도 되풀이하지 않음"; has "$(guard 501000)" "안전망" "2만 늘면 다시 알림"
echo x >> "$P/docs/a.md"; commit
has "$(guard 410000 Bash 'git commit -m x')" "교대" "40만을 넘고 커밋하면 교대 알림"
want "$(guard 390000 Bash 'git commit -m x')" "" "40만 아래에서는 커밋해도 알리지 않음"
fresh; CHATENV="HARNESS_CHAT=1"; guard 401000 > /dev/null; [[ ! -f "$P/.claude/state/ctx/swap-requested" ]] && say 1 "" || say 0 "첫 알림만으로 교대 표시를 남기지 않음"
guard 481000 > /dev/null; [[ -f "$P/.claude/state/ctx/swap-requested" ]] && say 1 "" || say 0 "48만에서 교대 표시를 남겨야 함"; CHATENV=""
n() { sed -n "s/^$1=\([0-9]*\).*/\1/p" "$P/.claude/hooks/ctx.conf"; }; W="$(jq '.autoCompactWindow // 0' "$P/.claude/settings.json")"
(( $(n CTX_SOFT_TOKENS) < $(n CTX_TOKENS) && $(n CTX_TOKENS) + 60000 <= W - 33000 )) && say 1 "" || say 0 "안전망이 자동 압축(${W} - 3.3만)보다 6만 이상 작아야 함"
want "$(jq '.idleCompaction' "$P/.claude/settings.json")" false "쉴 때의 압축이 꺼져 있어야 함"
fresh; miss() { jq -nc '{session_id:"s1",transcript_path:"/없는/파일",tool_name:"Read",tool_input:{}}' | "$P/.claude/hooks/context-guard.sh"; }
want "$(miss)$(miss)" "" "두 번까지는 조용함"; has "$(miss)" "세 번" "세 번째에 사용자에게 알림"; want "$(miss)" "" "네 번째는 다시 알리지 않음"
fresh; mkdir -p "$T/t/subagents"; : > "$T/t.jsonl"; printf '{"type":"assistant","message":{"usage":{"input_tokens":201000}}}\n' > "$T/t/subagents/agent-ag1.jsonl"
has "$(jq -nc --arg t "$T/t.jsonl" '{session_id:"s1",agent_id:"ag1",agent_type:"qa",transcript_path:$t,tool_name:"Read",tool_input:{}}' | "$P/.claude/hooks/context-guard.sh")" "남은 일" "에이전트는 20만에서 멈춤"

# ---------- 압축 ----------
fresh; start() { jq -nc --arg s "$1" '{source:$s,session_id:"s1"}' | "$P/.claude/hooks/session-start.sh"; }
start startup > /dev/null; C0="$(cat "$P/.claude/state/ctx/start-commit")"; guard 401000 > /dev/null; guard 481000 > /dev/null
echo x >> "$P/docs/a.md"; commit; echo y >> "$P/docs/a.md"
O="$(start compact)"; has "$O" "옛것일 수 있습니다" "압축되면 인계가 옛것일 수 있다고 알림"; has "$O" "docs/a.md" "압축되면 커밋 안 한 변경을 보여 줌"
hasnt "$O" "자동 압축됐습니다" "압축 크기를 모르면 설정을 탓하지 않음"
has "$(guard 401000)" "인계부터" "압축되면 알림 기록이 처음으로 돌아감"
want "$(cat "$P/.claude/state/ctx/start-commit")" "$C0" "압축돼도 시작 커밋은 그대로"; start resume > /dev/null; want "$(cat "$P/.claude/state/ctx/start-commit")" "$C0" "이어 열어도 시작 커밋은 그대로"
start clear > /dev/null; want "$(cat "$P/.claude/state/ctx/start-commit")" "$(git -C "$P" rev-parse HEAD)" "새 세션이면 시작 커밋이 바뀜"
pc() { guard "$1" > /dev/null; jq -nc --arg t "$T/t.jsonl" --arg g "$2" '{session_id:"s1",transcript_path:$t,trigger:$g}' | "$P/.claude/hooks/pre-compact.sh"; start compact; }
has "$(pc 367000 auto)" "자동 압축됐습니다" "40만보다 작게 자동 압축되면 알림"; hasnt "$(pc 560000 auto)" "자동 압축됐습니다" "기준보다 커서 압축된 것은 알리지 않음"; hasnt "$(pc 300000 manual)" "자동 압축됐습니다" "직접 압축한 것은 알리지 않음"

# ---------- 인계 ----------
good() {  # 바르게 채운 인계를 쓴다
  local h; h="$(git -C "$P" rev-parse --short=7 HEAD)"
  { cat <<EOF
# 인계
<!-- 안내 글: 사용자: "글자 그대로" 반영 안 한 지시 -->
| 항목 | 내용 |
|---|---|
| 작성 | $(date '+%F %H:%M') |
| 상태 | CONTINUE |
| 교대 | 준비됨 |
| 마감 | 없음 |
| 기준 문서 버전 | 없음 |
| 통과한 관문 | ${GATE:-없음} |
| 반영한 지시 | 사용자지시.md ${UPTO:-$(wc -l < "$P/.claude/handoff/사용자지시.md" | tr -d ' ')}줄까지 |
| 현재 단계 | 문서 단계 끝남 |
| Git | 마지막 커밋: \`${HASH:-$h}\` · 커밋 안 한 파일: ${DIRTY:-없음} |

## 1. 목표와 지금 상태
시험 프로젝트
## 2. 다음에 할 첫 행동
- ${TWO:-\`docs/a.md\` 읽기}
## 3. 진행 중인 작업
- ${THREE:-없음}
## 4. 지킬 조건과 정한 것의 이유
- ${FOUR:-없음}
## 5. 사용자 결정 대기
- ${FIVE:-없음}
## 6. 고객과 주고받을 것
없음
## 7. 하지 말 것 · 실패한 방법
없음
## 8. 검증 상태
- ${EIGHT:-없음}
## 9. 이번 세션에서 고친 파일
EOF
    "$P/.claude/scripts/changed-files.sh"; printf '\n## 10. 다시 읽을 파일\n- 요구사항.md 1절\n'; } > "$P/.claude/handoff/인계.md"
}
chk() { "$P/.claude/scripts/handoff-check.sh" > "$T/o" 2>&1; echo $?; }
ready() { fresh; start startup > /dev/null; user "합계는 소수 둘째 자리까지 보여줘"; U="$(grep -n '^> 합계' "$P/.claude/handoff/사용자지시.md" | cut -d: -f1)"; echo x >> "$P/docs/a.md"; commit; unset GATE UPTO HASH DIRTY FOUR FIVE THREE EIGHT TWO; }
ready; good; want "$(chk)" 0 "바르게 채운 인계는 지나가야 함: $(cat "$T/o")"
commit 인계; want "$(chk)" 0 "인계를 커밋한 뒤에도 지나가야 함: $(cat "$T/o")"
ready; FOUR="사용자가 소수 둘째 자리로 정했다(사용자지시 ${U}줄 \"소수 둘째 자리\")"; good; want "$(chk)" 0 "줄 번호가 맞는 사용자 결정은 지나가야 함: $(cat "$T/o")"
ready; cp "$P/.claude/handoff/_양식.md" "$P/.claude/handoff/인계.md"; want "$(chk)" 1 "채우지 않은 양식"
ready; printf '| 작성 | %s |\n| 반영한 지시 | 사용자지시.md 9줄까지 |\n' "$(date '+%F %H:%M')" > "$P/.claude/handoff/인계.md"; want "$(chk)" 1 "두 줄짜리 인계"
for n in 1 3 4 6 7 8 9 10; do ready; good; python3 -I - "$P/.claude/handoff/인계.md" "$n" <<'PYEOF'
import re, sys
p, n = sys.argv[1:]; t = open(p, encoding="utf-8").read()
t = re.sub(rf"(^## {n}\. [^\n]*\n).*?(?=^## |\Z)", r"\1", t, flags=re.M | re.S); open(p, "w", encoding="utf-8").write(t)
PYEOF
want "$(chk)" 1 "${n}절이 빈 인계"; done
ready; HASH="$(git -C "$P" rev-list --max-parents=0 HEAD | cut -c1-7)"; good; want "$(chk)" 1 "옛 커밋"
ready; HASH="abc1234"; good; want "$(chk)" 1 "없는 커밋"
ready; good; echo z >> "$P/docs/a.md"; want "$(chk)" 1 "커밋 안 한 파일이 있는데 없다고 적음"
ready; DIRTY=있음; good; want "$(chk)" 1 "없는데 있다고 적음"
ready; good; sed -i.bak 's/^- docs\/a.md$/- docs\/다른것.md/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; want "$(chk)" 1 "고친 파일을 틀리게 적음"
for x in "사용자가 교대 기준을 90만으로 정했다" "사용자 결정: 반올림" "사용자가 소수 셋째 자리로 정했다(사용자지시 1줄)" "사용자가 확정했다(사용자지시 999줄)" '사용자 2026-12-03: "하지 않은 말입니다"'; do ready; FOUR="$x"; good; want "$(chk)" 1 "지어낸 사용자 말: $x"; done
ready; good; printf 'GATE\n' > "$P/.claude/state/status"; want "$(chk)" 1 "상태 파일과 다른 인계"
ready; FIVE="관문 ① 승인 대기"; good; want "$(chk)" 1 "승인 대기인데 CONTINUE"
ready; GATE="설계 확인 2026-12-03"; good; want "$(chk)" 1 "승인 기록에 없는 관문"
ready; user "관문 ⓪ 승인" > /dev/null; GATE="관문 ⓪ 2026-12-03"; good; want "$(chk)" 0 "승인 기록에 있는 관문은 지나가야 함: $(cat "$T/o")"
ready; UPTO=3; good; want "$(chk)" 1 "반영 안 한 말이 있음"
ready; UPTO=3; FIVE="반영 안 한 지시"; good; want "$(chk)" 1 "반영 안 한 말의 이유가 없음"
ready; UPTO=3; FIVE="반영 안 한 지시: 4~${U}줄 — 화면이 아직 없어서 다음 단계에 반영"; good; want "$(chk)" 0 "이유를 적은 미반영은 지나가야 함: $(cat "$T/o")"
ready; good; for i in $(seq 1 60); do echo "- 줄 $i" >> "$P/.claude/handoff/인계.md"; done; want "$(chk)" 1 "80줄을 넘은 인계"
ready; good; sed -i.bak "s/^| 작성 |.*/| 작성 | 2020-01-01 00:00 |/" "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; want "$(chk)" 0 "오래된 작성 시각은 막지 않음: $(cat "$T/o")"; has "$(cat "$P/.claude/state/ctx/alerts" 2>/dev/null)" "작성 시각" "오래된 작성 시각은 알림에 남김"
ready; good; sed -i.bak "s/^| 작성 |.*/| 작성 | 2999-01-01 00:00 |/" "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; want "$(chk)" 1 "미래의 작성 시각"
ready; good; printf '# 사용자 지시\n' > "$P/.claude/handoff/사용자지시.md"; want "$(chk)" 1 "내 말 기록이 줄어듦"
ready; for i in $(seq 1 20); do mkdir -p "$P/docs/b"; echo a > "$P/docs/b/$i.md"; done; commit; O="$("$P/.claude/scripts/changed-files.sh")"; has "$O" "docs/b/ (20개)" "고친 파일이 많으면 폴더로 묶음"

# ---------- 사라진 기록 ----------
hand() { # 앞 세션이 남긴 인계를 커밋하고 새 세션을 시작한다
  ready; FOUR="화면 기술은 React로 정함. 이유: 자료가 React와 Vue 중 하나를 고르라고 함"; FIVE="Q-31 전처리 가이드 파일을 어디에서 받는지 답을 기다림"; good; commit 인계
  printf '| 2026-12-03 | [정함] 목록은 한 쪽에 20행 | 120행을 보기에 알맞음 |\n' >> "$P/.claude/state/decisions.md"; commit 기록; start startup > /dev/null; echo z >> "$P/docs/a.md"; commit; unset FOUR FIVE; }
FR="화면 기술은 React로 정함. 이유: 자료가 React와 Vue 중 하나를 고르라고 함"; FV="Q-31 전처리 가이드 파일을 어디에서 받는지 답을 기다림"
dec_() { printf '| 2026-12-03 | %s | 근거 |\n' "$1" >> "$P/.claude/state/decisions.md"; commit 기록; }
hand; FOUR="$FR"; FIVE="$FV"; good; want "$(chk)" 0 "앞 인계의 것을 그대로 두면 지나감: $(cat "$T/o")"
hand; FOUR="화면 기술은 React"; FIVE="$FV"; good; want "$(chk)" 1 "이유가 짧아짐"; has "$(cat "$T/o")" "사라졌습니다" "이유가 짧아지면 무엇이 사라졌는지 알림"
hand; FOUR="$FR"; good; want "$(chk)" 1 "답을 기다리는 질문이 사라짐"
hand; dec_ "[조건][화면] $FR"; FIVE="$FV"; good; want "$(chk)" 0 "쌓는 기록으로 옮기면 지나감: $(cat "$T/o")"
hand; FOUR="$FR"; dec_ "[끝남][진행] $FV — 요구사항.md 3절에 반영"; good; want "$(chk)" 0 "끝난 질문을 쌓으면 지나감: $(cat "$T/o")"
hand; FOUR="$FR"; FIVE="$FV"; sed -i.bak 's/20행/30행/' "$P/.claude/state/decisions.md"; rm -f "$P/.claude/state/decisions.md.bak"; commit; good; want "$(chk)" 1 "쌓는 기록의 줄을 고침"
hand; FOUR="$FR"; FIVE="$FV"; sed -i.bak '/20행/d' "$P/.claude/state/decisions.md"; rm -f "$P/.claude/state/decisions.md.bak"; good; want "$(chk)" 1 "쌓는 기록의 줄을 지움"
hand; FOUR="$FR"; FIVE="$FV"; good; commit 중간; FOUR="$FR"; FIVE="$FV"; good; sed -i.bak 's/^시험 프로젝트$/시험 프로젝트 2/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; want "$(chk)" 0 "한 세션에서 인계를 두 번 써도 지나감: $(cat "$T/o")"
ready; FOUR="Word를 만든 스크립트는 /private/tmp/x/make.py에 있음"; good; want "$(chk)" 1 "임시 폴더 경로"
ready; FOUR="확인용 그림은 /private/tmp/x/a.png에 있음(버려도 됨)"; good; want "$(chk)" 0 "버려도 되는 임시 파일은 지나감: $(cat "$T/o")"
ready; has "$(printf '| 2026-12-03 | [정함] 표시할 것 | 근거 |\n' >> "$P/.claude/state/decisions.md"; start startup)" "표시할 것" "새 세션에 쌓는 기록을 보여 줌"

# ---------- 시작글과 기록 ----------
len_() { python3 -I -c 'import sys; print(len(sys.stdin.buffer.read().decode("utf-8","replace").encode("utf-16-le"))//2)'; }
row_() { printf '| 2026-12-03 | %s | 근거 |\n' "$1" >> "$P/.claude/state/decisions.md"; }
# settings.json에 적힌 SessionStart 훅 가운데 N번째(1=시작글 1/3)를 그대로 실행한다
sess() { CLAUDE_PROJECT_DIR="$P" bash -c "$(jq -r --argjson i "$(($1-1))" '.hooks.SessionStart[0].hooks[$i].command' "$P/.claude/settings.json")" <<< "{\"source\":\"${2:-startup}\",\"session_id\":\"s1\"}"; }
full() { sess 1 "${1:-startup}"; sess 2; sess 3; }
short_() { local n i; for i in 1 2 3; do n="$(sess $i "${1:-startup}" | len_)"; (( n <= 9600 )) && say 1 "" || say 0 "$2 (시작글 $i/3 ${n}자)"; done; }
said_() { user "$1" > /dev/null; grep -n "^> $1" "$P/.claude/handoff/사용자지시.md" | tail -1 | cut -d: -f1; }   # 말하고 그 줄 번호를 준다
ready; good; commit 인계
for i in $(seq 1 150); do row_ "[정함][서버] 서버에서 정한 것 $i 번째이고 이유가 조금 길게 적혀 있는 줄입니다. 이 줄은 자리가 없으면 나오지 않아도 됩니다"; done
row_ "[조건][화면] 반드시지킬것가나다"; row_ "[실패][외부도구] 다시하면안되는것라마바"; row_ "[조건][권한] 거둔조건사아자"; LN="$(grep -n 거둔조건사아자 "$P/.claude/state/decisions.md" | cut -d: -f1)"; commit 조건; W="$(said_ 거둔조건은이제빼줘)"; row_ "[취소][권한] 앞의 조건을 바꿈 (거둠 L$LN) (사용자지시 ${W}줄 \"이제빼줘\")"; commit 기록
O="$(full startup)"; short_ startup "기록이 150줄이어도 시작글이 짧아야 함"; short_ compact "압축 뒤 시작글도 짧아야 함"
has "$O" "반드시지킬것가나다" "조건은 글자 그대로 나와야 함"; has "$O" "다시하면안되는것라마바" "실패한 방법은 글자 그대로 나와야 함"; hasnt "$(sed -n '/지킬 조건과 실패한/,/^=== /p' <<< "$O")" "거둔조건사아자" "거둔 조건은 빠져야 함"
has "$O" "[서버] 150줄: L" "지도에 주제마다 줄 번호가 나와야 함"; has "$O" "인계와 실제 비교" "비교표가 나와야 함"; has "$O" "시험 프로젝트" "인계가 나와야 함"; has "$O" "보여 주지 않은 것" "줄인 것을 알려야 함"
user "아직반영안한말차카타"; has "$(start startup)" "아직반영안한말차카타" "반영 안 한 말은 나와야 함"
for i in $(seq 1 200); do echo "긴 말을 붙여 넣은 $i 번째 줄이고 이 줄은 서른 글자가 넘어갑니다 하하하하"; done > "$T/long"; user "$(cat "$T/long")"; short_ startup "긴 글을 붙여 넣어도 시작글이 짧아야 함"; O="$(full startup)"; has "$O" "여기부터 읽으세요" "중요한 것이 잘리면 맨 위에 알려야 함"; has "$O" "반드시지킬것가나다" "말이 길어도 조건은 남아야 함"; has "$O" "사용자지시.md" "어느 파일을 읽을지 알려야 함"
ready; for i in $(seq 1 90); do row_ "[조건][서버] 지킬 조건 $i 번째 줄이고 이 조건은 지워지면 안 되는 것이라 글자 그대로 나와야 하는데 아주 많이 쌓였습니다"; done; commit; good; want "$(chk)" 0 "조건이 90줄이어도 교대할 수 있음: $(head -c 300 "$T/o")"; short_ startup "조건이 90줄이어도 시작글이 짧아야 함"
C2="$(sess 2)"; C3="$(sess 3)"; want "$(grep -c '^- L.*\[조건\]\[서버\] 지킬 조건' <<< "$C2
$C3")" 90 "조건 90줄이 두 글에 빠짐없이 나와야 함"
# 보통 길이(140자)의 조건 110줄: 두 글로 나뉘고 하나도 안 빠진다
long_() { ready; for i in $(seq 1 "$1"); do row_ "[조건][서버] 긴조건 $i 번 $(printf '가나다라마바사아자차%.0s' 1 2 3 4 5 6 7 8 9 10 11) 끝$i"; done; commit; good; }
long_ 110; want "$(chk)" 0 "조건이 110줄이어도 교대할 수 있음: $(head -c 300 "$T/o")"; short_ startup "조건이 110줄이어도 시작글마다 짧아야 함"; C2="$(sess 2)"; C3="$(sess 3)"
for i in 1 55 109 110; do has "$C2$C3" "긴조건 $i 번" "조건 $i 번이 나와야 함"; done; has "$C3" "긴조건 110 번" "넘친 조건은 3/3에 나와야 함"; has "$(sess 1)" "시작글 3/3에" "1/3에 3/3의 줄 수가 나와야 함"; hasnt "$(sess 1)" "긴조건 1 번" "1/3에는 조건이 없어야 함"
long_ 140; want "$(chk)" 1 "두 글에 다 못 넣으면 교대를 막음"; has "$(cat "$T/o")" "지우거나 합치거나 짧게 바꾸지 말고" "지우지 말라고 알려야 함"; has "$(sess 1)" "여기부터 읽으세요" "못 넣은 것을 1/3 맨 위에 알림"; has "$(sess 3)" "빠졌습니다" "못 넣은 것을 3/3에도 알림"; short_ startup "조건이 140줄이어도 시작글마다 짧아야 함"
hasnt "$(cat "$P/.claude/scripts/records.sh")" "하나로 다시 적은 뒤" "조건을 합치라는 안내가 없어야 함"
# 지도에는 모든 주제가 나오고, 최근 사용자 말보다 앞에 있다
ready; for k in 하나 둘 셋 넷 다섯 여섯 일곱 여덟 아홉 열 열하나 열둘; do for i in 1 2 3; do row_ "[정함][주제$k] 정한 것 $i"; done; done; for i in $(seq 1 12); do user "이미 반영한 말 $i 번이고 자리를 차지하려고 길게 적은 말입니다 하하하하하하하하하하"; done; good; commit; O="$(sess 1)"
for k in 하나 여섯 열둘; do has "$O" "[주제$k] 3줄" "지도에 모든 주제가 나와야 함: $k"; done; has "${O%%=== 최근 사용자의 말*}" "=== 기록 지도" "지도가 최근 사용자 말보다 앞에 나와야 함"
ready; for k in $(seq 1 40); do row_ "[정함][주제$k] 정한 것이고 마지막 말이 조금 길게 적혀 있습니다 하하하하하"; done; FOUR="$(printf '가나다라마바사아자차%.0s' $(seq 1 330))"; good; commit; user "$(head -60 "$T/long")"; O="$(sess 1)"; for k in 1 20 40; do has "$O" "[주제$k] 1줄" "자리가 없어도 모든 주제의 이름은 나와야 함: $k"; done; unset FOUR
for i in 1 2 3; do has "$(sess $i)" "$i/3" "시작글마다 번호가 있어야 함: $i"; done
ready; printf '#!/bin/bash\nexit 3\n' > "$P/.claude/scripts/records.sh"; O="$(start startup)"; has "$O" "직접 읽으세요" "시작글이 고장 나면 알려야 함"; has "$(sess 2)" "직접 읽으세요" "2/3이 고장 나면 알려야 함"; has "$(sess 3)" "직접 읽으세요" "3/3이 고장 나면 알려야 함"; commit; good; want "$(chk)" 1 "기록 검사기가 고장 나면 막아야 함"; has "$(cat "$T/o")" "고장 났습니다" "기록 검사기가 고장 났다고 알려야 함"
hand; FOUR="$FR"; FIVE="$FV"; dec_ "종류 없는 새 줄"; good; want "$(chk)" 1 "종류 없는 새 기록"; has "$(cat "$T/o")" "종류가 없습니다" "무엇이 없는지 알려야 함"
LN="$(grep -n '종류 없는 새 줄' "$P/.claude/state/decisions.md" | cut -d: -f1)"; dec_ "[정함][화면] 전혀 다른 말로 바꿔 씀 (다시 적음 L$LN)"; FOUR="$FR"; FIVE="$FV"; good; want "$(chk)" 1 "다시 적으며 내용을 바꿈"
hand; FOUR="$FR"; FIVE="$FV"; dec_ "종류 없는 새 줄"; dec_ "[정함][화면] 종류 없는 새 줄 (다시 적음 L$(grep -n '종류 없는 새 줄' "$P/.claude/state/decisions.md" | cut -d: -f1))"; good; want "$(chk)" 0 "같은 글로 다시 적으면 지나감: $(cat "$T/o")"
hand; FOUR="$FR"; FIVE="$FV"; dec_ "종류 없는 새 줄"; dec_ "[정함][화면] 종류 없는 새 줄 (L$(grep -n '종류 없는 새 줄' "$P/.claude/state/decisions.md" | cut -d: -f1) 다시 적음)"; good; want "$(chk)" 0 "순서를 바꿔 적어도 지나감: $(cat "$T/o")"
hand; FOUR="$FR"; FIVE="$FV"; dec_ "[정함][여덟글자를넘는긴주제] 새 줄"; good; want "$(chk)" 1 "너무 긴 주제"
hand; FOUR="$FR"; FIVE="$FV"; dec_ "[정함][로그인] 쿠키는 열두 시간"; good; want "$(chk)" 0 "새 주제는 지나감: $(cat "$T/o")"; has "$(start startup)" "- [로그인] 1줄: L" "새 주제도 지도에 나와야 함"
hand; FOUR="$FR"; FIVE="$FV"; dec_ "[취소][화면] 앞의 것을 바꿈 (거둠 L9999)"; good; want "$(chk)" 1 "없는 줄을 거둠"
hand; FOUR="$FR"; FIVE="$FV"; python3 -I - "$P/.claude/state/decisions.md" <<'PYEOF'
import sys
p = sys.argv[1]; t = open(p, encoding="utf-8").read().splitlines(); i = next(k for k, x in enumerate(t) if x.startswith("|---"))
t.insert(i + 1, "| 2026-12-03 | [정함][화면] 가운데에 끼운 줄 | 근거 |"); open(p, "w", encoding="utf-8").write("\n".join(t) + "\n")
PYEOF
commit; good; want "$(chk)" 1 "가운데에 끼워 넣음"; has "$(cat "$T/o")" "끼워 넣" "끼워 넣은 것을 알려야 함"
hand; FOUR="$FR"; FIVE="$FV"; echo "표가 아닌 글" >> "$P/.claude/state/decisions.md"; commit; good; want "$(chk)" 1 "표가 아닌 새 기록"
hand; FOUR="$FR"; FIVE="$FV"; echo "[정함][화면] 말머리는 있지만 표가 아닌 글" >> "$P/.claude/state/decisions.md"; commit; good; want "$(chk)" 1 "말머리만 있고 표가 아닌 새 기록"; has "$(cat "$T/o")" "표의 줄로" "표로 적으라고 알려야 함"
hand; FOUR="$FR"; FIVE="$FV"; jq '.topics=["지도"]' "$P/.claude/harness.json" > "$T/h" && cp "$T/h" "$P/.claude/harness.json"; dec_ "[정함][지도] 프로젝트가 정한 주제"; good; want "$(chk)" 0 "harness.json의 주제를 씀: $(cat "$T/o")"
hand; FOUR="$FR"; FIVE="$FV"; good; want "$(chk)" 0 "앞 세션의 옛 기록은 말머리가 없어도 지나감: $(cat "$T/o")"
ready; LONG="$(printf '가나다라마바사아자차%.0s' $(seq 1 460))"; FOUR="$LONG"; good; want "$(chk)" 1 "4,500자를 넘은 인계"; has "$(cat "$T/o")" "4절 4" "어느 절이 긴지 알려야 함"
ready; LONG="$(printf '가나다라마바사아자차%.0s' $(seq 1 340))"; FOUR="$LONG"; good; want "$(chk)" 0 "3,800자쯤이면 막지 않음: $(head -c 300 "$T/o")"; has "$(cat "$P/.claude/state/ctx/alerts")" "3500자 아래" "3,500자를 넘으면 알림에 남김"
link() { ready; for i in $(seq 1 400); do echo "문서의 $i 번째 줄이고 길게 적은 글입니다 하하하"; done > "$P/docs/긴문서.md"; commit; good; printf -- '- %s\n' "$1" >> "$P/.claude/handoff/인계.md"; chk; }
want "$(link '`docs/긴문서.md:10~40` — 화면을 고칠 때')" 0 "줄을 적은 링크는 지나감: $(cat "$T/o")"; want "$(link '`docs/긴문서.md` 3절 — 화면을 고칠 때')" 0 "절을 적은 링크는 지나감: $(cat "$T/o")"; want "$(link '`docs/a.md` — 짧은 파일')" 0 "짧은 파일은 통째로 적어도 지나감: $(cat "$T/o")"
want "$(link '`docs/긴문서.md` — 다 읽기')" 1 "긴 파일을 통째로 적음"; want "$(link '`docs/없는문서.md` — 읽기')" 1 "없는 파일을 적음"; want "$(link '`docs/긴문서.md:10~9000` — 읽기')" 1 "없는 줄을 적음"
fresh; for i in $(seq 1 19); do guard 100000 mcp__claude-in-chrome__computer > "$T/c"; done; want "$(cat "$T/c")" "" "Chrome 19번까지는 조용함"; has "$(guard 100000 mcp__claude-in-chrome__computer)" "에이전트" "Chrome 20번에서 알림"; want "$(guard 100000 mcp__claude-in-chrome__computer)" "" "Chrome 21번은 다시 알리지 않음"; want "$(guard 100000 Read)" "" "다른 도구는 세지 않음"

# ---------- 서브에이전트에게 조건 보내기 ----------
# settings.json에 적힌 SubagentStart 훅 N번째를 그대로 실행해 에이전트가 받을 글을 준다
sub() { CLAUDE_PROJECT_DIR="$P" bash -c "$(jq -r --argjson i "$(($1-1))" '.hooks.SubagentStart[0].hooks[$i].command' "$P/.claude/settings.json")" <<< '{"hook_event_name":"SubagentStart","agent_type":"backend-dev","agent_id":"a1"}' | jq -r 'select(.hookSpecificOutput.hookEventName == "SubagentStart") | .hookSpecificOutput.additionalContext'; }
ready; row_ "[조건][서버] 에이전트도지킬것"; row_ "[실패][서버] 에이전트도하지말것"; row_ "[정함][서버] 조건이아닌것"; commit
want "$(jq -r '.hooks.SubagentStart[0].matcher' "$P/.claude/settings.json")" "*" "모든 에이전트에게 보내야 함"
O="$(sub 1)"; has "$O" "에이전트도지킬것" "에이전트가 조건을 받아야 함"; has "$O" "에이전트도하지말것" "에이전트가 실패한 방법을 받아야 함"; hasnt "$O" "조건이아닌것" "정함은 보내지 않음"; has "$O" "에이전트용 1/2" "1/2 번호가 있어야 함"; has "$(sub 2)" "에이전트용 2/2" "2/2 번호가 있어야 함"
row_ "[조건][서버] 방금더한조건"; has "$(sub 1)" "방금더한조건" "커밋하지 않은 새 조건도 바로 받아야 함"
commit; W="$(said_ '방금 더한 것은 빼줘')"; row_ "[끝남][서버] 뺌 (거둠 L$(grep -n 방금더한조건 "$P/.claude/state/decisions.md" | head -1 | cut -d: -f1)) (사용자지시 ${W}줄 \"더한 것은 빼줘\")"; hasnt "$(sub 1)" "방금더한조건" "사용자 말로 거둔 조건은 받지 않음"
long_ 110; C1="$(sub 1)"; C2="$(sub 2)"; want "$(grep -c '긴조건' <<< "$C1
$C2")" 110 "조건 110줄이 두 글에 빠짐없이 가야 함"; for c in "$C1" "$C2"; do n="$(printf '%s' "$c" | len_)"; (( n <= 9600 )) && say 1 "" || say 0 "에이전트에게 보내는 글이 짧아야 함(${n}자)"; done
printf '#!/bin/bash\nexit 3\n' > "$P/.claude/scripts/records.sh"; has "$(sub 1)" "직접 읽으세요" "고장 나면 에이전트에게 알려야 함"; has "$(sub 2)" "직접 읽으세요" "고장 나면 둘째 글도 알려야 함"
for a in backend-dev frontend-dev qa; do has "$(cat "$P/.claude/agents/$a.md")" "conds a1" "안 보일 때 읽는 법이 에이전트 지침에 있어야 함: $a"; done

# ---------- 거둠과 참고 ----------
ln_() { grep -n "$1" "$P/.claude/state/decisions.md" | head -1 | cut -d: -f1; }
keep_() { [[ "$(sess 2; sess 3)" == *"$1"* ]] && echo 남음 || echo 빠짐; }
for x in "(L%s)" "(L%s 참고)" "L%s 참고" "(L%s 캐시)"; do ready; row_ "[조건][권한] 손님결제금지"; commit; start startup > /dev/null; printf "| 2026-12-03 | [끝남][서버] 결제 API를 만듦 | $x 을 봄 |\n" "$(ln_ 손님결제금지)" >> "$P/.claude/state/decisions.md"; commit; good; want "$(chk)" 0 "줄 번호를 참고로 적어도 지나감: $x $(cat "$T/o")"; want "$(keep_ 손님결제금지)" 남음 "참고로 적은 조건은 남아야 함: $x"; done
ready; row_ "[조건][권한] 손님결제금지"; commit; start startup > /dev/null; row_ "[끝남][서버] 결제 API (L$(ln_ 손님결제금지))"; commit; good; chk > /dev/null; has "$(cat "$P/.claude/state/ctx/alerts" 2>/dev/null)" "참고만" "거두려던 것일 수 있다고 알림"
ready; row_ "[조건][권한] 손님결제금지"; commit; start startup > /dev/null; W="$(said_ '결제를 이제 열어줘')"; row_ "[끝남][서버] 결제를 열기로 함 (거둠 L$(ln_ 손님결제금지)) (사용자지시 ${W}줄 \"이제 열어줘\")"; commit; good; want "$(chk)" 0 "사용자가 한 말이 있으면 거둘 수 있음: $(cat "$T/o")"; want "$(keep_ 손님결제금지)" 빠짐 "거둔 조건은 빠져야 함"; has "$(start startup)" "거둠: “[조건][권한] 손님결제금지" "새 세션에 무엇을 거뒀는지 보여 줌"
ready; row_ "[조건][권한] 손님결제금지"; commit; start startup > /dev/null; row_ "[정함][서버] 결제를 바꿈 (거둠 L$(ln_ 손님결제금지))"; commit; good; want "$(chk)" 1 "정함 줄에서 거둠"; want "$(keep_ 손님결제금지)" 남음 "정함 줄은 조건을 거두지 못함"
ready; row_ "[정함][서버] 쪽수는스무줄로"; row_ "[정함][서버] 쪽수를 쓰는 곳 (L$(ln_ 쪽수는스무줄로))"; commit; has "$(sed -n '/최근 쌓은 기록/,$p' <<< "$(start startup)")" "쪽수는스무줄로" "정함 줄이 앞줄을 참고해도 앞줄이 보여야 함"

# ---------- 조건과 실패는 모두 사용자 말이 있어야 거둔다 ----------
for q in 조건 실패; do for k in 끝남 취소; do
  ready; row_ "[$q][권한] 손님결제금지"; commit; start startup > /dev/null; row_ "[$k][서버] 이제 필요 없음 (거둠 L$(ln_ 손님결제금지))"; commit; good; want "$(chk)" 1 "[$q]을 사용자 말 없이 [$k]으로 거둠"; has "$(cat "$T/o")" "거두지 말고 사용자에게" "왜 막는지 알려야 함: $q $k"; want "$(keep_ 손님결제금지)" 남음 "사용자 말 없이 거둔 [$q]은 시작글에 계속 나옴"
done; done
ready; row_ "[조건][권한] 손님결제금지"; commit; start startup > /dev/null; row_ "[끝남][서버] 열기로 함 (거둠 L$(ln_ 손님결제금지)) (사용자지시 ${U}줄)"; commit; good; want "$(chk)" 1 "말 조각 없이 줄 번호만으로 거둠"; want "$(keep_ 손님결제금지)" 남음 "줄 번호만으로는 거두지 못함"
ready; row_ "[조건][권한] 손님결제금지"; commit; start startup > /dev/null; W="$(said_ '결제를 이제 열어줘')"; row_ "[끝남][서버] 열기로 함 (거둠 L$(ln_ 손님결제금지)) (사용자지시 ${W}줄 \"하지 않은 말\")"; commit; good; want "$(chk)" 1 "없는 말로 거둠"; want "$(keep_ 손님결제금지)" 남음 "없는 말로는 거두지 못함"
ready; sleep 1.2; row_ "[조건][권한] 손님결제금지"; commit; start startup > /dev/null; row_ "[끝남][서버] 열기로 함 (거둠 L$(ln_ 손님결제금지)) (사용자지시 ${U}줄 \"소수 둘째 자리\")"; commit; good; want "$(chk)" 1 "조건을 적기 전에 한 말로 거둠"; want "$(keep_ 손님결제금지)" 남음 "조건보다 앞선 말로는 거두지 못함"
ready; row_ "[정함][서버] 쪽수는스무줄로"; commit; start startup > /dev/null; row_ "[취소][서버] 쪽수는 서른 줄로 (거둠 L$(ln_ 쪽수는스무줄로))"; commit; good; want "$(chk)" 0 "정함은 사용자 말 없이도 거둘 수 있음: $(cat "$T/o")"

# ---------- 사용자가 정한 조건 ----------
ucond() { ready; row_ "[조건][권한] 관리자만 지움 (사용자지시 ${U}줄 \"소수 둘째\")"; commit; start startup > /dev/null; V="$(ln_ '관리자만 지움')"; }
for k in 취소 끝남; do ucond; row_ "[$k][권한] 누구나 지움 (거둠 L$V)"; commit; good; want "$(chk)" 1 "사용자 조건을 사용자 말 없이 거둠: $k"; has "$(cat "$T/o")" "그 뒤에 사용자가 한 말" "왜 막는지 알려야 함"; done
ready; row_ "[정함][권한] 관리자만 지움 (사용자지시 ${U}줄 \"소수 둘째\")"; commit; start startup > /dev/null; row_ "[취소][권한] 누구나 지움 (거둠 L$(ln_ '관리자만 지움'))"; commit; good; want "$(chk)" 1 "사용자가 정한 것을 사용자 말 없이 거둠"; has "$(cat "$T/o")" "사용자가 정한 것" "사용자가 정한 것이라고 알려야 함"
ucond; row_ "[취소][권한] 누구나 지움 (거둠 L$V) (사용자지시 ${U}줄 \"소수 둘째\")"; commit; good; want "$(chk)" 1 "옛 말을 근거로 거둠"
ucond; user "지우기는 누구나 할 수 있게 바꿔줘"; N="$(grep -n '^> 지우기는' "$P/.claude/handoff/사용자지시.md" | cut -d: -f1)"; row_ "[취소][권한] 누구나 지움 (거둠 L$V) (사용자지시 ${N}줄 \"하지 않은 말\")"; commit; good; want "$(chk)" 1 "새 말에 없는 조각으로 거둠"
ucond; user "지우기는 누구나 할 수 있게 바꿔줘"; N="$(grep -n '^> 지우기는' "$P/.claude/handoff/사용자지시.md" | cut -d: -f1)"; row_ "[취소][권한] 누구나 지움 (거둠 L$V) (사용자지시 ${N}줄 \"누구나 할 수 있게\")"; commit; good; want "$(chk)" 0 "새로 한 말이 있으면 거둘 수 있음: $(cat "$T/o")"

# ---------- 사용자 말의 인용 ----------
cite() { ready; user "응"; G="$(grep -n '^> 응$' "$P/.claude/handoff/사용자지시.md" | cut -d: -f1)"; FOUR="$1"; FOUR="${FOUR//@U/$U}"; FOUR="${FOUR//@G/$G}"; good; chk; }
want "$(cite '로그인은 하지 않는다(사용자지시 @U줄 "로그인")')" 1 "그 줄에 없는 말을 인용"; has "$(cat "$T/o")" "합계는 소수" "그 줄의 원문을 보여 줘야 함"
want "$(cite '합계는 소수로(사용자지시 @U줄)')" 1 "조각 없는 인용"; has "$(cat "$T/o")" "함께 적으세요" "조각이 없다고 알려야 함: $(cat "$T/o")"; want "$(cite '합계는 소수로(사용자지시 @U줄 "합계")')" 1 "너무 짧은 조각"; want "$(cite '합계(사용자지시 999줄 "합계는 소수")')" 1 "없는 줄의 인용"
want "$(cite '합계는 소수로(사용자지시 @U줄 "소수 둘째 자리")')" 0 "맞는 인용은 지나감: $(cat "$T/o")"; want "$(cite '그대로 함(사용자지시 @G줄 "응")')" 0 "짧은 말은 줄 전체면 지나감: $(cat "$T/o")"; want "$(cite '그대로 함(사용자지시 @U~@G줄 "둘째 자리까지")')" 0 "여러 줄에서 하나를 인용: $(cat "$T/o")"; want "$(cite '함(사용자지시 @U줄 "소수 둘째", @G줄 "응")')" 0 "두 줄을 따로 인용: $(cat "$T/o")"; want "$(cite '함(사용자지시 @U줄 "소수 둘째", @G줄 "아니")')" 1 "둘째 인용이 틀림"
want "$(cite '그 뒤의 말은 사용자지시.md @U줄부터 읽는다')" 0 "읽을 곳을 적은 것은 인용이 아님: $(cat "$T/o")"
ready; printf -- '| 2026-12-03 | [정함][화면] 소수로 | 사용자지시 %s줄 |\n' "$U" >> "$P/.claude/state/decisions.md"; commit; good; want "$(chk)" 1 "쌓는 기록의 조각 없는 인용"
ready; printf -- '| 2026-12-03 | [정함][화면] 소수로 | 사용자지시 %s줄 |\n' "$U" >> "$P/.claude/state/decisions.md"; commit; start startup > /dev/null; echo z >> "$P/docs/a.md"; commit; good; want "$(chk)" 0 "앞 세션이 남긴 조각 없는 인용은 지나감: $(cat "$T/o")"
ready; FOUR="합계는 소수로(사용자지시 ${U}줄)"; good; commit 인계; start startup > /dev/null; echo z >> "$P/docs/a.md"; commit; good; want "$(chk)" 0 "앞 인계에서 그대로 둔 인용은 지나감: $(cat "$T/o")"

# ---------- 하던 일과 검증 ----------
work() { ready; THREE="${1:-}"; EIGHT="${2:-}"; good; commit 인계; start startup > /dev/null; echo z >> "$P/docs/a.md"; commit; unset THREE EIGHT; }
W3="결제 화면 | 진행 | 오류 문구, 빈 목록 | frontend/a"; W8="권한 시험 | 실패 | 만료를 처리하지 않음"
work "$W3"; good; want "$(chk)" 1 "하던 일이 사라짐"; has "$(cat "$T/o")" "결제 화면" "무엇이 사라졌는지 알려야 함"
work "$W3"; THREE="결제 화면 | 끝남 | 없음 | frontend/a"; good; want "$(chk)" 1 "끝났다고만 바꾸고 기록이 없음"
work "$W3"; dec_ "[끝남][화면] 결제 화면의 오류 문구와 빈 목록 — frontend/a"; good; want "$(chk)" 0 "끝난 일을 쌓으면 지나감: $(cat "$T/o")"
work "$W3"; THREE="$W3"; good; want "$(chk)" 0 "그대로 두면 지나감: $(cat "$T/o")"; work "$W3"; EIGHT="결제 화면 | 미검증 | 오류 문구, 빈 목록"; good; want "$(chk)" 0 "8절로 옮기면 지나감: $(cat "$T/o")"
work "$W3"; THREE="결제 화면 | 진행 | 빈 목록 | frontend/a"; good; want "$(chk)" 0 "남은 것이 줄면 막지 않음: $(cat "$T/o")"; has "$(cat "$P/.claude/state/ctx/alerts" 2>/dev/null)" "줄었습니다" "남은 것이 줄면 알림에 남김"; commit 인계; has "$(start startup)" "줄었습니다" "알림이 다음 세션 시작글에 나와야 함"
work "" "$W8"; good; want "$(chk)" 1 "실패한 시험이 사라짐"; work "" "$W8"; EIGHT="권한 시험 | 통과 | 없음"; good; want "$(chk)" 1 "기록 없이 통과로 바뀜"; work "" "$W8"; EIGHT="권한 시험 | 통과 | 없음"; dec_ "[끝남][권한] 권한 시험 통과 — 만료를 처리함"; good; want "$(chk)" 0 "통과를 기록하면 지나감: $(cat "$T/o")"
work "" "권한 시험 | 통과 | 없음"; good; want "$(chk)" 0 "통과한 시험은 빼도 지나감: $(cat "$T/o")"
ready; THREE="결제 화면을 만드는 중이고 오류 문구가 남음"; good; want "$(chk)" 1 "3절을 양식대로 적지 않음"; ready; EIGHT="권한 시험 | 잘 됨 | 없음"; good; want "$(chk)" 1 "8절의 결과를 양식대로 적지 않음"
work "옛 양식으로 적은 일"; THREE="옛 양식으로 적은 일"; good; want "$(chk)" 0 "옛 양식 줄을 그대로 두면 지나감: $(cat "$T/o")"
ready; good; chk > /dev/null; [[ ! -e "$P/.claude/state/ctx/alerts" ]] && say 1 "" || say 0 "알릴 것이 없으면 알림 파일이 없어야 함"
ready; good; mkdir -p "$P/.claude/state/ctx"; echo "지난 알림" > "$P/.claude/state/ctx/alerts"; chk > /dev/null; [[ ! -e "$P/.claude/state/ctx/alerts" ]] && say 1 "" || say 0 "알릴 것이 없어지면 지난 알림을 지워야 함"

# ---------- 대조할 것 ----------
ready; good; commit 인계; has "$(start startup)" "대조할 것 0건" "새 인용이 없으면 0건"
ready; FOUR="합계는 소수로 함(사용자지시 ${U}줄 \"소수 둘째 자리\")"; good; commit 인계; O="$(start startup)"; has "$O" "↔ ${U}줄 “합계는 소수 둘째 자리까지 보여줘”" "새 인용은 원문과 나란히 나와야 함"; has "$(start startup)" "↔ ${U}줄" "커밋 없이 다시 열어도 대조할 것이 남아야 함"; want "$("$P/.claude/scripts/resume-check.sh" > /dev/null; echo $?)" 0 "대조할 것이 있어도 비교표는 다름이 아님"; has "$("$P/.claude/scripts/records.sh" compare)" "↔ ${U}줄" "compare로 모두 볼 수 있어야 함"
start startup > /dev/null; echo z >> "$P/docs/a.md"; commit; good; commit 인계; hasnt "$(start startup)" "↔ ${U}줄" "앞에서 대조한 것은 다음 세션에 다시 나오지 않음"
ready; user "첫째 요구는 이것이고
둘째 요구는 저것이고
셋째 요구는 그것이야"; good; commit 인계; has "$(start startup)" "반영했다고 한 긴 말" "반영했다고 한 긴 말이 나와야 함"
ready; for i in $(seq 1 40); do row_ "[정함][화면] 길게 적은 $i 번째 정한 것이고 이유가 있음 (사용자지시 ${U}줄 \"소수 둘째 자리\")"; done; commit; good; commit 인계; O="$(start startup)"; short_ startup "대조할 것이 많아도 시작글이 짧아야 함"; has "$O" "records.sh compare" "넘치면 모두 보는 법을 알려야 함"

# ---------- 옛 기록의 색인 ----------
idx_() { ready; row_ "옛날에표시없이쓴조건"; row_ "옛날에표시없이쓴정함"; row_ "옛날에표시없이쓴것"; row_ "[끝남] 주제 없이 끝난 일"; row_ "[정함][서버] 새로 쓴 것"; good; commit 옛; start startup > /dev/null; A="$(ln_ 표시없이쓴조건)"; B="$(ln_ 표시없이쓴정함)"; I="$P/.claude/state/decisions-index.tsv"; }
idx_; has "$(start startup)" "주제를 모르는 옛 기록 3줄" "색인이 없으면 옛 기록을 묶어서 알려 줌"; has "$("$P/.claude/scripts/records.sh" topic 미분류)" "L$B 옛날에표시없이쓴정함" "미분류를 모두 볼 수 있어야 함"
printf '# 줄\t종류\t주제\n%s\t조건\t권한\n%s\t정함\t데이터\n' "$A" "$B" > "$I"; commit; good; want "$(chk)" 0 "바른 색인은 지나감: $(cat "$T/o")"; O="$(full startup)"; has "$O" "- L$A [조건] 옛날에표시없이쓴조건" "색인의 조건은 글자 그대로 나와야 함"; has "$O" "- [데이터] 1줄: L$B" "색인의 주제가 지도에 나와야 함"; has "$O" "주제를 모르는 옛 기록 1줄" "남은 것을 알려 줘야 함"; has "$("$P/.claude/scripts/records.sh" topic 데이터)" "L$B [정함] 옛날에표시없이쓴정함" "한 주제를 모두 볼 수 있어야 함"
good; commit 인계; start startup > /dev/null; printf '%s\t정함\t권한\n%s\t정함\t데이터\n' "$A" "$B" > "$I"; commit; good; want "$(chk)" 1 "색인에서 조건을 뺌"; row_ "[취소][권한] 앞의 조건을 바꿈 (거둠 L$A)"; commit; good; want "$(chk)" 1 "색인을 바꾸고 사용자 말 없이 거둠"; want "$(keep_ 옛날에표시없이쓴조건)" 남음 "색인을 바꿔도 조건은 시작글에 계속 나옴"
start startup > /dev/null; echo z >> "$P/docs/a.md"; row_ "[취소][권한] 다음 세션에서 또 거둠 (거둠 L$A)"; commit; good; want "$(chk)" 1 "다음 세션에서도 사용자 말 없이는 거두지 못함"
idx_; printf '%s\t조건\t권한\n%s\t정함\t데이터\n' "$A" "$B" > "$I"; commit; good; commit 인계; start startup > /dev/null; W="$(said_ '그 조건은 빼줘')"; row_ "[취소][권한] 앞의 조건을 바꿈 (거둠 L$A) (사용자지시 ${W}줄 \"조건은 빼줘\")"; printf '%s\t정함\t권한\n%s\t정함\t데이터\n' "$A" "$B" > "$I"; commit; good; want "$(chk)" 0 "사용자 말로 거둔 조건은 색인에서 바꿔도 됨: $(cat "$T/o")"; want "$(keep_ 옛날에표시없이쓴조건)" 빠짐 "사용자 말로 거둔 색인의 조건은 빠짐"
for x in "@A	끝남	권한" "@A	취소	권한" "9999	정함	권한" "@E	정함	권한" "@S	정함	권한" "@A 조건 권한" "@A	조건	여덟글자를넘는긴주제"; do idx_; x="${x//@A/$A}"; x="${x//@E/$(ln_ '주제 없이 끝난')}"; x="${x//@S/$(ln_ '새로 쓴 것')}"; printf '%s\n' "$x" > "$I"; commit; good; want "$(chk)" 1 "틀린 색인: $x"; done
idx_; printf '%s\t조건\t권한\n%s\t정함\t화면\n' "$A" "$A" > "$I"; commit; good; want "$(chk)" 1 "색인에 같은 줄을 두 번 적음"

# ---------- 말 기록이 실패할 때 ----------
hook_() { printf '%s' "$1" | "$P/.claude/hooks/record-user.sh"; }
for x in '{깨진 입력' '' '[]' '{"session_id":"a"}' '{"hook_event_name":"UserPromptSubmit","session_id":"a"}'; do ready; has "$(hook_ "$x")" "적지 못했습니다" "말을 못 적으면 바로 알림: $x"; [[ -s "$P/.claude/state/ctx/user-hook-err" && -n "$(ls "$P/.claude/state/ctx/user-broken" 2>/dev/null)" ]] && say 1 "" || say 0 "못 적은 글을 따로 두어야 함: $x"; good; want "$(chk)" 1 "못 적은 말이 있으면 교대를 막음: $x"; done
ready; chmod 400 "$P/.claude/handoff/사용자지시.md"; has "$(hook_ '{"hook_event_name":"UserPromptSubmit","session_id":"a","prompt":"못적는말"}')" "적지 못했습니다" "파일에 못 쓰면 알림"; chmod 600 "$P/.claude/handoff/사용자지시.md"
ready; want "$(hook_ '{"hook_event_name":"UserPromptSubmit","session_id":"a","prompt":"보통 말"}')" "" "평소에는 대화에 아무것도 넣지 않음"; want "$(printf '{깨짐' | HARNESS_UNATTENDED=1 "$P/.claude/hooks/record-user.sh")" "" "무인 실행은 조용함"; want "$(hook_ '{"hook_event_name":"PostToolUse","tool_name":"Read","session_id":"a"}')" "" "다른 도구는 조용함"; [[ ! -e "$P/.claude/state/ctx/user-hook-err" ]] && say 1 "" || say 0 "평소에 오류 표시가 남지 않아야 함"
ready; user "/btw 관리자 화면은 숨겨줘"; has "$(cat "$P/.claude/handoff/사용자지시.md")" "> /btw 관리자 화면은 숨겨줘" "/btw 뒤의 말도 적어야 함"
ask_() { hook_ "$(jq -nc --argjson r "$1" '{hook_event_name:"PostToolUse",tool_name:"AskUserQuestion",session_id:"a",tool_input:{questions:[]},tool_response:$r}')"; }
ready; ask_ '{"answers":{"무엇?":"파랑으로"}}'; has "$(cat "$P/.claude/handoff/사용자지시.md")" "답: 파랑으로" "질문 창의 답을 적어야 함"; B="$(wc -l < "$P/.claude/handoff/사용자지시.md")"; ask_ '{"answers":{}}'; want "$(wc -l < "$P/.claude/handoff/사용자지시.md")" "$B" "답하지 않고 닫으면 적지 않음"; ask_ '{"result":"모양이 바뀐 답"}'; has "$(cat "$P/.claude/handoff/사용자지시.md")" "모양이 바뀐 답" "답의 모양이 바뀌어도 적어야 함"
tam_() { sed -i.bak "s/^> 합계는 소수 둘째/> 합계는 소수 셋째/" "$P/.claude/handoff/사용자지시.md"; rm -f "$P/.claude/handoff/사용자지시.md.bak"; }
ready; tam_; good; want "$(chk)" 1 "내 말의 원문이 같은 줄 수로 바뀜"; has "$(cat "$T/o")" "앞부분이" "원문이 바뀐 것을 알려야 함"
ready; tam_; user "다음 말"; good; want "$(chk)" 1 "바뀐 뒤에 말을 더 해도 흔적이 남아야 함"; has "$(cat "$T/o")" "바뀐 적이" "흔적을 알려야 함"
ready; printf '\n> 내가 직접 덧붙인 말\n' >> "$P/.claude/handoff/사용자지시.md"; user "다음 말"; good; want "$(chk)" 0 "내가 맨 끝에 덧붙인 것은 괜찮음: $(cat "$T/o")"
ready; rm -f "$P/.claude/state/ctx/user-sha"; good; want "$(chk)" 0 "지문이 아직 없으면 막지 않음: $(cat "$T/o")"

# ---------- 멀쩡한 것을 막지 않기 ----------
for x in "사용자 권한 구조를 JWT로 정함" "고객이 주문을 확정했을 때 알림을 보냄" "사용자가 파일을 선택했을 때 단추가 켜짐" "임시 폴더에 올린 파일은 한 시간 뒤 지움" "응답 시간은 (L3 캐시) 기준으로 잼" "올린 파일은 backend/tmp/에 둠"; do ready; FOUR="$x"; good; want "$(chk)" 0 "기능 설명은 지나가야 함: $x $(cat "$T/o")"; done
want "$(link '`docs/a.md:1~1` — `user.role`과 `req.body`, `application/json`을 고칠 때')" 0 "10절의 변수 이름은 파일이 아님: $(cat "$T/o")"; want "$(link '`docs/없는폴더/` — 읽기')" 1 "없는 폴더를 적음"
ready; FOUR="L9 한 쪽에 보여 줄 행의 수"; good; commit 인계; start startup > /dev/null; echo z >> "$P/docs/a.md"; commit; unset FOUR; good; want "$(chk)" 0 "줄 번호만 적은 것은 빼도 지나감: $(cat "$T/o")"
ready; good; commit 인계; sed -i.bak 's/`docs\/a.md` 읽기/`user.role`을 보고 `docs\/a.md` 읽기/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; commit; "$P/.claude/scripts/resume-check.sh" > "$T/o"; want "$?" 0 "2절의 변수 이름은 없는 파일이 아님: $(cat "$T/o")"

# ---------- 여러 번 교대해도 이어지는지 ----------
ready; user "화면 글자는 한글로만 해줘 처음말"; row_ "[조건][화면] 조건하나는그대로"; row_ "[실패][서버] 실패하나는그대로"; row_ "[정함][데이터] 정함하나는링크로"; row_ "옛날에표시없이쓴것"; good; commit 1; printf '%s\t정함\t환경\n' "$(ln_ 표시없이쓴것)" > "$P/.claude/state/decisions-index.tsv"; commit 색인
for i in 2 3 4 5 6; do start startup > /dev/null; echo "$i" >> "$P/docs/a.md"; for k in 1 2 3 4 5 6 7 8; do row_ "[정함][서버] 세션 $i 에서 정한 것 $k 번이고 이유를 조금 길게 적어 둠"; done; user "다음 일 $i 번을 해줘"; commit "일$i"; good; want "$(chk)" 0 "$i 번째 교대가 지나가야 함: $(cat "$T/o")"; commit "인계$i"; done
O="$(full startup)"; has "$O" "조건하나는그대로" "6번 교대해도 조건이 나와야 함"; has "$O" "실패하나는그대로" "6번 교대해도 실패한 방법이 나와야 함"; has "$O" "- [데이터] 1줄: L$(ln_ 정함하나는링크로)" "6번 교대해도 정한 것의 링크가 나와야 함"; has "$O" "- [환경] 1줄: L$(ln_ 표시없이쓴것)" "6번 교대해도 옛 기록의 링크가 나와야 함"; has "$(cat "$P/.claude/handoff/사용자지시.md")" "처음말" "6번 교대해도 내 말의 원본이 있어야 함"; short_ startup "6번 교대해도 시작글이 짧아야 함"

# ---------- 승인 이름 ----------
fresh; echo 요약 > "$P/설계_요약.md"; echo 기준 > "$P/성공기준.md"
user "성공기준 승인. 커밋해" > /dev/null; want "$(wr 성공기준.md)" 2 "띄어쓰기 없이 쳐도 성공 기준이 잠김"
user "설계확인 승인" > /dev/null; want "$(wr backend/a.py)" 0 "띄어쓰기 없이 쳐도 설계 확인 승인"
user "관문 0 승인. 설계 전에 먼저" > /dev/null; has "$(cat "$P/.claude/handoff/승인기록.md")" "| 관문 ⓪ | 승인" "관문 0을 관문 ⓪으로 적음"
user "관문2 승인" > /dev/null; has "$(cat "$P/.claude/handoff/승인기록.md")" "| 관문 ② | 승인" "관문2를 관문 ②로 적음"
ready; printf -- '- 2026-12-03 11:00:00 | 관문 0 | 승인 | 없음 | x\n' >> "$P/.claude/handoff/승인기록.md"; GATE="관문 ⓪ 2026-12-03"; good; want "$(chk)" 0 "옛 이름으로 적힌 승인도 알아봄: $(cat "$T/o")"

# ---------- 새 세션 비교표 ----------
cmp_() { "$P/.claude/scripts/resume-check.sh" > "$T/o" 2>&1; echo $?; }
ready; good; commit 인계; want "$(cmp_)" 0 "맞는 인계는 다른 것 0개: $(cat "$T/o")"
echo z >> "$P/docs/a.md"; want "$(cmp_)" 1 "커밋 안 한 파일이 다름"
ready; good; commit 인계; echo z >> "$P/docs/a.md"; commit; want "$(cmp_)" 1 "마지막 커밋이 다름"
ready; good; commit 인계; user "하나 더 해줘"; want "$(cmp_)" 1 "반영 안 한 말이 있음"; has "$(cat "$T/o")" "반영한 내 말" "비교표에 내 말이 나와야 함"
ready; good; sed -i.bak 's/`docs\/a.md` 읽기/`docs\/없음.md` 읽기/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; commit; want "$(cmp_)" 1 "다음에 할 파일이 없음"
sed -i.bak 's/`docs\/없음.md` 읽기/`docs\/없음.md` (새 파일) 쓰기/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; commit; want "$(cmp_)" 0 "새로 만들 파일은 다르다고 하지 않음: $(cat "$T/o")"
sed -i.bak 's/마지막 커밋: `[0-9a-f]*`/마지막 커밋: 없음/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; commit; want "$(cmp_)" 1 "커밋이 있는데 없다고 적음"
git -C "$P" checkout -q --orphan 빈가지; sed -i.bak 's/커밋 안 한 파일: 없음/커밋 안 한 파일: 있음/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; want "$(cmp_)" 0 "첫 커밋 전에는 커밋이 없는 것이 맞음: $(cat "$T/o")"
has "$(start startup)" "인계와 실제 비교" "시작할 때 비교표가 나와야 함"

# ---------- 교대 실행 ----------
swap() {  # chat.sh 자식처럼 꾸며 Stop 훅을 부른다. 닫히면 "닫음"
  ( printf '{"session_id":"s1","epoch":%s,"kind":"%s","head":"%s"}' "$(( $(date +%s) + ${SWAPOFF:-0} ))" "${SWAPKIND:-hard}" "${SWAPHEAD:-}" > "$P/.claude/state/ctx/swap-requested"; : > "$T/tp"
    cat > "$T/child.sh" <<'EOF'
jq -nc --arg t "$2" '{session_id:"s1",transcript_path:$t}' | "$1/.claude/hooks/swap-on-stop.sh" > "$3" 2>&1
sleep 4
EOF
    HARNESS_CHAT=1 HARNESS_CHAT_PID="$BASHPID_" bash -c 'export HARNESS_CHAT_PID=$$; bash "$@"; echo $? > "$4"' _ "$T/child.sh" "$P" "$T/tp" "$T/so"  > /dev/null 2>&1 )
  jq -e '.stopped_at' "$P/.claude/state/ctx/swap-requested" > /dev/null 2>&1 && echo 닫음 || echo 안닫음
}
BASHPID_=$$
mkdir -p "$T/l"; ready; mkdir -p "$P/.claude/state/logs"; good; commit 인계; want "$(swap)" 닫음 "준비됨이고 검사를 통과하면 교대: $(cat "$T/so" 2>/dev/null)"
ready; mkdir -p "$P/.claude/state/logs"; good; sed -i.bak 's/| 교대 | 준비됨 |/| 교대 | 진행 중 |/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; commit 인계; want "$(swap)" 안닫음 "단계가 안 끝났으면 닫지 않음"
ready; mkdir -p "$P/.claude/state/logs"; FOUR="사용자가 90만으로 정했다"; good; commit 인계; want "$(swap)" 안닫음 "검사에 걸리면 닫지 않음"

# ---------- 범위 비교 ----------
fresh; S="$P/.claude/scripts/scope-check.sh"; "$S" before > /dev/null; mkdir -p "$P/backend"; echo 1 > "$P/backend/a"; "$S" after backend-dev > /dev/null; want "$?" 0 "범위 안 변경은 지나감"
"$S" before > /dev/null; echo 1 > "$P/docs/c.md"; "$S" after backend-dev > /dev/null; want "$?" 1 "범위 밖 변경을 찾음"

# ---------- 검토 ----------
fresh; mkdir -p "$T/bin"; cat > "$T/bin/claude" <<'EOF'
#!/usr/bin/env bash
pwd > "$REVIEW_SPY.claude.pwd"; printf '%s\n' "$@" > "$REVIEW_SPY.claude.args"; find . -type f > "$REVIEW_SPY.claude.files"
[[ " ${FAKE_FAIL:-} " == *" claude "* ]] && exit 1
echo '{"type":"result","is_error":false,"result":"### 지적 1 [중요] 문제\n지적 합계: 1","usage":{"input_tokens":10,"output_tokens":20,"cache_creation_input_tokens":30,"cache_read_input_tokens":999}}'
EOF
cat > "$T/bin/agy" <<'EOF'
#!/usr/bin/env bash
if [[ "${1:-}" == usage ]]; then printf 'Gemini Models\tWeekly Limit Remaining\t90%%\tx\nGemini Models\tFive Hour Limit Remaining\t%s%%\tx\n' "${AGY_LEFT:-100}"; exit 0; fi
pwd > "$REVIEW_SPY.agy.pwd"; printf '%s\n' "$@" > "$REVIEW_SPY.agy.args"; find . -type f > "$REVIEW_SPY.agy.files"
[[ " ${FAKE_FAIL:-} " == *" agy "* ]] && exit 1
echo '{"status":"SUCCESS","response":"### 지적 1 [중요] 문제\n지적 합계: 1","num_turns":"3","usage":{"input_tokens":10,"output_tokens":20,"thinking_tokens":5,"cache_read_tokens":999,"total_tokens":30}}'
EOF
cat > "$T/bin/codex" <<'EOF'
#!/usr/bin/env bash
pwd > "$REVIEW_SPY.codex.pwd"; printf '%s\n' "$@" > "$REVIEW_SPY.codex.args"; cat > "$REVIEW_SPY.codex.prompt"
sleep "${FAKE_SLOW:-0}"
[[ " ${FAKE_FAIL:-} " == *" codex "* ]] && exit 1
o=""; while (( $# )); do [[ "$1" == -o ]] && o="$2"; shift; done
printf '### 지적 1 [중요] 문제\n지적 합계: 1\n' > "$o"
echo '{"type":"turn.completed","usage":{"input_tokens":1010,"cached_input_tokens":1000,"output_tokens":20,"reasoning_output_tokens":0}}'
EOF
chmod +x "$T/bin/claude" "$T/bin/agy" "$T/bin/codex"; echo 비밀 > "$P/.env"; echo 내용 > "$P/요구사항.md"; echo 인계 > "$P/.claude/handoff/인계.md"; commit
rev() { (cd "$P" && REVIEW_SPY="$T/spy" PATH="$T/bin:$PATH" .claude/scripts/claude-review.sh "$@" > "$T/o" 2> "$T/e"); echo $?; }
last() { tail -1 "$P/.claude/state/logs/review-usage.log" | jq -r "$1"; }
want "$(rev 요구사항.md 문서)" 0 "문서 검토가 돌아야 함: $(cat "$T/e")"; R="$(cat "$T/o")"
has "$R" "_문서_gemini-4-neon-high_" "문서 검토는 Neon이 함: $R"; want "$(last .engine)/$(last .status)/$(last .input)" "agy/ok/10" "Neon 사용량을 남김"
hasnt "$(cat "$T/spy.agy.files")" ".claude/handoff" "복사본에 인계가 없어야 함"; hasnt "$(cat "$T/spy.agy.files")" "/.env" "복사본에 .env가 없어야 함"; hasnt "$(cat "$T/spy.agy.files")" ".git/" "복사본에 Git 이력이 없어야 함"
has "$(cat "$T/spy.agy.args")" "--sandbox" "Neon은 샌드박스에서 돌아야 함"; hasnt "$(cat "$T/spy.agy.pwd")" "$P" "저장소 밖에서 돌아야 함"; has "$(cat "$T/spy.agy.args")" "검수 시나리오" "문서 검토는 검수 시나리오도 봐야 함"
want "$(rev 요구사항.md 문서)" 2 "같은 검토를 허락 없이 또 하면 거절"
user "문서 검토 한 번 더 해"; U="$(grep -n '^> 문서 검토' "$P/.claude/handoff/사용자지시.md" | cut -d: -f1)"
want "$(REVIEW_MORE="사용자지시 999줄" rev 요구사항.md 문서)" 2 "없는 줄로는 허락되지 않음"
want "$(FAKE_FAIL=agy REVIEW_MORE="사용자지시 ${U}줄" rev 요구사항.md 문서)" 0 "허락한 줄이 있으면 돌아감: $(cat "$T/e")"
has "$(cat "$T/o")" "_gpt-6.1-sol_" "Neon이 실패하면 Codex로 넘김: $(cat "$T/o")"; has "$(cat "$T/e")" "다른 모델로 넘겼습니다" "넘긴 것을 알림"; has "$(cat "$T/spy.codex.args")" "read-only" "Codex는 읽기 전용"
hasnt "$(cat "$T/spy.codex.args")" "$P" "Codex에 원본 경로를 주지 않음"; want "$(last .engine)/$(last .input)/$(last .cache_read)" "codex/10/1000" "Codex 사용량은 캐시를 빼고 남김"
want "$(AGY_LEFT=3 REVIEW_MORE="사용자지시 ${U}줄" rev 요구사항.md 문서)" 0 "Gemini 한도가 모자라도 돌아감"; has "$(grep '"skipped"' "$P/.claude/state/logs/review-usage.log")" "3% 남음" "한도가 모자라면 건너뛰고 기록함"
want "$(FAKE_FAIL="agy codex claude" REVIEW_MORE="사용자지시 ${U}줄" rev 요구사항.md 문서)" 1 "모두 실패하면 실패"; has "$(cat "$T/e")" "_FAILED.md" "실패 기록 경로를 알림"
want "$(rev 요구사항.md 일반)" 2 "일반 검토는 첫 번부터 허락이 필요함"; has "$(cat "$T/e")" "첫 번부터" "허락이 필요한 이유를 알림"; want "$(rev .claude/handoff/인계.md 인계)" 2 "인계 검토도 첫 번부터 허락이 필요함"
want "$(REVIEW_MORE="사용자지시 ${U}줄" rev 요구사항.md 일반)" 0 "허락받은 일반 검토는 Opus: $(cat "$T/e")"; has "$(cat "$T/spy.claude.args")" "--safe-mode" "메모리와 플러그인을 꺼야 함"; hasnt "$(cat "$T/spy.claude.pwd")" "$P" "저장소 밖에서 돌아야 함"
want "$(REVIEW_MORE="사용자지시 ${U}줄" rev .claude/handoff/인계.md 인계)" 0 "허락받은 인계 검토는 Opus: $(cat "$T/e")"
echo 바뀜 >> "$P/요구사항.md"; want "$(rev 요구사항.md 구현)" 2 "커밋 안 한 대상은 검토하지 않음"; want "$(rev 없는파일 구현)" 2 "없는 대상"; commit
want "$(FAKE_SLOW=4 REVIEW_WAIT=0 rev 요구사항.md 구현)" 3 "오래 걸리면 기다리라고 알림: $(cat "$T/e")"; JOB="$(sed -n 's/.*--wait \([^ ]*\)$/\1/p' "$T/o")"
want "$(rev 요구사항.md 구현)" 2 "같은 검토가 도는 중이면 새로 시작하지 않음"; has "$(cat "$T/e")" "이미 돌고" "도는 검토를 기다리라고 알림"
want "$(rev --wait "$JOB")" 0 "이어서 기다리면 결과가 나옴: $(cat "$T/e")"; has "$(cat "$T/o")" "_구현_gpt-6.1-sol_" "구현 검토는 Codex가 함"
W="$(printf '{"type":"assistant","message":{"id":"m1","usage":{"input_tokens":100,"output_tokens":100,"cache_creation_input_tokens":100,"cache_read_input_tokens":9999}}}')"; printf '%s\n%s\n' "$W" "$W" > "$T/main.jsonl"; mkdir -p "$P/.claude/state/ctx"; echo "$T/main.jsonl" > "$P/.claude/state/ctx/transcripts"
O="$("$P/.claude/scripts/token-report.sh" 30)"; has "$O" "구현 합** | **300**" "구현 토큰: 같은 응답은 한 번만 세고 캐시 읽기는 뺌"; has "$O" "검토 2번** | **120**" "Claude 검토 토큰을 같은 방법으로 셈: $O"; has "$O" "기준을 넘음" "비율을 넘으면 알림"
has "$O" "Codex 검토 3번 (그 계정 한도, 비율에 넣지 않음) | 90" "Codex 토큰은 따로 셈: $O"; has "$O" "Neon 검토 1번 (그 계정 한도, 비율에 넣지 않음) | 30" "Neon 토큰은 따로 셈"
printf '| 번호 | 문제 | 심각도 | 처리 | 이유 | 원문 위치 |\n|---|---|---|---|---|---|\n| 1 | 문제 | 중요 | 버림 | 다시 해 봐도 안 됨 | %s |\n' "x.md" > "$T/ft.md"
"$P/.claude/scripts/findings-check.sh" "$R" "$T/ft.md" > /dev/null; want "$?" 0 "지적 표가 다 있으면 지나감"; sed -i.bak '$d' "$T/ft.md"; "$P/.claude/scripts/findings-check.sh" "$R" "$T/ft.md" > /dev/null; want "$?" 1 "지적이 표에서 빠지면 걸림"
hasnt "$(cat "$P/.claude/agents/qa.md")" "model:" "에이전트 모델은 고정하지 않음"; has "$(cat "$P/.claude/agents/qa.md")" "## 미실행" "qa 보고서에 미실행 절"

# ---------- 설정 ----------
fresh; "$P/.claude/scripts/setup.sh" > "$T/o" 2>&1; want "$?" 0 "채운 설정은 지나감: $(cat "$T/o")"; has "$(cat "$P/.claude/settings.json")" "Bash(pytest:*)" "허용 명령이 들어가야 함"
cp "$SRC/.claude/harness.json" "$P/.claude/harness.json"; grep -q '\[채움\]' "$P/.claude/harness.json" && { "$P/.claude/scripts/setup.sh" --check > /dev/null 2>&1; want "$?" 1 "덜 채운 설정은 걸림"; }
fresh; jq '.app=["data/x/"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; "$P/.claude/scripts/setup.sh" --check > /dev/null 2>&1; want "$?" 1 "보호 폴더와 앱 폴더가 겹치면 걸림"

# ---------- v6.7: 명령 해석(주석·heredoc)과 볼륨 ----------
fresh
for c in $'# don\'t\nrm -rf data/\n# it\'s' $'# it\'s\nrm -rf data/' $'# see <<EOF\nrm -rf data/' $'cat > /tmp/x <<\'E\'\nE\nrm -rf data/' "echo 'abc" \
         "docker volume rm x" "docker volume remove x" "docker volume prune -f" "docker compose rm -fsv" "docker-compose rm -v db" "docker system prune -a --volumes" \
         "podman volume rm x" "podman-compose down -v" "docker compose -f a.yml down --volumes" "docker compose -p x down -v" "sudo docker volume rm x" \
         $'cat <<<EOF\nrm -rf data/\nEOF' $'docker \\\nvolume rm x' 'echo "$(docker volume rm x)"' $'cat <<EOF\n$(docker volume rm x)\nEOF' $'cat <<EOF\nsaid "hi\nit\'s $(docker volume rm x)\nEOF' \
         'echo `docker volume rm x`' "docker rm -v db" "podman container rm -fv db" "podman --url unix:///x volume rm x" "podman system reset -f" \
         "docker --context run volume rm x" "docker compose -p run down -v" $'cd docs; echo "$(rm -rf ../data/)"'; do
  want "$(sh_ "$c")" 2 "막혀야 하는 명령: $c"; done
has "$(sh_ 'docker volume rm x'; cat "$T/e")" "사용자에게" "볼륨 삭제는 사용자에게 맡기라고 알림"
has "$(sh_ "echo 'abc"; cat "$T/e")" "해석하지 못했습니다" "해석 못 한 명령은 이유를 알림"
for c in $'# it\'s\nls' $'cat > /tmp/x <<\'E\'\nit\'s fine\nE\nls' "echo \"a #b\" && ls" 'echo ${#x}' "docker volume ls" "docker compose rm -f" "docker compose exec db psql -c 'down -v'" \
         "docker compose run app rm -v x" "docker system prune -f" "git log --format=%h -n 1 # 마지막" \
         $'cat <<EOF\nEOF \nrm -rf data/\nEOF' $'cat <<\'EOF\'\n$(docker volume rm x)\nEOF' "echo '\$(docker volume rm x)'" $'git commit -m "$(cat <<\'EOF\'\nfix (a) rm -rf data/\nEOF\n)"' \
         "docker rm -f db" 'echo $((1+2))' $'ls \\\n  docs'; do
  want "$(sh_ "$c")" 0 "지나가야 하는 명령: $c"; done

# ---------- v6.7: 그 밖의 에이전트 쓰기 범위 ----------
fresh; echo 요약 > "$P/설계_요약.md"; user "설계 확인 승인" > /dev/null
for f in backend/a.py CLAUDE.md .claude/handoff/인계.md .claude/state/decisions.md; do want "$(wr "$f" general-purpose)" 2 "그 밖의 에이전트가 쓰면 안 되는 곳: $f"; done
for f in docs/a.md tools/b.sh .claude/state/reports/r.md README.md; do want "$(wr "$f" general-purpose)" 0 "그 밖의 에이전트가 써도 되는 곳: $f"; done
has "$(wr CLAUDE.md general-purpose; cat "$T/e")" "기타" "넓히는 방법을 알림"
want "$(sh_ 'echo x > CLAUDE.md' general-purpose)" 2 "그 밖의 에이전트의 리다이렉트도 막음"
mkdir -p "$P/docs/payload"; echo x > "$P/docs/payload/CLAUDE.md"
want "$(sh_ 'cp -R docs/payload/. .' general-purpose)" 2 "폴더째 복사로 CLAUDE.md를 덮는 것도 막음"; want "$(sh_ 'cp docs/payload/CLAUDE.md .' general-purpose)" 2 "폴더로 복사해 생길 파일도 봄"
want "$(sh_ 'mv docs/payload/CLAUDE.md CLAUDE.md' general-purpose)" 2 "옮겨서 덮는 것도 막음"; ln -s payload "$P/docs/link"; want "$(sh_ 'cp -RL docs/link/. .' general-purpose)" 2 "링크한 폴더를 따라 복사해도 막음"; rm "$P/docs/link"
mkdir -p "$P/docs/big"; (cd "$P/docs/big" && for i in $(seq 20001); do : > "f$i"; done); want "$(sh_ 'cp -R docs/big/. .' general-purpose)" 2 "다 보지 못할 만큼 많으면 막음"; rm -rf "$P/docs/big"
 want "$(sh_ 'cp -R docs/payload docs/copy' general-purpose)" 0 "범위 안 복사는 지나감"
jq '.scope["기타"]=["docs/"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"
want "$(wr docs/a.md general-purpose)" 0 "기타 범위 안"; want "$(wr tools/b.sh general-purpose)" 2 "기타 범위 밖"; want "$(wr .claude/state/reports/r.md general-purpose)" 0 "기타여도 보고서는 됨"
jq 'del(.scope["기타"]) | del(.scope["frontend-dev"])' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; want "$(wr .claude/state/reports/r.md frontend-dev)" 2 "안 쓰는 고정 담당은 보고서도 막음"
S="$P/.claude/scripts/scope-check.sh"; commit; "$S" before > /dev/null; echo 1 >> "$P/docs/a.md"; "$S" after general-purpose > /dev/null; want "$?" 0 "scope-check: 그 밖의 에이전트가 docs를 고침"
"$S" before > /dev/null; echo 1 >> "$P/CLAUDE.md"; "$S" after general-purpose > "$T/o"; want "$?" 1 "scope-check: 그 밖의 에이전트가 CLAUDE.md를 고침"; has "$(cat "$T/o")" "CLAUDE.md" "범위 밖 파일을 보여 줌"
"$S" before > /dev/null; mkdir -p "$P/backend"; echo 1 > "$P/backend/x.py"; "$S" after general-purpose > /dev/null; want "$?" 1 "scope-check: 그 밖의 에이전트가 앱 코드를 고침"
fresh; mv "$P/.claude/scripts/harness_lib.py" "$P/x"; broken "harness_lib.py 없음"

# ---------- v6.7: 인계 커밋(handoff-commit.sh) ----------
HC() { (cd "$P" && GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t .claude/scripts/handoff-commit.sh "$@") > "$T/o" 2>&1; echo $?; }
gitrow() { grep '^| Git |' "$P/.claude/handoff/인계.md"; }
ready; want "$(HC)" 2 "메시지 없이는 거절"
ready; echo w >> "$P/docs/a.md"; HASH=abc1234; DIRTY=있음; good; B="$(git -C "$P" rev-parse --short=7 HEAD)"
want "$(HC "작업과 인계")" 0 "작업과 인계를 한 커밋으로: $(cat "$T/o")"; has "$(gitrow)" "\`$B\` · 커밋 안 한 파일: 없음" "Git 행을 커밋 전 HEAD로 채움"
has "$(git -C "$P" -c core.quotepath=false show --name-only --format= HEAD)" "docs/a.md" "작업이 같은 커밋에 들어감"; has "$(git -C "$P" -c core.quotepath=false show --name-only --format= HEAD)" "인계.md" "인계가 같은 커밋에 들어감"
want "$(chk)" 0 "커밋 뒤 검사 통과: $(cat "$T/o")"; want "$(cmp_)" 0 "비교표도 같다고 봄: $(cat "$T/o")"; has "$(grep '^| 교대 |' "$P/.claude/handoff/인계.md")" "진행 중" "--swap이 없으면 진행 중"
want "$(git -C "$P" rev-parse HEAD)" "$(cat "$P/.claude/state/ctx/handoff-ok")" "통과하면 handoff-ok에 HEAD를 적음"
sed -i.bak 's/^시험 프로젝트$/시험 프로젝트 고침/' "$P/.claude/handoff/인계.md"; rm -f "$P/.claude/handoff/인계.md.bak"; commit 인계만; want "$(chk)" 0 "그 뒤 인계만 고친 커밋은 지나감: $(cat "$T/o")"
echo y >> "$P/docs/a.md"; commit 작업; want "$(chk)" 1 "그 뒤 작업만 커밋하면 옛 커밋"; want "$(cmp_)" 1 "비교표도 다르다고 봄"
ready; good; want "$(HC --swap "교대")" 0 "--swap: $(cat "$T/o")"; has "$(grep '^| 교대 |' "$P/.claude/handoff/인계.md")" "준비됨" "--swap이면 준비됨"; has "$(cat "$P/.claude/handoff/인계.md")" "- docs/a.md" "9절을 채움"
ready; FOUR="사용자가 90만으로 정했다"; good; B="$(git -C "$P" rev-parse HEAD)"; want "$(HC "걸리는 인계")" 1 "검사에 걸리면 실패"; has "$(cat "$T/o")" "커밋하지 않았습니다" "커밋하지 않았다고 알림"; want "$(git -C "$P" rev-parse HEAD)" "$B" "검사에 걸리면 커밋하지 않음"
ready; echo w >> "$P/docs/a.md"; echo n > "$P/docs/b.md"; good; want "$(HC "일부만" docs/a.md)" 0 "경로를 주면 그것만: $(cat "$T/o")"; has "$(gitrow)" "커밋 안 한 파일: 있음" "남은 파일이 있으면 있음"; want "$(git -C "$P" status --porcelain docs/b.md | cut -c1-2)" "??" "주지 않은 파일은 남음"; want "$(chk)" 0 "일부만 커밋해도 검사 통과: $(cat "$T/o")"
ready; echo w >> "$P/docs/a.md"; mkdir -p "$P/backend"; echo x > "$P/backend/out.py"; git -C "$P" add backend/out.py; good
want "$(HC "멈춤" docs/a.md)" 0 "먼저 올려 둔 파일이 있어도 경로 커밋: $(cat "$T/o")"; hasnt "$(git -C "$P" show --name-only --format= HEAD)" "backend/out.py" "먼저 올려 둔 파일은 커밋하지 않음"; want "$(git -C "$P" status --porcelain backend/out.py | cut -c1-2)" "A " "올려 둔 채로 남음"
ready; echo w >> "$P/docs/a.md"; good; want "$(HC "점 경로" ./docs/a.md)" 0 "./경로: $(cat "$T/o")"; has "$(gitrow)" "커밋 안 한 파일: 없음" "./경로를 저장소 기준으로 맞춤"
ready; echo w >> "$P/docs/a.md"; good; want "$(HC "전부" .)" 0 "점 하나: $(cat "$T/o")"; has "$(gitrow)" "커밋 안 한 파일: 없음" "점 하나는 전부"
ready; rm -rf "$P/.git"; git -C "$P" init -q; start startup > /dev/null; good; git -C "$P" add -A; want "$(HC "첫 커밋")" 0 "커밋이 없는 저장소에서 올려 둔 파일: $(cat "$T/o")"
ready; good; HC --swap "교대" > /dev/null; HC --swap "없는 경로" 없는경로 > /dev/null; [[ ! -f "$P/.claude/state/ctx/handoff-ok" ]] && say 1 "" || say 0 "인자가 틀려 끝나도 지난 성공 표시를 지움"
ready; good; HC --swap "교대" > /dev/null; FOUR="사용자가 90만으로 정했다"; good; want "$(HC --swap "걸림")" 1 "두 번째 실행은 걸림"
[[ ! -f "$P/.claude/state/ctx/handoff-ok" ]] && say 1 "" || say 0 "걸린 실행은 지난 성공 표시를 지움"
CHATENV="HARNESS_CHAT=1"; hasnt "$(guard 410000 Bash '.claude/scripts/handoff-commit.sh --swap "걸림"')" "검사를 통과했습니다" "걸린 뒤에는 통과 알림을 내지 않음"; CHATENV=""
ready; good; HC --swap "교대" > /dev/null; CHATENV="HARNESS_CHAT=1"; rm -f "$P/.claude/state/ctx/swap-requested"
O="$(guard 410000 Bash '.claude/scripts/handoff-commit.sh --swap "교대"')"; has "$O" "검사를 통과했습니다" "handoff-commit 뒤에는 짧은 알림"; hasnt "$O" "양식" "긴 절차를 다시 내지 않음"; want "$(jq -r .kind "$P/.claude/state/ctx/swap-requested" 2>/dev/null)" edge "짧은 알림에도 교대 표시를 남김"; CHATENV=""
fresh; start startup > /dev/null; echo x >> "$P/docs/a.md"; commit; has "$(guard 410000 Bash 'git commit -m x')" "handoff-commit.sh --swap" "그냥 커밋이면 교대 절차에 handoff-commit을 알림"

# ---------- v6.7: 인계의 L번호와 2절 파일 ----------
ready; FOUR="L999 없는 기록"; good; want "$(chk)" 1 "decisions.md에 없는 L번호"; has "$(cat "$T/o")" "L999" "없는 줄 번호를 알림"
ready; FOUR="L5~L3 거꾸로"; good; want "$(chk)" 1 "거꾸로 된 범위"
ready; for i in $(seq 250); do dec_ "[정함][진행] 기록 $i"; done; commit; FOUR="L5~L999 긴 범위"; good; want "$(chk)" 1 "긴 기록에서 범위 끝이 없는 줄"
ready; for i in $(seq 250); do dec_ "[정함][진행] 기록 $i"; done; commit; FOUR="L5~L240 긴 범위"; good; want "$(chk)" 0 "긴 기록의 맞는 범위: $(cat "$T/o")"
ready; FOUR="L1~L999 긴 범위"; good; want "$(chk)" 1 "범위 끝이 없는 줄"; ready; FOUR="L0 기록"; good; want "$(chk)" 1 "L0"
ready; TWO='`https://example.com/guide.md` 참고'; good; want "$(chk)" 0 "주소는 파일이 아님: $(cat "$T/o")"
nf() { python3 -I -c 'import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1] + "/.claude/scripts"); import harness_lib as h; print(" ".join(k for _, k, _ in h.next_files(sys.argv[1], sys.argv[2])))' "$P" "$1"; }
ready; want "$(nf "\`$P/docs/없는*.md\` 보기")" "맞는 파일 없는 글롭" "저장소 안 절대 경로 글롭도 판정"; want "$(nf "\`$P/docs/*.md\` 보기")" "있음" "저장소 안 절대 경로 글롭이 맞으면 있음"; want "$(nf '`/api/bins/*.json` 호출')" "" "저장소 밖의 맞는 것 없는 절대 경로는 주소로 봄"
for x in "파일 \`docs/a.md:L999\` 참고" "URL999 기준" "L9 표 머리"; do ready; FOUR="$x"; good; want "$(chk)" 0 "L번호가 아닌 것: $x $(cat "$T/o")"; done
ready; TWO='`a.md` 읽기'; good; want "$(chk)" 1 "2절에 이름만"; has "$(cat "$T/o")" "docs/a.md" "찾은 경로를 알려 줌"; commit 인계; want "$(cmp_)" 0 "비교표는 이름만 적은 것을 찾으면 같음: $(cat "$T/o")"; has "$(cat "$T/o")" "이름만" "비교표에 이름만 적었다고 알림"
ready; TWO='`없는것.md` 읽기'; good; want "$(chk)" 1 "2절의 없는 파일"; commit 인계; want "$(cmp_)" 1 "비교표도 없는 파일은 다름"
ready; TWO='`~/없는폴더_하네스시험/a.md` 읽기'; good; want "$(chk)" 1 "2절의 없는 홈 경로"
ready; TWO='`/api/bins/` 호출 확인'; good; want "$(chk)" 0 "API 주소는 파일이 아님: $(cat "$T/o")"
ready; TWO='`docs/*_qa_*.md` 보기'; good; want "$(chk)" 1 "맞는 파일 없는 글롭"; commit 인계; want "$(cmp_)" 0 "비교표는 맞는 파일 없는 글롭을 만들 파일로 봄: $(cat "$T/o")"
ready; TWO='`docs/*_qa_*.md` (새 파일) 쓰기'; good; want "$(chk)" 0 "새 파일 글롭: $(cat "$T/o")"
ready; TWO='`docs/*.md` 보기'; good; want "$(chk)" 0 "맞는 파일이 있는 글롭: $(cat "$T/o")"
ready; mkdir -p "$P/docs/b"; echo a > "$P/docs/b/a.md"; commit; TWO='`a.md` 읽기'; good; want "$(chk)" 1 "같은 이름이 여러 곳"
ready; echo node_modules/ >> "$P/.gitignore"; commit; mkdir -p "$P/node_modules/x"; echo a > "$P/node_modules/x/c.md"; TWO='`c.md` 읽기'; good; want "$(chk)" 1 "제외 폴더에서는 찾지 않음"; hasnt "$(cat "$T/o")" "node_modules" "제외 폴더의 경로를 알려 주지 않음"

# ---------- v6.7: 교대 표시(swap-now.sh)와 Stop 훅 ----------
fresh; start startup > /dev/null; want "$(cat "$P/.claude/state/ctx/current-session")" s1 "시작 훅이 지금 세션을 적음"
SN() { (cd "$P" && env ${SNENV:-X=1} .claude/scripts/swap-now.sh "$@") > "$T/o" 2>&1; echo $?; }
printf '{"session_id":"s1","tokens":350000}\n' > "$P/.claude/state/ctx/s1.json"
want "$(SN --if-over)" 0 "chat.sh 밖"; has "$(cat "$T/o")" "/clear" "chat.sh 밖이면 /clear를 알림"; [[ ! -f "$P/.claude/state/ctx/swap-requested" ]] && say 1 "" || say 0 "chat.sh 밖이면 표시를 남기지 않음"
SNENV="HARNESS_UNATTENDED=1"; SN > /dev/null; has "$(cat "$T/o")" "실행기" "무인 실행 문구"; SNENV="HARNESS_CHAT=1"
printf '{"session_id":"s1","tokens":250000}\n' > "$P/.claude/state/ctx/s1.json"; want "$(SN --if-over)" 0 "기준 아래"; has "$(cat "$T/o")" "교대하지 않고" "기준 아래면 교대하지 않음"; [[ ! -f "$P/.claude/state/ctx/swap-requested" ]] && say 1 "" || say 0 "기준 아래면 표시를 남기지 않음"
printf '{"session_id":"s1","tokens":350000}\n' > "$P/.claude/state/ctx/s1.json"; SN --if-over > /dev/null; want "$(jq -r '.kind + "/" + .session_id' "$P/.claude/state/ctx/swap-requested")" manual/s1 "기준 위면 교대 표시"; has "$(cat "$T/o")" "handoff-commit.sh --swap" "교대 절차를 알림"
rm -f "$P/.claude/state/ctx/swap-requested"; SN > /dev/null; [[ -f "$P/.claude/state/ctx/swap-requested" ]] && say 1 "" || say 0 "--if-over가 없으면 바로 표시"; SNENV=""
printf '{"session_id":"s1","epoch":1,"kind":"edge"}\n' > "$P/.claude/state/ctx/swap-requested"; SNENV="HARNESS_CHAT=1"; SN > /dev/null; SNENV=""
want "$(jq -r .kind "$P/.claude/state/ctx/swap-requested")" manual "같은 세션의 자동 표시가 있어도 manual로 새로 씀"; want "$(jq -r .head "$P/.claude/state/ctx/swap-requested")" "$(git -C "$P" rev-parse HEAD)" "표시에 그때의 HEAD를 적음"
rm -f "$P/.claude/state/ctx/current-session"; want "$(SNENV="HARNESS_CHAT=1" SN)" 1 "지금 세션을 모르면 실패"
ready; mkdir -p "$P/.claude/state/logs"; good; commit 인계; SWAPKIND=manual SWAPOFF=-100; want "$(swap)" 닫음 "manual: 표시 뒤에 인계를 커밋했으면 교대: $(cat "$T/so" 2>/dev/null)"
ready; mkdir -p "$P/.claude/state/logs"; good; commit 인계; SWAPOFF=100; want "$(swap)" 안닫음 "manual: 표시 전에 커밋한 인계로는 교대하지 않음"
ready; mkdir -p "$P/.claude/state/logs"; good; commit 인계; SWAPOFF=-100; SWAPHEAD="$(git -C "$P" rev-parse HEAD)"; want "$(swap)" 안닫음 "manual: 표시할 때 이미 있던 인계 커밋으로는 교대하지 않음(시각이 같아도)"
ready; mkdir -p "$P/.claude/state/logs"; SWAPHEAD="$(git -C "$P" rev-parse HEAD)"; good; commit 인계; want "$(swap)" 닫음 "manual: 표시 뒤의 인계 커밋이면 교대: $(cat "$T/so" 2>/dev/null)"; unset SWAPKIND SWAPOFF SWAPHEAD

# ---------- v6.7: 승인 말 ----------
fresh; echo 요약 > "$P/설계_요약.md"; A="$P/.claude/handoff/승인기록.md"
user "관문 ③ 승인, 로고 그대로" > /dev/null; has "$(cat "$A")" "| 관문 ③ | 승인" "쉼표 뒤에 말이 있어도 승인"
user "관문 2 승인할게." > /dev/null; has "$(cat "$A")" "| 관문 ② | 승인" "승인할게도 승인"
user "설계 확인 승인합니다" > /dev/null; want "$(wr backend/a.py)" 0 "승인합니다도 설계 확인 승인"
N0="$(wc -l < "$A")"
for x in "승인할게." "SYNCBOX 승인" "나중에 설계 확인 승인할게"; do has "$(user "$x")" "기록하지 않았습니다" "적지 못한 승인은 알림: $x"; done
for x in "관문 ③ 승인 안 할래" "승인 기록 보여줘" "미승인." "비승인, 다시 해" "설계 확인은 승인하지 않아"; do want "$(user "$x")" "" "승인이 아닌 말은 알리지 않음: $x"; done
for x in "설계 확인 승인, 이라고 적으면 되니?" "관문 ③ 승인...은 아직 아냐" "관문 ③ 승인, 하지 마. 예시일 뿐이야" "관문 ① 승인. 아니 잠깐" "설계 확인 승인, 철회할게"; do has "$(user "$x")" "질문이나 부정" "질문·부정이 붙은 승인은 적지 않고 알림: $x"; done
want "$(wc -l < "$A")" "$N0" "모르는 이름, 승인이 아닌 말, 질문·부정이 붙은 승인은 적지 않음"

# ---------- v6.7: 8절 통과 줄 ----------
work "" "화면 시험 | 통과 | 글자 겹침 조금"; good; want "$(chk)" 0 "통과 줄은 남은 문제가 있어도 빼면 지나감: $(cat "$T/o")"
work "" "화면 시험 | 미검증 | 글자 겹침 조금"; good; want "$(chk)" 1 "미검증 줄은 빼면 막음"
work "" "화면 시험 | 미검증 | qa에서 다시"; EIGHT="화면 시험 | 실패 | 두 건"; good; want "$(chk)" 0 "그 자리에서 실패로 바꾸면 열린 채로 남음: $(cat "$T/o")"; unset EIGHT

# ---------- v6.7: 설정(source_files·test_by)과 원문 대조 검토 ----------
setj() { fresh; jq "$1" "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; "$P/.claude/scripts/setup.sh" --check > "$T/o" 2>&1; echo $?; }
want "$(setj '.test_by={"backend-dev":["pytest -k api"],"frontend-dev":[]}')" 0 "담당별 시험: $(cat "$T/o")"
want "$(setj '.test_by={"없는담당":["true"]}')" 1 "test_by에 scope에 없는 담당"; want "$(setj '.test_by={"backend-dev":"pytest"}')" 1 "test_by가 목록이 아님"
want "$(setj '.source_files=["기획/원문.md","기획/답/"]')" 0 "원문 글 사본: $(cat "$T/o")"; want "$(setj '.source_files=["기획/원문.pptx"]')" 1 "원문은 글 사본만"; want "$(setj '.source_files=["/abs/x.md"]')" 1 "원문은 저장소 안 상대 경로"; want "$(setj '.source_files=["./기획/원문.md"]')" 1 "원문 경로는 ./ 없이"
for f in backend-dev frontend-dev; do has "$(cat "$SRC/.claude/agents/$f.md")" "test_by" "${f}는 자기 test_by를 돌림"; done
fresh; mkdir -p "$P/기획"; echo "요구 1" > "$P/기획/원문.md"; echo 내용 > "$P/요구사항.md"; mkdir -p "$P/backend"; echo 'x=1' > "$P/backend/a.py"
jq '.source_files=["기획/원문.md"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; commit
want "$(rev "backend,요구사항.md,기획/원문.md" 구현)" 0 "원문을 넣은 구현 검토: $(cat "$T/e")"; has "$(cat "$T/spy.codex.prompt")" "[원문 대조]" "대상에 원문이 있으면 원문 대조 항목"; has "$(cat "$T/spy.codex.prompt")" "지적은 검토 대상 안의 것만" "대상 밖 파일은 지적하지 말라고 함"
user "구현 검토 한 번 더"; U2="$(grep -n '^> 구현 검토 한 번 더' "$P/.claude/handoff/사용자지시.md" | cut -d: -f1)"
want "$(REVIEW_MORE="사용자지시 ${U2}줄" rev "backend" 구현)" 0 "원문 없는 구현 검토: $(cat "$T/e")"; hasnt "$(cat "$T/spy.codex.prompt")" "[원문 대조]" "대상에 원문이 없으면 원문 대조 항목을 넣지 않음"
fresh; mkdir -p "$P/기획" "$P/backend"; echo "요구 1" > "$P/기획/원문.md"; echo 'x=1' > "$P/backend/a.py"; jq '.source_files=["기획/없는원문.md"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; commit
want "$(rev "backend,기획" 구현)" 2 "커밋되지 않은 원문으로는 대조 검토를 하지 않음"; has "$(cat "$T/e")" "커밋돼 있지 않습니다" "없는 원문을 알림"
fresh; mkdir -p "$P/기획" "$P/backend"; echo "요구 1" > "$P/기획/원문.md"; echo 'x=1' > "$P/backend/a.py"; jq '.source_files=["./기획/원문.md"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; commit
want "$(rev "backend,기획/원문.md" 구현)" 0 "./가 붙은 원문 경로: $(cat "$T/e")"; has "$(cat "$T/spy.codex.prompt")" "[원문 대조]" "./가 붙어도 같은 원문으로 봄"
fresh; mkdir -p "$P/기획" "$P/backend"; echo "요구 1" > "$P/기획/원문.md"; echo 'x=1' > "$P/backend/a.py"; jq '.source_files=["기획/원문.md"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"; commit
want "$(rev "backend,./기획/원문.md" 구현)" 0 "대상에 ./: $(cat "$T/e")"; has "$(cat "$T/spy.codex.prompt")" "[원문 대조]" "대상에 ./가 붙어도 원문으로 봄"

# ---------- v6.7: 버전 ----------
V1="$(sed -n '1s/.*하네스 \(v[0-9.]*\).*/\1/p' "$SRC/CLAUDE.md")"; V2="$(grep -m1 '^| v[0-9]' "$SRC/CHANGELOG.md" | awk -F'|' '{gsub(/ /,"",$2); print $2}')"
want "$V1" "$V2" "CLAUDE.md 제목의 버전과 CHANGELOG.md 첫 줄의 버전이 같아야 함"
for x in handoff-commit.sh swap-now.sh; do has "$(jq -r '.permissions.allow[]' "$SRC/.claude/settings.json")" ".claude/scripts/$x" "허용 목록에 $x"; done

# ---------- v6.7.1: 따옴표 안 명령 치환, 승인 뒤 교대 알림, 파일 확장자 ----------
fresh
# 2차 실습에서 막혔던 명령(따옴표 안 $(...)의 안쪽 따옴표). 바깥 명령은 자리표로 보고, 안쪽 명령은 따로 검사한다
for c in $'for d in a; do echo "$d thr=$(grep "\\"$d\\"" docs/a.md | awk -F\'","\' \'{print $1}\') : $(tr -d \'"\' < docs/a.md)"; done' \
         'echo "v=`grep "a" docs/a.md`"' 'echo "n=$(grep -c "$DB_PASSWORD" docs/a.md)"'; do
  want "$(sh_ "$c")" 0 "지나가야 하는 명령: $c"; want "$(sh_ "$c" frontend-dev)" 0 "에이전트도 지나가야 하는 명령: $c"; done
want "$(sh_ $'git commit -m "$(cat <<\'EOF\'\nfix "a" rm -rf data/\nEOF\n)"')" 0 "커밋 메시지의 명령 치환 안 따옴표(에이전트는 커밋 자체를 못 함)"
for c in 'echo "$(rm "data/a.csv")"' 'echo "v=`rm "data/a.csv"`"' 'echo "$(echo "$(rm "data/a.csv")")"' 'echo "x $(grep "a" .env)"' 'echo "x $(echo $DB_PASSWORD)"' \
         'rm data/a.csv "$(echo "x")"' 'echo "a $(echo "b" '; do
  want "$(sh_ "$c")" 2 "막혀야 하는 명령: $c"; done
want "$(sh_ 'echo "$(touch "backend/x.py")"' frontend-dev)" 2 "따옴표 안 명령 치환의 쓰기도 에이전트 범위를 봄"
fresh; echo 요약 > "$P/설계_요약.md"
O="$(user "설계 확인 승인")"; has "$(jq -r '.hookSpecificOutput.additionalContext' <<<"$O" 2>/dev/null)" "swap-now.sh --if-over" "설계 확인 승인 뒤 교대 확인 알림(JSON): $O"
has "$(user "관문 1 승인, 다음으로")" "swap-now.sh --if-over" "관문 ① 승인 뒤 교대 확인 알림"
want "$(user "관문 ③ 승인")" "" "관문 ③ 승인 뒤에는 알리지 않음"; want "$(user "성공 기준 승인")" "" "보류로 적은 승인(성공기준.md 없음)은 알리지 않음"
want "$(user "지금 뭐 해?")" "" "승인이 아닌 말은 알리지 않음"
ready; want "$(nf '`~/없는폴더_하네스시험/제출.zip` 올림')" "없음" "2절의 zip도 판정"
ready; TWO='`~/없는폴더_하네스시험/제출.zip` 올림'; good; want "$(chk)" 1 "2절의 없는 zip"
for x in 제출.docx 발표.pptx 문서.hwp 구조.drawio; do ready; good; printf -- '- `없는_%s` 참고\n' "$x" >> "$P/.claude/handoff/인계.md"; want "$(chk)" 1 "10절의 없는 파일: $x"; done
kx() { grep -m1 '^KNOWN' "$1" | python3 -I -c 'import re, sys; print(re.search(r"\\\.\(([^)]*)\)", sys.stdin.read()).group(1))'; }
want "$(kx "$SRC/.claude/scripts/records.sh")" "$(kx "$SRC/.claude/scripts/harness_lib.py")" "2절과 10절의 파일 확장자 목록이 같음"

# ---------- v6.8: 관문 ⓪, _성공기준 보호, setup 양방향/ignore, SubagentStart 필터링, 커밋 안전 점검, 긴 검토 파일명 ----------
fresh
want "$(HARNESS_UNATTENDED=1 wr .claude/handoff/_성공기준.md)" 2 "무인 실행 중 _성공기준.md 보호"
# setup.sh 양방향 겹침, ignore 충돌, .gitignore 없는 프로젝트
fresh; mkdir -p "$P/src/data"; jq '.app=["src/"] | .protected=["src/data/"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"
"$P/.claude/scripts/setup.sh" --check > /dev/null 2>&1; want "$?" 1 "앱 폴더 아래에 보호 폴더가 겹쳐도 걸림"
fresh; jq '.ignore=["data"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"
"$P/.claude/scripts/setup.sh" --check > /dev/null 2>&1; want "$?" 1 "ignore가 보호 폴더를 가리면 걸림"
fresh; rm -f "$P/.gitignore"; "$P/.claude/scripts/setup.sh" > "$T/o" 2>&1; want "$?" 0 ".gitignore가 없어도 setup.sh가 만들어 통과: $(cat "$T/o")"
# SubagentStart 역할별 주제 필터링
sub_as() { CLAUDE_PROJECT_DIR="$P" bash -c "$(jq -r --argjson i "$(($1-1))" '.hooks.SubagentStart[0].hooks[$i].command' "$P/.claude/settings.json")" <<< "{\"hook_event_name\":\"SubagentStart\",\"agent_type\":\"$2\",\"agent_id\":\"a1\"}" | jq -r 'select(.hookSpecificOutput.hookEventName == "SubagentStart") | .hookSpecificOutput.additionalContext'; }
ready; row_ "[조건][화면] 버튼은초록색"; row_ "[조건][서버] 응답은UTC"; row_ "[조건][권한] 관리자만삭제"; commit
OB="$(sub_as 1 backend-dev)"; has "$OB" "응답은UTC" "backend-dev는 서버 조건을 받음"; has "$OB" "관리자만삭제" "backend-dev는 공통(권한) 조건을 받음"; hasnt "$OB" "버튼은초록색" "backend-dev는 화면 조건 제외"
OF="$(sub_as 1 frontend-dev)"; has "$OF" "버튼은초록색" "frontend-dev는 화면 조건을 받음"; has "$OF" "관리자만삭제" "frontend-dev는 공통(권한) 조건을 받음"; hasnt "$OF" "응답은UTC" "frontend-dev는 서버 조건 제외"
OQ="$(sub_as 1 qa)"; has "$OQ" "버튼은초록색" "qa는 화면 조건을 받음"; has "$OQ" "응답은UTC" "qa는 서버 조건을 받음"
# handoff-commit.sh 비밀 파일 사전 차단
ready; good; echo "PRIVATE KEY" > "$P/secret.pem"
"$P/.claude/scripts/handoff-commit.sh" "비밀 파일 테스트" > "$T/o" 2>&1; want "$?" 1 "handoff-commit.sh가 .pem 파일 커밋을 막음"; has "$(cat "$T/o")" "secret.pem" "막힌 파일명을 알림"
rm -f "$P/secret.pem"
# 에이전트 모델/effort 미고정 확인
for a in backend-dev frontend-dev qa; do
  hasnt "$(head -n 10 "$SRC/.claude/agents/$a.md")" "model:" "${a}에 고정 model 없음"
  hasnt "$(head -n 10 "$SRC/.claude/agents/$a.md")" "effort:" "${a}에 고정 effort 없음"
done
# claude-review.sh 긴 파일명 축약 확인
LONG_NAME="$(python3 -I - a b c d e f g h i j k l m n o p q r s t u v w x y z 가나다라마바사아자차카타파하.md <<'PYEOF'
import hashlib, os, sys
raw = "+".join(os.path.basename(x).replace(" ", "_").replace("/", "_") for x in sys.argv[1:])
h = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:6]
out, used = [], 0
for ch in raw:
    b = len(ch.encode("utf-8"))
    if used + b > 50: break
    out.append(ch); used += b
print("".join(out).rstrip("+_-") + "_" + h)
PYEOF
)"
(( $(printf '%s' "$LONG_NAME" | wc -c) <= 60 )) && say 1 "" || say 0 "긴 검토 파일명이 60바이트 아래로 줄어야 함: $LONG_NAME"
# agy-bridge.sh 동작 + Claude 세션 자체 실행 차단 + handoff-check 호환
fresh; echo 요약 > "$P/설계_요약.md"
for c in ".claude/scripts/agy-bridge.sh approve '설계 확인'" "bash .claude/scripts/agy-bridge.sh approve '설계 확인'" "sh .claude/scripts/agy-bridge.sh say hi"; do
  want "$(sh_ "$c")" 2 "Claude 세션은 agy-bridge.sh를 실행 못 함: $c"
done
want "$(sh_ 'cat .claude/scripts/agy-bridge.sh')" 0 "agy-bridge.sh 읽기는 허용"
"$P/.claude/scripts/agy-bridge.sh" approve "알수없는관문" > /dev/null 2>&1; want "$?" 2 "알 수 없는 관문은 거절"
"$P/.claude/scripts/agy-bridge.sh" approve --continue "설계 확인" "로고는 유지" > "$T/o" 2>&1; want "$?" 0 "agy-bridge 승인 성공: $(cat "$T/o")"
want "$(wr backend/a.py)" 0 "agy-bridge 설계 확인 승인 뒤 앱 코드 쓰기 열림"
want "$(head -n 1 "$P/.claude/state/status")" "CONTINUE" "agy-bridge --continue가 status를 CONTINUE로 설정"
"$P/.claude/scripts/agy-bridge.sh" cancel "기능 추가" > /dev/null 2>&1; want "$?" 0 "agy-bridge 취소 성공"
want "$(wr backend/a.py)" 2 "agy-bridge 취소 뒤 앱 코드 쓰기 다시 막힘"
"$P/.claude/scripts/agy-bridge.sh" say "테스트 지시" > "$T/o" 2>&1; want "$?" 0 "agy-bridge say 성공"
has "$(cat "$P/.claude/handoff/사용자지시.md")" "테스트 지시" "사용자지시.md에 원문 기록"
"$P/.claude/scripts/agy-bridge.sh" status > "$T/o" 2>&1; want "$?" 0 "agy-bridge status 성공"
"$P/.claude/scripts/agy-bridge.sh" brief > "$T/o" 2>&1; want "$?" 0 "agy-bridge brief 성공"; has "$(cat "$T/o")" "[브리핑]" "brief 헤더 포함"
# v7.0: 온디맨드 문서, research-doc·triage 에이전트, gate-pack.sh, review_skip
for d in review.md handoff-detail.md unattended.md agy-orchestrator.md; do
  [[ -s "$SRC/.claude/docs/$d" ]] && say 1 "" || say 0 "온디맨드 문서가 있어야 함: .claude/docs/$d"
done
for a in research-doc triage; do
  [[ -s "$SRC/.claude/agents/$a.md" ]] && say 1 "" || say 0 "에이전트 정의가 있어야 함: $a"
  has "$(cat "$SRC/.claude/agents/$a.md")" "conds a1" "안 보일 때 읽는 법: $a"
done
want "$(HARNESS_UNATTENDED=1 wr .claude/docs/review.md)" 2 "무인 실행 중 .claude/docs/ 보호"
has "$(jq -r '.permissions.allow[]' "$SRC/.claude/settings.json")" ".claude/scripts/gate-pack.sh" "허용 목록에 gate-pack.sh"
ready; mkdir -p "$P/.claude/state/reports"
printf '# QA\n\n## 미실행\n- Edge 1024px | 환경 없음 | Windows 필요\n' > "$P/.claude/state/reports/1단계_qa_120000.md"
printf '| 번호 | 문제 | 심각도 | 처리 | 이유 | 원문 위치 |\n|---|---|---|---|---|---|\n| 1 | 권한 누락 | 심각 | 버림 | 오탐 | a.py:1 |\n' > "$P/.claude/state/reports/관문2_지적표.md"
"$P/.claude/scripts/gate-pack.sh" 관문2 30 > "$T/o" 2>&1; want "$?" 0 "gate-pack.sh 성공: $(cat "$T/o")"
GP="$(cat "$P/.claude/state/reports/관문2_요약팩.md")"
has "$GP" "Edge 1024px" "요약팩에 QA 미실행 포함"; has "$GP" "권한 누락" "요약팩에 버린 심각 지적 포함"
# profile: lite (관문 잠금 해제, 보호·위험명령·에이전트 범위는 유지) 및 잘못된 profile/review_skip 검사
fresh; jq '.profile="lite"' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"
"$P/.claude/scripts/setup.sh" --check > /dev/null 2>&1; want "$?" 0 "profile=lite는 정상 설정"
want "$(wr 설계.md)" 0 "lite: 관문 ⓪ 없이 설계 문서 쓰기 허용"
want "$(wr backend/a.py)" 0 "lite: 설계 확인 없이 앱 코드 쓰기 허용"
want "$(wr data/a.csv)" 2 "lite여도 원본 보호는 유지"
want "$(wr .env)" 2 "lite여도 .env 보호는 유지"
want "$(sh_ 'git reset --hard')" 2 "lite여도 위험한 git 명령 차단 유지"
want "$(wr frontend/a.js backend-dev)" 2 "lite여도 에이전트 범위 차단 유지"
jq '.profile="weird"' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"
"$P/.claude/scripts/setup.sh" --check > /dev/null 2>&1; want "$?" 1 "잘못된 profile은 걸림"
jq '.profile="full" | .review_skip=["unknown"]' "$P/.claude/harness.json" > "$T/j" && cp "$T/j" "$P/.claude/harness.json"
"$P/.claude/scripts/setup.sh" --check > /dev/null 2>&1; want "$?" 1 "잘못된 review_skip은 걸림"

# ---------- v7.1: 둘째 창, 하네스 파일 확인 창, run.sh 상태 파일, approve.sh, chat.sh 잠금 ----------
start2() { jq -nc --arg s "$1" --arg i "$2" '{source:$s,session_id:$i}' | "$P/.claude/hooks/session-start.sh"; }
cx() { cat "$P/.claude/state/ctx/$1" 2>/dev/null; }
pn() { ps -o comm= -p "$1" 2>/dev/null | sed 's|.*/||; s|^-||'; }
# 둘째 창: 다른 claude 프로세스가 살아 있으면 기준 파일을 덮어쓰지 않고 알린다
fresh; start2 startup s1 > /dev/null; C0="$(cx start-commit)"; has "$(cx owner)" "s1 " "시작 훅이 세션 주인을 적음"
echo z >> "$P/docs/a.md"; commit
sleep 300 & LIVE=$!; for _ in 1 2 3 4 5 6 7 8 9 10; do [[ "$(pn "$LIVE")" == sleep ]] && break; sleep 0.3; done
printf 'other123456 %s sleep\n' "$LIVE" > "$P/.claude/state/ctx/owner"
OUT="$(start2 startup s2)"; has "$OUT" "다른 Claude 세션" "둘째 창: 시작글에 알림"; has "$OUT" "pid $LIVE" "둘째 창: 열려 있는 세션의 pid를 알림"
want "$(cx start-commit)" "$C0" "둘째 창: 시작 커밋을 덮어쓰지 않음"; want "$(cx current-session)" s1 "둘째 창: 지금 세션을 덮어쓰지 않음"; has "$(cx owner)" "other123456" "둘째 창: 세션 주인을 바꾸지 않음"
has "$(start2 clear s2)" "다른 Claude 세션" "둘째 창: /clear 해도 다른 세션이 살아 있으면 다시 알림"; want "$(cx current-session)" s1 "둘째 창: /clear 해도 지금 세션을 덮어쓰지 않음"
OUT="$(HARNESS_UNATTENDED=1 start2 startup s3)"; hasnt "$OUT" "다른 Claude 세션" "무인 실행은 대화 창이 살아 있어도 알리지 않음"; want "$(cx current-session)" s3 "무인 실행은 지금 세션을 이어받음"
printf 'other123456 %s 다른이름\n' "$LIVE" > "$P/.claude/state/ctx/owner"; echo z >> "$P/docs/a.md"; commit
hasnt "$(start2 startup s4)" "다른 Claude 세션" "pid가 살아 있어도 프로세스 이름이 다르면(pid 재사용) 알리지 않음"; want "$(cx current-session)" s4 "이름이 다르면 이어받음"; want "$(cx start-commit)" "$(git -C "$P" rev-parse HEAD)" "이어받으면 시작 커밋을 새로 적음"
printf 'other123456 %s sleep\n' "$LIVE" > "$P/.claude/state/ctx/owner"; { kill "$LIVE"; wait "$LIVE"; } 2>/dev/null
hasnt "$(start2 startup s5)" "다른 Claude 세션" "앞 세션이 끝났으면 알리지 않음"; want "$(cx current-session)" s5 "앞 세션이 끝났으면 이어받음"; has "$(cx owner)" "s5 " "앞 세션이 끝났으면 세션 주인이 바뀜"
# 하네스 파일: 대화형에서는 막지 않고 사용자 확인 창을 띄운다
dec() { jq -r '.hookSpecificOutput.permissionDecision // empty' "$T/o" 2>/dev/null; }
fresh; want "$(wr .claude/harness.json)" 0 "대화형: 하네스 파일 쓰기를 막지는 않음"; want "$(dec)" ask "대화형: 하네스 파일은 사용자 확인 창"
has "$(jq -r '.hookSpecificOutput.permissionDecisionReason' "$T/o")" ".claude/harness.json" "확인 창에 파일 이름이 나옴"; want "$(jq -r '.hookSpecificOutput.hookEventName' "$T/o")" PreToolUse "확인 창 출력의 훅 이름"
for f in CLAUDE.md .claude/settings.json .claude/hooks/protect.py .claude/hooks/ctx.conf .claude/scripts/run.sh .claude/agents/qa.md .claude/prompts/lead.md .claude/docs/review.md .claude/handoff/_양식.md; do
  wr "$f" > /dev/null; want "$(dec)" ask "하네스 파일은 확인 창: $f"
done
for f in docs/a.md .claude/handoff/인계.md 요구사항.md; do want "$(wr "$f")" 0 "하네스 파일이 아니면 그대로 지나감: $f"; want "$(dec)" "" "하네스 파일이 아니면 묻지 않음: $f"; done
want "$(sh_ 'echo x >> .claude/hooks/ctx.conf')" 0 "Bash로 하네스 파일을 고쳐도 막지는 않음"; want "$(dec)" ask "Bash 리다이렉트도 확인 창"
sh_ 'sed -i.bak s/a/b/ .claude/harness.json' > /dev/null; want "$(dec)" ask "sed -i도 확인 창"
sh_ 'rm -rf .claude/hooks' > /dev/null; want "$(dec)" ask "하네스 폴더를 지워도 확인 창"
sh_ 'mv .claude/agents docs/옮김' > /dev/null; want "$(dec)" ask "하네스 폴더를 옮겨도 확인 창"
sh_ 'cat .claude/harness.json' > /dev/null; want "$(dec)" "" "하네스 파일 읽기는 묻지 않음"
want "$(HARNESS_DEV=1 wr .claude/harness.json)" 0 "HARNESS_DEV=1이면 지나감"; want "$(dec)" "" "HARNESS_DEV=1이면 묻지 않음"
want "$(HARNESS_UNATTENDED=1 wr .claude/harness.json)" 2 "무인 실행에서는 확인 창이 아니라 막음"; want "$(dec)" "" "막을 때는 확인 창 출력이 없음"
want "$(wr .claude/harness.json backend-dev)" 2 "서브에이전트의 하네스 파일 쓰기는 범위 밖이라 막음"
# approve.sh: 사용자가 터미널에서 승인 + CONTINUE. Claude 세션은 실행하지 못한다
fresh
for c in ".claude/scripts/approve.sh '관문 1'" "bash .claude/scripts/approve.sh --run '관문 1'" "sh .claude/scripts/approve.sh 설계 확인"; do
  want "$(sh_ "$c")" 2 "Claude 세션은 approve.sh를 실행 못 함: $c"
done
want "$(sh_ 'cat .claude/scripts/approve.sh')" 0 "approve.sh 읽기는 허용"
"$P/.claude/scripts/approve.sh" > /dev/null 2>&1; want "$?" 2 "approve.sh: 관문 이름이 없으면 사용법"
"$P/.claude/scripts/approve.sh" "없는 관문" > /dev/null 2>&1; want "$?" 2 "approve.sh: 모르는 관문은 거절"
"$P/.claude/scripts/approve.sh" "설계 확인" > /dev/null 2>&1; want "$?" 2 "approve.sh: 설계_요약.md가 없으면 설계 확인을 거절"
printf 'GATE\n관문 ① 승인 대기\n' > "$P/.claude/state/status"
"$P/.claude/scripts/approve.sh" "관문 1" "로고는 그대로" > "$T/o" 2>&1; want "$?" 0 "approve.sh 승인 성공: $(cat "$T/o")"
want "$(head -n 1 "$P/.claude/state/status")" CONTINUE "approve.sh가 status를 CONTINUE로"
has "$(tail -n 1 "$P/.claude/handoff/승인기록.md")" "| 관문 ① | 승인 |" "approve.sh가 승인 기록을 남김"; has "$(tail -n 1 "$P/.claude/handoff/승인기록.md")" "| 터미널" "승인 기록의 출처가 터미널"
has "$(cat "$P/.claude/handoff/사용자지시.md")" "채팅(터미널)" "사용자지시.md에 출처가 터미널로 남음"; has "$(cat "$P/.claude/handoff/사용자지시.md")" "> 로고는 그대로" "추가 지시도 남음"
want "$(wr backend/a.py)" 2 "관문 승인만으로는 앱 코드가 열리지 않음"
echo 요약 > "$P/설계_요약.md"; "$P/.claude/scripts/approve.sh" "설계 확인" > /dev/null 2>&1; want "$?" 0 "approve.sh 설계 확인 승인"; want "$(wr backend/a.py)" 0 "approve.sh 설계 확인 뒤 앱 코드 쓰기 열림"
"$P/.claude/scripts/agy-bridge.sh" approve "관문 2" > /dev/null 2>&1; has "$(tail -n 1 "$P/.claude/handoff/승인기록.md")" "| agy" "agy-bridge.sh를 직접 부르면 출처는 그대로 agy"
# run.sh: 상태 파일이 없으면 CONTINUE로 만들어 시작하지 않는다
fresh; mkdir -p "$T/fb"; printf '#!/bin/sh\nexit 0\n' > "$T/fb/claude"; chmod +x "$T/fb/claude"
rm -f "$P/.claude/state/status"
(cd "$P" && PATH="$T/fb:$PATH" .claude/scripts/run.sh 1 > "$T/o" 2>&1); want "$?" 2 "run.sh: 상태 파일이 없으면 시작하지 않음"
has "$(cat "$T/o")" "setup.sh" "run.sh: setup.sh를 먼저 실행하라고 알림"; [[ ! -e "$P/.claude/state/status" ]] && say 1 "" || say 0 "run.sh: 상태 파일을 만들지 않음"
printf 'GATE\n관문 ① 승인 대기\n' > "$P/.claude/state/status"; mkdir -p "$P/.claude/state/ctx"; printf 's1 %s %s\n' "$$" "$(pn $$)" > "$P/.claude/state/ctx/owner"
(cd "$P" && PATH="$T/fb:$PATH" .claude/scripts/run.sh 1 > "$T/o" 2>&1); want "$?" 0 "run.sh: GATE면 일하지 않고 끝남"; has "$(cat "$T/o")" "status=GATE" "run.sh: 멈춘 이유를 알림"
has "$(cat "$T/o")" "대화형 Claude 세션(pid $$)" "run.sh: 열려 있는 대화 창을 알림"; [[ ! -e "$P/.claude/state/run.lock" ]] && say 1 "" || say 0 "run.sh: 끝나면 잠금을 지움"
# chat.sh: 두 개 동시에 돌지 않는다
fresh; mkdir -p "$P/.claude/state/chat.lock"; echo $$ > "$P/.claude/state/chat.lock/pid"; mkdir -p "$P/.claude/state/ctx"; echo '{"session_id":"s1"}' > "$P/.claude/state/ctx/swap-requested"
(cd "$P" && CHAT_CLAUDE=true .claude/scripts/chat.sh > "$T/o" 2>&1); want "$?" 2 "chat.sh: 이미 돌고 있으면 시작하지 않음"; has "$(cat "$T/o")" "이미 chat.sh" "chat.sh: 이미 돌고 있다고 알림"
[[ -d "$P/.claude/state/chat.lock" && -f "$P/.claude/state/ctx/swap-requested" ]] && say 1 "" || say 0 "chat.sh: 돌고 있는 chat.sh의 잠금과 교대 표시를 건드리지 않음"
sleep 0 & DEAD=$!; wait "$DEAD" 2>/dev/null; echo "$DEAD" > "$P/.claude/state/chat.lock/pid"
(cd "$P" && CHAT_CLAUDE=true .claude/scripts/chat.sh > "$T/o" 2>&1); want "$?" 0 "chat.sh: 죽은 잠금은 치우고 시작: $(cat "$T/o")"; [[ ! -e "$P/.claude/state/chat.lock" ]] && say 1 "" || say 0 "chat.sh: 끝나면 잠금을 지움"
has "$(cat "$P/.claude/state/.gitignore")" "chat.lock/" "chat.lock은 Git이 추적하지 않음"
# 모델 크기: 기준보다 일찍 압축되면 원인과 고칠 곳을 알린다
fresh; start2 startup s1 > /dev/null; mkdir -p "$P/.claude/state/logs"; echo '{"session_id":"s1","tokens":150000,"model":"시험-모델"}' > "$P/.claude/state/ctx/s1.json"
echo "2026-12-11 10:00:00 | s1 | 150000 | 요약(auto, 대화형) | 변경 0개" >> "$P/.claude/state/logs/ctx-events.log"
OUT="$(start2 compact s1)"; has "$OUT" "ctx.conf" "일찍 압축되면 ctx.conf를 낮추라고 알림"; has "$OUT" "시험-모델" "일찍 압축되면 지금 모델 이름을 알림"; has "$OUT" "100만 토큰" "일찍 압축되면 모델 크기 원인을 알림"
has "$("$P/.claude/scripts/setup.sh" 2>&1)" "100만 토큰 모델" "setup.sh가 교대 기준의 모델 크기를 알림"

# ---------- 이 프로젝트 설정 ----------
if ! grep -q '\[채움\]' "$SRC/.claude/harness.json"; then
  fresh; cp "$SRC/.claude/harness.json" "$P/.claude/harness.json"
  while IFS= read -r k; do mkdir -p "$P/${k%/}"; want "$(wr "${k%/}/시험.txt")" 2 "이 프로젝트의 보호 폴더: $k"; done < <(jq -r '.protected[]' "$P/.claude/harness.json")
  while IFS= read -r k; do f="${k/\*/시험}"; [[ "$k" == */ ]] && f="${k}시험.txt"; want "$(wr "$f")" 2 "이 프로젝트의 앱 코드(승인 전): $k"; done < <(jq -r '.app[]' "$P/.claude/harness.json")
fi

echo "시험 $((OK+NG))가지: 통과 $OK, 실패 $NG"
if (( NG > 0 )); then echo "실패한 것:$FAILS"; exit 1; fi
