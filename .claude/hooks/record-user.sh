#!/usr/bin/env bash
# UserPromptSubmit·PostToolUse(AskUserQuestion) 훅: 사용자가 한 말과 고른 답을 그대로 .claude/handoff/사용자지시.md에 덧붙인다.
# 세션이 사용자의 말을 바꾸거나 빠뜨리지 못하게 하는 장치다. 세션은 이 파일을 쓰지 못한다(protect.py).
# 기록하지 않는 것: 무인 실행(HARNESS_UNATTENDED=1)의 지시문, chat.sh가 새 세션에 넣는 글, 다른 세션·서브에이전트·시스템 알림, /명령(뒤에 말이 없거나 Claude Code 기본 명령일 때).
# 첫 줄이 "<이름> 승인"이면 .claude/handoff/승인기록.md에 승인을, "요구가 바뀌었어"로 시작하면 설계 확인 취소를 적는다(protect.py가 본다).
#   "관문 2 승인, 로고는 그대로", "관문 ③ 승인할게."처럼 뒤에 쉼표와 말이 있거나 "승인할게·승인합니다·승인해" 꼴이어도 받는다.
#   이름은 아는 것(관문 ⓪~③, 설계 확인, 성공 기준, 제출 전, 문제 확정)만 적는다. 승인처럼 보이는데 적지 못했으면 사용자와 세션에 알린다.
# 이 파일은 Git이 추적하지 않는다(.gitignore). 채팅에 쓴 비밀번호도 그대로 남으므로 비밀번호는 채팅에 쓰지 않는다.
# 평소에는 stdout에 아무것도 쓰지 않는다(UserPromptSubmit의 stdout은 대화에 들어간다). 실패해도 대화를 막지 않는다.
#   승인을 적었으면(관문 ③·제출 전 빼고) 다음 단계 전에 swap-now.sh --if-over를 실행하라는 알림을 대화에 넣는다.
# 적지 못하면 받은 글을 .claude/state/ctx/user-broken/에 두고, 대화에 한 줄로 알리고, user-hook-err를 남긴다(있으면 교대 검사가 막는다).
# 원문의 앞부분이 바뀌었는지 보려고 크기와 지문을 user-sha에 적는다(사용자가 맨 끝에 덧붙이는 것은 괜찮다).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
[[ "${HARNESS_UNATTENDED:-}" == "1" ]] && exit 0
IN="$(cat)"
C="$ROOT/.claude/state/ctx"
fail() {  # 사용자의 말을 적지 못함
  umask 077; mkdir -p "$C/user-broken"
  local b; b="$C/user-broken/$(date '+%Y%m%d-%H%M%S')-$$.txt"; printf '%s\n' "$IN" > "$b" 2>/dev/null
  echo "$(date '+%F %T') $1 (받은 글: .claude/state/ctx/user-broken/${b##*/})" >> "$C/user-hook-err"
  echo "!! 방금 사용자의 말을 사용자지시.md에 적지 못했습니다($1). 일하기 전에 사용자에게 알리세요."
  exit 0
}
jq -e 'type == "object" and has("hook_event_name")' <<<"$IN" > /dev/null 2>&1 || fail "훅 입력을 읽지 못함"
[[ -n "$(jq -r '.agent_id // empty' <<<"$IN" 2>/dev/null)" ]] && exit 0
SID="$(jq -r '.session_id // "?"' <<<"$IN" 2>/dev/null)"
EV="$(jq -r '.hook_event_name // empty' <<<"$IN" 2>/dev/null)"
case "$EV" in
  UserPromptSubmit)
    KIND="채팅"
    jq -e 'has("prompt")' <<<"$IN" > /dev/null 2>&1 || fail "훅 입력에 사용자의 말(prompt)이 없음"
    TEXT="$(jq -r '.prompt // empty' <<<"$IN" 2>/dev/null)"
    case "$TEXT" in
      ""|"자동 교대(chat.sh)로 이어진 새 세션입니다."*|"Another Claude session sent a message"*|"<agent-message"*|"<task-notification"*|"<system-reminder>"*|"[SYSTEM NOTIFICATION"*|"[Cross-session idle notice]"*) exit 0 ;;
    esac
    [[ "$TEXT" =~ ^/[a-z:_-]+[[:space:]]*$ ]] && exit 0
    [[ "$TEXT" =~ ^/(clear|compact|model|effort|help|exit|quit|config|login|logout|resume|context|cost|permissions|hooks|memory|mcp|plugin|fast)[[:space:]] ]] && exit 0
    [[ "$TEXT" =~ ^/btw[[:space:]] ]] && KIND="곁말" ;;
  PostToolUse)
    [[ "$(jq -r '.tool_name // empty' <<<"$IN" 2>/dev/null)" == "AskUserQuestion" ]] || exit 0
    KIND="질문 창의 답"
    TEXT="$(jq -r '((.tool_response.answers? // .tool_input.answers?) // {}) | to_entries[] | "질문: \(.key)\n답: \(.value)"' <<<"$IN" 2>/dev/null)"
    # 답의 모양이 바뀌어 뽑지 못하면 받은 그대로 적는다(answers가 있는데 비었으면 답하지 않고 닫은 것)
    [[ -n "$TEXT" ]] || TEXT="$(jq -r 'if ((.tool_response | type == "object" and has("answers")) or (.tool_input | type == "object" and has("answers"))) then empty else (.tool_response // empty | if type == "string" then . else tojson end | .[0:1500]) end' <<<"$IN" 2>/dev/null)"
    [[ -n "$TEXT" ]] || exit 0 ;;
  *) exit 0 ;;
