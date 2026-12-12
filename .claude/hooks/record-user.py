#!/usr/bin/env python3
"""UserPromptSubmit·PostToolUse(AskUserQuestion) 훅: 사용자가 한 말과 고른 답을 그대로 .claude/handoff/사용자지시.md에 덧붙인다.
세션이 사용자의 말을 바꾸거나 빠뜨리지 못하게 하는 장치다. 세션은 이 파일을 쓰지 못한다(protect.py).
기록하지 않는 것: 무인 실행(HARNESS_UNATTENDED=1)의 지시문, chat.py가 새 세션에 넣는 글, 다른 세션·서브에이전트·시스템 알림, /명령(뒤에 말이 없거나 Claude Code 기본 명령일 때).
첫 줄이 "<이름> 승인"이면 .claude/handoff/승인기록.md에 승인을, "요구가 바뀌었어"로 시작하면 설계 확인 취소를 적는다(protect.py가 본다).
  "관문 2 승인, 로고는 그대로", "관문 ③ 승인할게."처럼 뒤에 쉼표와 말이 있거나 "승인할게·승인합니다·승인해" 꼴이어도 받는다.
  이름은 아는 것(관문 ⓪~③, 설계 확인, 성공 기준, 제출 전, 문제 확정)만 적는다. 승인처럼 보이는데 적지 못했으면 사용자와 세션에 알린다.
이 파일은 Git이 추적하지 않는다(.gitignore). 채팅에 쓴 비밀번호도 그대로 남으므로 비밀번호는 채팅에 쓰지 않는다.
평소에는 stdout에 아무것도 쓰지 않는다(UserPromptSubmit의 stdout은 대화에 들어간다). 실패해도 대화를 막지 않는다.
  승인을 적었으면(관문 ③·제출 전 빼고) 다음 단계 전에 swap-now.py --if-over를 실행하라는 알림을 대화에 넣는다.
적지 못하면 받은 글을 .claude/state/ctx/user-broken/에 두고, 대화에 한 줄로 알리고, user-hook-err를 남긴다(있으면 교대 검사가 막는다).
원문의 앞부분이 바뀌었는지 보려고 크기와 지문을 user-sha에 적는다(사용자가 맨 끝에 덧붙이는 것은 괜찮다).
"""
import hashlib, json, os, re, sys, time, traceback, unicodedata

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

C = os.path.join(ROOT, ".claude/state/ctx")
F = os.path.join(ROOT, ".claude/handoff/사용자지시.md")
SP = r"[ \t\n\r\f\v]"                                # 셸 정규식의 [[:space:]]
SKIP = ("자동 교대(chat.py)로 이어진 새 세션입니다.", "자동 교대(chat.py)로 이어진 새 세션입니다.", "Another Claude session sent a message", "<agent-message", "<task-notification",
        "<system-reminder>", "[SYSTEM NOTIFICATION", "[Cross-session idle notice]")
BUILTIN = "clear|compact|model|effort|help|exit|quit|config|login|logout|resume|context|cost|permissions|hooks|memory|mcp|plugin|fast"


def jstr(v):
    """jq -r '… // empty'와 같다: null·false는 빈 글자, 글자는 그대로, 나머지는 JSON(jq처럼 2칸 들여쓰기)."""
    if v is None or v is False: return ""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=2)


def given(v):
    """jq의 //가 받아들이는 값(null·false가 아님)."""
    return v is not None and v is not False


def newlines(path):
    """wc -l: 줄바꿈 글자 수."""
    with open(path, "rb") as f: return f.read().count(b"\n")


def append(path, text):
    try:
        with open(path, "a", encoding="utf-8") as f: f.write(text)
    except OSError:
        pass


def fail(raw, why):
    """사용자의 말을 적지 못함: 받은 글을 따로 두고, 표시를 남기고, 대화에 알린다."""
    os.umask(0o077)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.txt"
    try:
        os.makedirs(os.path.join(C, "user-broken"), exist_ok=True)
        with open(os.path.join(C, "user-broken", name), "w", encoding="utf-8", errors="replace") as f: f.write(raw + "\n")
    except OSError:
        pass
    append(os.path.join(C, "user-hook-err"), f"{harness_lib.now()} {why} (받은 글: .claude/state/ctx/user-broken/{name})\n")
    print(f"!! 방금 사용자의 말을 사용자지시.md에 적지 못했습니다({why}). 일하기 전에 사용자에게 알리세요.")
    sys.exit(0)


