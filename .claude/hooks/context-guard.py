#!/usr/bin/env python3
"""PostToolUse 훅: 도구를 쓸 때마다 컨텍스트 크기를 재고, 기준(.claude/hooks/ctx.conf)을 넘으면 알린다.
  첫 기준(CTX_SOFT_TOKENS): 커밋이 없어도 한 번, 그 뒤 CTX_STEP_TOKENS만큼 늘 때마다 "인계부터 고치라"고 알린다. 세션은 닫지 않는다.
  첫 기준을 넘은 뒤 커밋(git commit·handoff-commit.py): 단계가 끝났으면 교대하라고 알린다. 방금 handoff-commit.py --swap으로
    인계를 커밋하고 검사를 통과했으면(ctx/handoff-ok = HEAD, 교대 행 준비됨) 긴 절차 대신 한 줄만 낸다.
  안전망(CTX_TOKENS): 하던 작은 일까지만 하고 교대. 2만 늘 때마다 다시.
  서브에이전트: CTX_AGENT_TOKENS를 넘으면 하던 파일까지만. 2만 늘 때마다 다시.
  메인이 Chrome 도구를 20번 쓰면 에이전트에게 맡기라고 알린다(그 뒤 60번마다).
  연달아 세 번 못 재면 사용자에게 한 번 알린다. 압축되면 session-start.py가 알림 기록을 지운다.
기록: .claude/state/ctx/<세션>.jsonl(추이) · <세션>.json(마지막) · transcripts(토큰 합계용 경로) · .claude/state/logs/ctx-events.log
크기 = 대화 기록(transcript)의 마지막 응답 usage 합계(input + cache_read + cache_creation). 공식 문서에 없는 형식이다.
chat.py 아래(HARNESS_CHAT=1)면 교대 표시 .claude/state/ctx/swap-requested를 남긴다 → swap-on-stop.py가 처리.
"""
import json, os, re, subprocess, sys, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

STATE = os.path.join(ROOT, ".claude/state/ctx")
LOGS = os.path.join(ROOT, ".claude/state/logs")
EVENTS = os.path.join(LOGS, "ctx-events.log")
ID = r"[A-Za-z0-9_-]+"
SP = r"[ \t\n\r\f\v]"                                # 셸 정규식의 [[:space:]]


def jstr(v):
    """jq -r '… // empty'와 같다: null·false는 빈 글자, 글자는 그대로, 나머지는 JSON(jq처럼 2칸 들여쓰기)."""
    if v is None or v is False: return ""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=2)


def cat(path):
    """셸의 $(cat 파일 2>/dev/null): 없으면 빈 글자, 끝의 줄바꿈은 뗀다."""
    return harness_lib.read_text(path).rstrip("\n")


def put(path, text, mode="w"):
    try:
        with open(path, mode, encoding="utf-8") as f: f.write(text)
    except OSError:
        pass


def count(path, default):
    """파일에 적힌 숫자. 없거나 숫자가 아니면 default."""
    v = cat(path)
    return int(v) if re.fullmatch(r"[0-9]+", v) else default


def conf(key, default):
    """ctx.conf의 KEY=숫자 → 없으면 같은 이름의 환경변수 → 없으면 default."""
    v = harness_lib.conf_num(ROOT, key)
    if v: return v
    e = os.environ.get(key, "")
    return int(e) if re.fullmatch(r"[0-9]+", e) and int(e) > 0 else default


def git_out(*a):
    try: return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, errors="replace").stdout
    except OSError: return ""


def note(msg):
    harness_lib.emit({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}})


def basename(p):
    """셸의 basename: 끝의 /는 떼고 마지막 낱말."""
    return os.path.basename(p.rstrip("/")) or ("/" if p.startswith("/") else "")


def mark_sid(path):
    j = harness_lib.read_json(path)
    return jstr(j.get("session_id")).rstrip("\n") if isinstance(j, dict) else ""