esac
F="$ROOT/.claude/handoff/사용자지시.md"
mkdir -p "$ROOT/.claude/handoff" "$ROOT/.claude/state/ctx"
umask 077
# 줄이 줄어 있으면 사라진 흔적을 남긴다(아래에서 기준을 새로 적기 전에). handoff-check.sh가 알린다.
SAVED="$(cat "$ROOT/.claude/state/ctx/user-lines" 2>/dev/null)"; NOW=0; [[ -f "$F" ]] && NOW="$(wc -l < "$F" | tr -d ' ')"
if [[ "$SAVED" =~ ^[0-9]+$ ]] && (( ${NOW:-0} < SAVED )); then
  echo "$(date '+%F %T') ${SAVED}줄 → ${NOW:-0}줄" >> "$ROOT/.claude/state/ctx/user-lost"
fi
if [[ ! -f "$F" ]]; then
  printf '# 사용자 지시\n\n훅이 사용자의 말을 그대로 적는 파일입니다. 세션은 고치지 못합니다. 사용자는 맨 끝에 직접 덧붙일 수 있습니다.\n' > "$F"
fi
mark() {  # check: 앞부분이 그대로인지 본다 · save: 지금 크기와 지문을 적는다
  python3 -I - "$1" "$F" "$C" <<'PYEOF' 2>/dev/null
import hashlib, os, sys, time
mode, f, c = sys.argv[1:]
s = os.path.join(c, "user-sha"); raw = open(f, "rb").read()
if mode == "check":
    try: v = open(s).read().split()
    except FileNotFoundError: sys.exit(0)
    if len(v) == 2 and v[0].isdigit() and hashlib.sha256(raw[:int(v[0])]).hexdigest() != v[1]:
        with open(os.path.join(c, "user-tamper"), "a", encoding="utf-8") as g: g.write(time.strftime("%F %T") + " 앞 " + v[0] + "바이트가 바뀜\n")
else:
    with open(s, "w") as g: g.write(f"{len(raw)} {hashlib.sha256(raw).hexdigest()}\n")
PYEOF
}
mark check
{ printf '\n### %s · %s · 세션 %s\n' "$(date '+%F %T')" "$KIND" "${SID:0:8}" && sed 's/^/> /' <<<"$TEXT"; } 2>/dev/null >> "$F" || fail "사용자지시.md에 쓰지 못함"
mark save
wc -l < "$F" | tr -d ' ' > "$ROOT/.claude/state/ctx/user-lines"   # handoff-check.sh가 줄이 줄었는지 본다
[[ "$KIND" == "채팅" ]] || exit 0
TEXT="$TEXT" python3 -I - "$ROOT" "${SID:0:8}" <<'PYEOF'
import hashlib, json, os, re, sys, time, unicodedata
root, sid = sys.argv[1:3]
def canon(s):
    """'성공기준', '관문 0'처럼 쳐도 같은 이름으로 본다."""
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", unicodedata.normalize("NFC", s)))
    return {x.replace(" ", ""): x for x in ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")}.get(k, unicodedata.normalize("NFC", s).strip())
first = unicodedata.normalize("NFC", os.environ["TEXT"].lstrip().split("\n", 1)[0]).strip()
TAIL = r"승인(?:\s*(?:할게요?|합니다|해요?|함|이요|이야|했어|한다))?\s*(?:[.!,~]|$)"
KNOWN = ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준", "제출 전", "문제 확정")
# 승인 뒤 첫 줄 나머지에 질문·부정·인용·망설임이 있으면 승인으로 적지 않는다("승인, 이라고 쓰면 되니?", "승인...은 아직")
DOUBT = re.compile(r"^\s*[.…]|[?？]|아니|아냐|않|말고|하지\s*마|안\s*(?:해|할|함|돼|됨)|보류|취소|철회|반려|거절|거부|번복|되돌|아님|말아|멈춰|중단|아직|예시|라고|잠깐|나중")
m = re.match(r"^(.{1,20}?)\s*" + TAIL, first)
doubt = bool(m and DOUBT.search(first[m.end():]))
if first.startswith("요구가 바뀌었어"): name, kind = "설계 확인", "취소"
elif m and canon(m.group(1)) in KNOWN and not doubt: name, kind = canon(m.group(1)), "승인"
else:
    if re.search(r"(?:^|\s)" + TAIL, first):   # "미승인."·"비승인."은 알리지 않는다
        msg = ("승인으로 기록하지 않았습니다: 첫 줄에 질문이나 부정하는 말이 함께 있습니다. 승인이면 첫 줄에 '관문 ③ 승인'만 쓰고 다른 말은 다음 줄에 쓰세요." if doubt
               else "승인으로 기록하지 않았습니다: 관문 이름을 알아보지 못했습니다. 승인이면 첫 줄에 '관문 ③ 승인'이나 '설계 확인 승인'처럼 다시 쳐 주세요.")
        print(json.dumps({"systemMessage": msg, "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "(훅 알림) " + msg + " 세션은 사용자에게 이 말을 전하고, 승인으로 보고 진행하지 마세요."}}, ensure_ascii=False))
    sys.exit(0)
try:
    with open(os.path.join(root, "설계_요약.md"), "rb") as f: h = hashlib.sha256(f.read()).hexdigest()[:16]
except FileNotFoundError: h = "없음"
if kind == "승인" and name == "설계 확인" and h == "없음": kind = "보류(설계_요약.md 없음)"
if kind == "승인" and name == "성공 기준" and not os.path.exists(os.path.join(root, "성공기준.md")): kind = "보류(성공기준.md 없음)"
p = os.path.join(root, ".claude/handoff/승인기록.md")
new = not os.path.exists(p)
with open(p, "a", encoding="utf-8") as f:
    if new: f.write("# 승인 기록\n\n훅이 사용자의 승인을 적는 파일입니다. 세션은 고치지 못합니다. (시각 | 이름 | 승인·취소 | 설계_요약.md 지문 | 세션)\n\n")
    f.write(f"- {time.strftime('%F %T')} | {name} | {kind} | {h} | {sid}\n")
# 관문 승인 뒤 교대 확인을 세션이 잊지 않게 알린다(2차 실습: 18:04 설계 확인 승인 뒤 swap-now를 부르지 않음). 끝 관문(관문 ③·제출 전)은 다음 단계가 없다
if kind == "승인" and name not in ("관문 ③", "제출 전"):
    msg = (f"{name} 승인을 승인기록.md에 적었습니다. 이 승인으로 다음 단계를 시작한다면, 시작하기 전에 "
           ".claude/scripts/swap-now.sh --if-over 를 실행하세요(컨텍스트가 기준 이상이면 교대 절차가 나오고, 아래면 그대로 이어 갑니다). "
           "다른 승인을 더 기다리는 중이면 그 승인을 받은 뒤에 실행합니다.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "(훅 알림) " + msg}}, ensure_ascii=False))
PYEOF
exit 0