def answers(d):
    """AskUserQuestion의 답을 "질문: …\\n답: …"으로 뽑는다. 답의 모양이 바뀌어 뽑지 못하면 받은 그대로 적는다."""
    tr, ti = d.get("tool_response"), d.get("tool_input")
    a = tr.get("answers") if isinstance(tr, dict) else None
    if not given(a): a = ti.get("answers") if isinstance(ti, dict) else None
    if not given(a): a = {}
    pairs = list(a.items()) if isinstance(a, dict) else list(enumerate(a)) if isinstance(a, list) else []
    text = "\n".join(f"질문: {k if isinstance(k, str) else harness_lib.compact(k)}\n답: {v if isinstance(v, str) else harness_lib.compact(v)}" for k, v in pairs).rstrip("\n")
    if text: return text
    # answers가 있는데 비었으면 답하지 않고 닫은 것
    if (isinstance(tr, dict) and "answers" in tr) or (isinstance(ti, dict) and "answers" in ti) or not given(tr): return ""
    return (tr if isinstance(tr, str) else harness_lib.compact(tr))[:1500].rstrip("\n")


def mark(mode):
    """check: 앞부분이 그대로인지 본다 · save: 지금 크기와 지문을 적는다. 실패해도 넘어간다."""
    try:
        s = os.path.join(C, "user-sha")
        with open(F, "rb") as f: raw = f.read()
        if mode == "check":
            try:
                with open(s) as g: v = g.read().split()
            except FileNotFoundError:
                return
            if len(v) == 2 and v[0].isdigit() and hashlib.sha256(raw[:int(v[0])]).hexdigest() != v[1]:
                with open(os.path.join(C, "user-tamper"), "a", encoding="utf-8") as g: g.write(harness_lib.now() + " 앞 " + v[0] + "바이트가 바뀜\n")
        else:
            with open(s, "w") as g: g.write(f"{len(raw)} {hashlib.sha256(raw).hexdigest()}\n")
    except Exception:
        pass


