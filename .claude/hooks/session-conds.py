#!/usr/bin/env python3
"""SessionStart 훅: 조건과 실패를 글자 그대로 보여 준다. settings.json이 두 번 부른다(2와 3 = 시작글 2/3과 3/3).
SubagentStart 훅: 서브에이전트에게 같은 글을 보낸다(a1과 a2). 부를 때마다 decisions.md를 새로 읽는다.
  규칙 파일(.claude/rules/)은 쓰지 않는다: 서브에이전트가 세션을 시작할 때의 옛 내용을 받는다(2026-12-04에 시험함).
왜 나누나: 훅이 넣는 글의 한도(10,000자)가 훅 하나마다 따로다. 1/3(session-start.py)에 함께 넣으면 조건이 늘 때 자리가 없다.
"""
import json, os, sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib


def jstr(v):
    """jq -r '… // empty'와 같다: null·false는 빈 글자, 글자는 그대로, 나머지는 JSON(jq처럼 2칸 들여쓰기)."""
    if v is None or v is False: return ""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=2)


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    part = (sys.argv[1] if len(sys.argv) > 1 else "") or "2"
    agent_type = ""
    if part.startswith("a"):
        try: d = json.loads(raw)
        except ValueError: d = None
        if isinstance(d, dict): agent_type = jstr(d.get("agent_type")).rstrip("\n")
    try: out = harness_lib.run_py(ROOT, ".claude/scripts/records.py", "conds", part, agent_type).stdout.rstrip("\n")
    except Exception: out = ""
    if not out:
        out = (f"!! 조건과 실패({part})를 만들지 못했습니다(records.py 고장). 사용자나 메인에 알리고, "
               f"일하기 전에 {ROOT}/.claude/state/decisions.md에서 [조건]과 [실패] 줄을 직접 읽으세요.")
    if part.startswith("a"):
        harness_lib.emit({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": out}})
    else:
        harness_lib.utf8_stdio(); print(out)
    sys.exit(0)


main()