def main():
    try: d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError: d = None
    if not isinstance(d, dict): d = {}
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    agent, sid = jstr(d.get("agent_id")).rstrip("\n"), jstr(d.get("session_id")).rstrip("\n")
    tp, tool = jstr(d.get("transcript_path")).rstrip("\n"), jstr(d.get("tool_name")).rstrip("\n")
    cmd = jstr(ti.get("command")).rstrip("\n")
    if not re.fullmatch(ID, sid): sys.exit(0)
    if harness_lib.team(ROOT) and not harness_lib.writable_state(ROOT, sid)[0]: sys.exit(0)   # 팀 방식: 쓸 수 없는 상태면 아무것도 적지 않는다(놓인 개인 상태가 다른 작업 것일 수 있다)
    os.makedirs(STATE, exist_ok=True); os.makedirs(LOGS, exist_ok=True)

    def missed():   # 메인의 토큰을 못 쟀다. 연달아 세 번째에 한 번만 사용자에게 알린다.
        n = count(os.path.join(STATE, sid + ".miss"), 0) + 1
        put(os.path.join(STATE, sid + ".miss"), f"{n}\n")
        if n == 3:
            harness_lib.emit({"systemMessage": "컨텍스트 크기를 세 번 연달아 재지 못했습니다. 교대 알림이 안 나올 수 있으니 /context로 직접 확인해 주세요."})
        sys.exit(0)

    if not tp or not os.path.isfile(tp):
        if agent: sys.exit(0)
        missed()
    if tp not in harness_lib.read_text(os.path.join(STATE, "transcripts")).split("\n"):
        put(os.path.join(STATE, "transcripts"), tp + "\n", "a")

    soft, hard, gap = conf("CTX_SOFT_TOKENS", 400000), conf("CTX_TOKENS", 480000), conf("CTX_STEP_TOKENS", 50000)
    env_effort = os.environ.get("CLAUDE_CODE_EFFORT_LEVEL") or os.environ.get("RUN_EFFORT") or ""

    if agent:
        if not re.fullmatch(ID, agent): sys.exit(0)
        atp = (tp[:-6] if tp.endswith(".jsonl") else tp) + f"/subagents/agent-{agent}.jsonl"
        if not os.path.isfile(atp): sys.exit(0)
        atok, amodel, aeffort = harness_lib.last_usage(atp, 200, main=False)
        if atok is None: sys.exit(0)
        alim, at = conf("CTX_AGENT_TOKENS", 200000), (jstr(d.get("agent_type")) or "?").rstrip("\n")
        aeffort = aeffort or env_effort
        # 대시보드용 현재 작업 요약(파일명 또는 명령 첫 낱말만, .env·비밀 패턴은 비움)
        target = jstr(next((v for v in (ti.get("file_path"), ti.get("path"), ti.get("pattern")) if v is not None and v is not False), None)).rstrip("\n")
        if target:
            target = basename(target)
            if target.startswith(".env") or "secret" in target or "key" in target: target = ""
        elif tool == "Bash" and cmd.split():
            target = basename(cmd.split()[0])
        ad = os.path.join(STATE, "agents"); os.makedirs(ad, exist_ok=True)
        rec = {"agent": agent, "type": at, "session": sid, "tokens": atok, "at": harness_lib.now_iso()}
        for k, v in (("model", amodel), ("effort", aeffort), ("tool", tool), ("target", target)):
            if v: rec[k] = v
        put(os.path.join(ad, agent + ".json"), harness_lib.compact(rec) + "\n")
        if atok < alim: sys.exit(0)
        step, last = (atok - alim) // 20000, cat(os.path.join(ad, agent + ".warned"))
        if step <= (int(last) if re.fullmatch(r"-?[0-9]+", last) else -1): sys.exit(0)
        put(os.path.join(ad, agent + ".warned"), f"{step}\n")
        put(EVENTS, f"{harness_lib.now()} | {sid[:8]} | {atok} | 에이전트 기준 넘음({at} {agent[:8]}, 기준 {alim})\n", "a")
        note(f"[에이전트 컨텍스트 {atok} 토큰, 기준 {alim}] 지금 하던 파일까지만 끝내고 새 일은 시작하지 마세요. 보고서에 끝낸 것과 '남은 일'을 적고, 한 줄 판정은 'FAIL — 남은 일 있음 — 질문 n건 — 보고서 경로'로 돌려주세요. 남은 일은 메인이 새 에이전트에게 맡깁니다.")
        sys.exit(0)

    tokens, mmodel, meffort = harness_lib.last_usage(tp, 400, main=True)
    if tokens is None: missed()
    try: os.remove(os.path.join(STATE, sid + ".miss"))
    except OSError: pass

    # 방금 커밋했는가: Bash의 git commit이나 handoff-commit.py이고 HEAD가 2분 안에 만들어졌으면 작업 경계로 본다
    commit = 0
    if tool == "Bash" and (re.search(rf"git({SP}+-C{SP}+[^ \t\n\r\f\v]+)?{SP}+commit", cmd) or re.search(r"handoff-commit\.py", cmd)):
        ct = git_out("log", "-1", "--format=%ct").strip()
        if re.fullmatch(r"[0-9]+", ct) and int(time.time()) - int(ct) <= 120: commit = 1

    now = harness_lib.now_iso()
    rec = {"session_id": sid, "tokens": tokens, "at": now}
    for k, v in (("model", mmodel), ("effort", meffort or env_effort)):
        if v: rec[k] = v
    put(os.path.join(STATE, sid + ".json"), harness_lib.compact(rec) + "\n")
    put(os.path.join(STATE, sid + ".jsonl"), harness_lib.compact({"at": now, "tokens": tokens, "tool": tool, "commit": commit}) + "\n", "a")

    def event(what):   # 시각 | 세션 | 토큰 | 사건 | 작업 트리 변경 수(0이면 커밋된 상태)
        dirty = git_out("status", "--porcelain").count("\n")
        put(EVENTS, f"{harness_lib.now()} | {sid[:8]} | {tokens} | {what} | 변경 {dirty}개\n", "a")

    def rise(path, step):   # path = 기록 파일, step = 지금 단계. 전에 알린 단계보다 높으면 기록하고 참
        if step > count(path, -1):
            put(path, f"{step}\n"); return True
        return False

    kind = ""
    if tokens >= hard:
        if rise(os.path.join(STATE, sid + ".hard"), (tokens - hard) // 20000): kind = "hard"
    elif tokens >= soft:
        if commit == 1:
            kind = "edge"; rise(os.path.join(STATE, sid + ".soft"), (tokens - soft) // gap)
        elif rise(os.path.join(STATE, sid + ".soft"), (tokens - soft) // gap): kind = "early"
    if tool.startswith("mcp__claude-in-chrome__"):   # 화면 그림이 메인을 가장 빨리 채운다
        n = count(os.path.join(STATE, sid + ".chrome"), 0) + 1
        put(os.path.join(STATE, sid + ".chrome"), f"{n}\n")
        if not kind and (n == 20 or n % 60 == 0):
            note(f"[이 세션의 Chrome 도구 {n}번, 컨텍스트 {tokens} 토큰] 화면 그림이 이 세션을 빨리 채웁니다. 남은 Chrome 작업은 작은 덩어리로 나눠 에이전트 하나(general-purpose)에게 맡기고, 결과는 .claude/state/reports/에 쓰게 한 뒤 결론만 받으세요. 캡처보다 글로 읽게 하세요(get_page_text, read_page). 로그인과 비밀번호 입력은 맡기지 않습니다. 맡길 수 없는 작업이면 이어서 하되 캡처를 줄이세요.")
            sys.exit(0)
    if not kind: sys.exit(0)
    if kind == "hard": event(f"안전망 교대 알림(기준 {hard})")
    elif kind == "edge": event(f"커밋 뒤 교대 알림(기준 {soft})")
    else: event(f"인계 먼저 고치기 알림(기준 {soft})")

    if kind == "early":
        note(f"""[컨텍스트 {tokens} 토큰, 기준 {soft}] 압축에 대비해 지금 인계부터 고치세요.
1. 정한 것과 이유를 .claude/state/decisions.md 맨 아래에 더하고, .claude/handoff/인계.md를 지금 상태로 고친 뒤 .claude/scripts/handoff-commit.py "메시지"로 커밋합니다('교대' 행은 '진행 중'). 세션은 아직 닫지 않습니다.
2. 하던 단계를 이어서 끝냅니다. 새 단계는 시작하지 않습니다.
3. 단계가 끝나면 인계를 다시 고치고 handoff-commit.py --swap "메시지"로 커밋해 교대합니다.""")
        sys.exit(0)

    chat = os.environ.get("HARNESS_CHAT") == "1"
    swap = os.path.join(STATE, "swap-requested")

    def leave_mark(k):   # 같은 세션의 표시가 있으면 그대로 둔다
        if mark_sid(swap) != sid:
            put(swap, harness_lib.compact({"session_id": sid, "epoch": int(time.time()), "kind": k, "at": now}) + "\n")

    # 방금 handoff-commit.py --swap이 인계를 커밋하고 검사를 통과했으면 긴 절차를 다시 내지 않는다
    ok = cat(os.path.join(STATE, "handoff-ok"))
    if kind == "edge" and ok and ok == git_out("rev-parse", "-q", "--verify", "HEAD").rstrip("\n") \
       and any(re.match(r"\|[ \t\r\f\v]*교대[ \t\r\f\v]*\|[ \t\r\f\v]*준비됨", x) for x in harness_lib.read_text(os.path.join(ROOT, ".claude/handoff/인계.md")).split("\n")):
        if chat:
            leave_mark("edge")
            m = f"[교대 — 컨텍스트 {tokens} 토큰] 인계가 커밋되고 검사를 통과했습니다. 이 세션이 띄운 백그라운드 서버·작업을 끝냈으면 사용자에게 한 줄로 알리고 응답을 끝내세요. Stop 훅이 이 세션을 닫고 chat.py가 새 세션을 띄웁니다. 질문으로 끝내지 마세요."
        elif os.environ.get("HARNESS_UNATTENDED") == "1":
            m = f"[교대 — 컨텍스트 {tokens} 토큰] 인계가 커밋되고 검사를 통과했습니다. status 첫 줄이 맞는지 보고 응답을 끝내세요. 실행기가 새 세션을 띄웁니다."
        else:
            m = f"[교대 — 컨텍스트 {tokens} 토큰] 인계가 커밋되고 검사를 통과했습니다. 사용자에게 '/clear 하면 인계 파일로 이어집니다'라고 알리세요."
        note(m)
        sys.exit(0)

    # chat.py 아래면 교대 표시를 남긴다. 같은 세션의 표시가 있으면 그대로 둔다. 실제로 닫는 것은 인계 '교대' 행이 '준비됨'일 때뿐이다.
    if chat:
        leave_mark(kind)
        step6 = """6. 이 세션은 chat.py(대화형 자동 교대) 아래에서 돌고 있습니다. 커밋 전에 이 세션이 띄운 백그라운드 서버·작업(앱 서버, 백그라운드 검토 등)을 끝내거나 결과를 인계.md에 적으세요(세션이 닫힘).
   1~5를 끝냈으면 사용자에게 한 줄로 알리고 응답을 끝내세요. 응답이 끝나면 Stop 훅이 이 세션을 닫고 chat.py가 새 세션을 띄웁니다(5가 통과해야 함). 질문으로 응답을 끝내지 마세요.
   사용자가 교대를 미루라고 하면 .claude/state/ctx/swap-requested를 지우세요."""
    else:
        step6 = """6. 무인 실행(run.py) 중이면 여기서 응답을 끝내세요. 실행기가 새 세션을 띄웁니다.
   사용자와 대화 중이면 사용자에게 '/clear 하면 인계 파일로 이어집니다'라고 알리세요."""
    steps = f"""2. 정한 것과 이유, 지킬 조건, 실패한 방법, 끝난 질문은 .claude/state/decisions.md 맨 아래에 '| 날짜 | [정함|조건|실패|끝남|취소][주제] 내용 | 이유와 근거 |'로 더하세요(있던 줄은 지우거나 고치지 않음. 앞 줄을 거두면 [끝남]이나 [취소] 줄에 (거둠 L줄번호). 조건과 실패는 그 뒤에 사용자가 한 말의 인용이 있어야 거둘 수 있고, 자리를 줄이려고 지우거나 합치지 않음. 사용자가 정한 것은 (사용자지시 37줄 "그 줄의 말 일부")). 다시 쓸 스크립트와 결과는 tools/나 docs/로 옮기세요(임시 폴더는 사라짐).
3. .claude/state/status 첫 줄을 CONTINUE로 쓰세요(관문이면 GATE, 전부 끝났으면 DONE). status는 Git 추적 대상이 아닙니다.
4. .claude/handoff/인계.md와 사용자지시.md를 다시 읽은 뒤, 인계.md를 양식(.claude/handoff/_양식.md)대로 덮어쓰세요. 사용자의 말은 사용자지시.md의 글자 그대로만 옮기고, 반영한 줄 번호를 첫 표에 적으세요. 다음 첫 행동은 파일·명령 수준으로, 파일은 저장소 기준 경로로(만들 파일은 뒤에 (새 파일)). 3절은 '- 일 이름 | 상태 | 남은 것 | 파일', 8절은 '- 대상 | 통과·실패·미검증 | 남은 문제'로 한 줄에 하나씩 적으세요. 작성·Git·교대 행과 9절은 다음 스크립트가 채웁니다.
5. .claude/scripts/handoff-commit.py --swap "메시지"로 커밋하세요(채우기 → 검사 → git add -A·커밋 → 다시 검사). 검사에 걸리면 커밋하지 않으니 고치고 다시 실행하세요. 메시지는 한국어로.
{step6}"""

    if kind == "hard":
        msg = f"""[컨텍스트 안전망 — {tokens} 토큰, 기준 {hard}] 세션 교대 절차를 시작하세요.
1. 지금 하던 작업 단위(파일 하나·서브에이전트 하나)까지만 끝내고 새 작업은 시작하지 마세요.
{steps}"""
    else:
        msg = f"""[작업 경계 교대 — 방금 커밋했고 컨텍스트 {tokens} 토큰(기준 {soft} 이상)]
1. 이 커밋이 단계(또는 문서 하나·관문 준비)를 끝낸 커밋이면 지금 교대하세요(아래 2~6). 단계 중간 커밋이면 그 단계를 끝내고 커밋한 직후 교대하세요. 새 단계는 시작하지 마세요.
   이미 handoff-commit.py --swap으로 인계를 커밋했으면 이 알림은 무시하고 6으로 가세요.
{steps}"""
    note(msg)
    sys.exit(0)


main()