def canon(s):
    """'성공기준', '관문 0'처럼 쳐도 같은 이름으로 본다."""
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", unicodedata.normalize("NFC", s)))
    return {x.replace(" ", ""): x for x in ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")}.get(k, unicodedata.normalize("NFC", s).strip())


def approval(text, sid, team=None, tinfo=None):
    """채팅의 첫 줄이 승인이나 요구 변경이면 승인기록.md에 적는다.
    팀 방식(team): 작업 브랜치에서는 허용 목록의 승인만 받는다(기능 = 관문 ①·②, 공통 = 없음). 요구사항·설계 승인은 공통 작업 PR의 승인으로 한다.
    요구 변경도 승인을 취소하지 않는다(설계 변경은 공통 작업 브랜치에서 올린다). 적는 줄의 여섯째 칸에 승인자 이름을 더한다."""
    first = unicodedata.normalize("NFC", text.lstrip().split("\n", 1)[0]).strip()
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
        return
    who = ""
    if team:
        allowed = harness_lib.TEAM_APPROVE.get((tinfo or {}).get("kind"), ())
        if kind == "취소" or name not in allowed:
            if kind == "취소": msg = "팀 방식에서는 이 말로 승인을 취소하지 않습니다. 설계 변경은 공통 작업 브랜치(common/…)에서 PR로 올리세요. 바뀌는 곳은 decisions.md에 남겨 두세요."
            else: msg = (f"'{name} 승인'은 기록하지 않았습니다. 팀 방식에서 요구사항·설계 승인은 공통 작업 PR을 관리인이 승인하는 것으로 합니다"
                         + ("(이 기능 브랜치에서 받는 승인: 관문 ①, 관문 ②)." if allowed else "(공통 작업 브랜치에서는 승인 말을 받지 않습니다)."))
            print(json.dumps({"systemMessage": msg, "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "(훅 알림) " + msg + " 세션은 사용자에게 이 말을 전하세요."}}, ensure_ascii=False))
            return
        who = " | " + harness_lib.user_name(ROOT)
    try:
        with open(os.path.join(ROOT, "설계_요약.md"), "rb") as f: h = hashlib.sha256(f.read()).hexdigest()[:16]
    except FileNotFoundError: h = "없음"
    if kind == "승인" and name == "설계 확인" and h == "없음": kind = "보류(설계_요약.md 없음)"
    if kind == "승인" and name == "성공 기준" and not os.path.exists(os.path.join(ROOT, "성공기준.md")): kind = "보류(성공기준.md 없음)"
    p = os.path.join(ROOT, ".claude/handoff/승인기록.md")
    new = not os.path.exists(p)
    with open(p, "a", encoding="utf-8") as f:
        if new: f.write("# 승인 기록\n\n훅이 사용자의 승인을 적는 파일입니다. 세션은 고치지 못합니다. (시각 | 이름 | 승인·취소 | 설계_요약.md 지문 | 세션)\n\n")
        f.write(f"- {harness_lib.now()} | {name} | {kind} | {h} | {sid}{who}\n")
    # 관문 승인 뒤 교대 확인을 세션이 잊지 않게 알린다(2차 실습: 18:04 설계 확인 승인 뒤 swap-now를 부르지 않음). 끝 관문(관문 ③·제출 전)은 다음 단계가 없다
    if kind == "승인" and name not in ("관문 ③", "제출 전"):
        msg = (f"{name} 승인을 승인기록.md에 적었습니다. 이 승인으로 다음 단계를 시작한다면, 시작하기 전에 "
               ".claude/scripts/swap-now.py --if-over 를 실행하세요(컨텍스트가 기준 이상이면 교대 절차가 나오고, 아래면 그대로 이어 갑니다). "
               "다른 승인을 더 기다리는 중이면 그 승인을 받은 뒤에 실행합니다.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "(훅 알림) " + msg}}, ensure_ascii=False))


def main():
    if os.environ.get("HARNESS_UNATTENDED") == "1": sys.exit(0)
    harness_lib.utf8_stdio()
    raw = sys.stdin.buffer.read().decode("utf-8", "replace").replace("\x00", "").rstrip("\n")
    try: d = json.loads(raw)
    except ValueError: d = None
    if not (isinstance(d, dict) and "hook_event_name" in d): fail(raw, "훅 입력을 읽지 못함")
    if jstr(d.get("agent_id")): sys.exit(0)
    sid = (jstr(d.get("session_id")) or "?").rstrip("\n")
    ev = jstr(d.get("hook_event_name")).rstrip("\n")
    if ev == "UserPromptSubmit":
        kind = "채팅"
        if "prompt" not in d: fail(raw, "훅 입력에 사용자의 말(prompt)이 없음")
        text = jstr(d.get("prompt")).replace("\x00", "").rstrip("\n")
        if not text or text.startswith(SKIP): sys.exit(0)
        if re.fullmatch(rf"/[a-z:_-]+{SP}*", text): sys.exit(0)
        if re.match(rf"/({BUILTIN}){SP}", text): sys.exit(0)
        if re.match(rf"/btw{SP}", text): kind = "곁말"
    elif ev == "PostToolUse":
        if jstr(d.get("tool_name")).rstrip("\n") != "AskUserQuestion": sys.exit(0)
        kind = "질문 창의 답"
        text = answers(d).replace("\x00", "")
        if not text: sys.exit(0)
    else:
        sys.exit(0)

    # 팀 방식: 쓸 수 없는 상태(base 브랜치, 끝낸 작업, 개인 상태가 다른 작업 것 …)에서는 아무것도 적지 않는다. 지금 놓인 기록이 다른 작업 것일 수 있다
    team, tinfo = harness_lib.team(ROOT), {}
    if team:
        okay, why, tinfo = harness_lib.writable_state(ROOT, sid if sid != "?" else None, team)
        if not okay:
            if ev == "UserPromptSubmit":
                msg = f"팀 방식: 지금은 작업할 수 없는 상태라 사용자의 말을 기록하지 않았습니다. {why}"
                print(json.dumps({"systemMessage": msg, "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "(훅 알림) " + msg + " 세션은 파일을 고치지 말고 사용자에게 이 말을 전하세요."}}, ensure_ascii=False))
            sys.exit(0)

    for x in (os.path.join(ROOT, ".claude/handoff"), C):
        try: os.makedirs(x, exist_ok=True)
        except OSError: pass
    os.umask(0o077)
    # 줄이 줄어 있으면 사라진 흔적을 남긴다(아래에서 기준을 새로 적기 전에). handoff-check.py가 알린다.
    saved, now = harness_lib.read_text(os.path.join(C, "user-lines")).rstrip("\n"), 0
    if os.path.isfile(F):
        try: now = newlines(F)
        except OSError: now = 0
    if re.fullmatch(r"[0-9]+", saved) and now < int(saved):
        append(os.path.join(C, "user-lost"), f"{harness_lib.now()} {saved}줄 → {now}줄\n")
    if not os.path.isfile(F):
        try:
            with open(F, "w", encoding="utf-8") as f:
                f.write("# 사용자 지시\n\n훅이 사용자의 말을 그대로 적는 파일입니다. 세션은 고치지 못합니다. 사용자는 맨 끝에 직접 덧붙일 수 있습니다.\n")
        except OSError:
            pass
    mark("check")
    try:
        with open(F, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"\n### {harness_lib.now()} · {kind} · 세션 {sid[:8]}\n" + "".join("> " + x + "\n" for x in text.split("\n")))
    except (OSError, UnicodeError):
        fail(raw, "사용자지시.md에 쓰지 못함")
    mark("save")
    try:
        n = newlines(F)                              # handoff-check.py가 줄이 줄었는지 본다
        with open(os.path.join(C, "user-lines"), "w") as f: f.write(f"{n}\n")
    except OSError:
        pass
    if kind != "채팅": sys.exit(0)
    try: approval(text, sid[:8], team, tinfo)
    except Exception: traceback.print_exc()       # 원본처럼 오류는 stderr에만 남기고 대화는 막지 않는다
    sys.exit(0)


main()
