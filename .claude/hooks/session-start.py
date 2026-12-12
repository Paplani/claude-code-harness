#!/usr/bin/env python3
"""SessionStart 훅 (startup · clear · compact · resume): 인계와 실행 상태를 넣고, 인계와 실제를 비교한 표를 보여 준다.
  startup·clear : 이 세션의 시작 커밋과 시각을 적는다(고친 파일을 뽑는 기준). compact·resume은 바꾸지 않는다.
                  앞 세션의 시작 커밋은 prev-start에 남긴다("대조할 것"을 뽑는 기준). 그사이 커밋이 없었으면 바꾸지 않는다.
  compact       : 교대 알림 기록을 지우고, 인계가 옛것일 수 있다고 알린다.
다른 claude 프로세스가 이 폴더에서 살아 있으면(둘째 창) 기준 파일을 덮어쓰지 않고 맨 위에 알린다(ctx/owner).
보여 줄 글은 records.py가 9,000자 아래로 만든다(훅이 넣는 글이 10,000자를 넘으면 앞 2,000자만 보인다). 이것이 시작글 1/3이고, 조건과 실패(2/3, 3/3)는 session-conds.py가 보여 준다.
"""
import json, os, re, subprocess, sys, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

H = os.path.join(ROOT, ".claude/handoff/인계.md")
U = os.path.join(ROOT, ".claude/handoff/사용자지시.md")
C = os.path.join(ROOT, ".claude/state/ctx")


def jstr(v):
    """jq -r '… // empty'와 같다: null·false는 빈 글자, 글자는 그대로, 나머지는 JSON(jq처럼 2칸 들여쓰기)."""
    if v is None or v is False: return ""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=2)


def cat(path):
    """셸의 $(cat 파일 2>/dev/null): 없으면 빈 글자, 끝의 줄바꿈은 뗀다."""
    return harness_lib.read_text(path).rstrip("\n")


def put(path, text):
    try:
        with open(path, "w", encoding="utf-8") as f: f.write(text)
    except OSError:
        pass


def filled(path):
    """셸의 [[ -s 파일 ]]: 있고 비어 있지 않다."""
    try: return os.path.getsize(path) > 0
    except OSError: return False


def git_head():
    try: return subprocess.run(["git", "-C", ROOT, "rev-parse", "-q", "--verify", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError: return ""


def owner_me():
    """claude = 이 훅의 조상 중 셸이 아닌 가장 가까운 프로세스(훅은 sh -c로 실행된다). 못 찾으면 가장 먼 조상 셸. (pid 글자, 이름)"""
    me = p = os.getpid()
    for _ in range(10):
        pp = harness_lib.ppid(p)
        if pp <= 1: break
        p = pp
        if harness_lib.pname(p) not in harness_lib.SHELLS: break
    return (str(p), harness_lib.pname(p)) if p != me else ("", "")


def team_head(team, okay, why, info):
    """팀 방식의 머리글: 지금 작업, 쓸 수 없는 상태면 그 이유, main의 공유 문서가 바뀌었는지, 담당이 다른지."""
    if not okay:
        return (f"!! 팀 방식: 지금은 작업할 수 없는 상태입니다. {why}\n"
                "   이 창에서는 파일을 고치거나 커밋하지 말고(훅이 막습니다) 먼저 사용자에게 이 사실을 알리세요. 읽기는 됩니다. 아래 기록은 다른 작업의 것일 수 있습니다.")
    m, me = info.get("meta") or {}, harness_lib.user_name(ROOT)
    out = [f"[팀] 작업 {info['task']}({harness_lib.KIND_KO[info['kind']]} 작업) · 브랜치 {info['branch']} · 담당 {m.get('owner', '?')} · 범위 {', '.join(m.get('scope') or []) or '없음'}. "
           "브랜치를 옮기거나 main을 합치는 일은 사용자가 터미널에서 .claude/scripts/task.py로 합니다. 끝난 작업의 결정은 .claude/tasks/에 있습니다."]
    if m.get("owner") and m["owner"] != me: out.append(f"!! 이 작업의 담당은 {m['owner']}입니다(지금 사용자: {me}). 사용자에게 알리세요.")
    try:
        ob = f"origin/{team['base']}"
        mb = subprocess.run(["git", "-C", ROOT, "merge-base", ob, "HEAD"], capture_output=True, text=True).stdout.strip()
        if mb and subprocess.run(["git", "-C", ROOT, "diff", "--quiet", mb, ob, "--", *team["shared"]], capture_output=True).returncode == 1:
            out.append(f"!! {team['base']}의 공유 문서(요구사항·설계)가 바뀌었습니다. 사용자에게 이 세션을 끝낸 뒤 터미널에서 `.claude/scripts/task.py sync`를 실행해 달라고 하세요(세션이 열려 있으면 task.py가 돌지 않습니다).")
    except OSError:
        pass
    return "\n".join(out)


def main():
    try: d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError: d = None
    src = sid = ""                                   # 입력을 읽지 못하면 빈 글자
    if isinstance(d, dict):
        src = (jstr(d.get("source")) or "startup").rstrip("\n")
        sid = jstr(d.get("session_id")).rstrip("\n")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", sid): sid = ""
    # 팀 방식: 쓸 수 없는 상태(base 브랜치, 끝낸 작업, 개인 상태가 다른 작업 것 …)면 기준 파일을 하나도 쓰지 않고 머리글로 알리기만 한다
    team, tok, twhy, tinfo = harness_lib.team(ROOT), True, "", {}
    if team: tok, twhy, tinfo = harness_lib.writable_state(ROOT, None, team)
    if tok: os.makedirs(C, exist_ok=True)

    # 세션 주인: 이 폴더에서 일하는 claude 프로세스 하나를 ctx/owner에 "세션 pid 이름"으로 적는다.
    #   다른 claude가 살아 있으면(둘째 창) 시작 커밋·지금 세션·주인을 덮어쓰지 않고 시작글 맨 위에 알린다.
    #   무인 실행(run.py)은 run.lock이 하나만 돌게 하므로 살아 있는 대화 창이 있어도 이어받는다(run.py가 시작할 때 따로 알린다).
    own, other = os.path.join(C, "owner"), ""
    mypid, myname = owner_me()
    if mypid and filled(own) and os.environ.get("HARNESS_UNATTENDED") != "1":
        v = ((harness_lib.read_text(own).split("\n", 1)[0]).split(None, 2) + ["", "", ""])[:3]
        osid, opid, oname = v[0], v[1], v[2].strip()
        if re.fullmatch(r"[0-9]+", opid) and opid != mypid and harness_lib.alive(opid) and harness_lib.pname(opid) == oname:
            other = f"{osid[:8]} (pid {opid})"
    if not other and tok:
        if mypid and sid: put(own, f"{sid} {mypid} {myname}\n")
        if src in ("startup", "clear") or not filled(os.path.join(C, "start-commit")):
            old, head = cat(os.path.join(C, "start-commit")), git_head()
            if re.fullmatch(r"[0-9a-f]{40}", old) and old != head: put(os.path.join(C, "prev-start"), old + "\n")
            put(os.path.join(C, "start-commit"), (head or "없음") + "\n")
        if sid: put(os.path.join(C, "current-session"), sid + "\n")   # swap-now.py가 지금 세션을 찾는다
    if tok and sid and not filled(os.path.join(C, sid + ".start")): put(os.path.join(C, sid + ".start"), f"{int(time.time())}\n")

    if src == "compact":
        if sid and tok:
            for ext in (".soft", ".hard", ".miss"):
                try: os.remove(os.path.join(C, sid + ext))
                except OSError: pass
        head = "=== 방금 대화가 압축됐습니다. 아래 인계는 옛것일 수 있습니다. 커밋 안 한 변경과 맞춰 보기 전에는 파일을 고치지 마세요. ==="
        line = ""                                    # 방금 압축 직전에 pre-compact.py가 적은 줄
        for x in harness_lib.read_text(os.path.join(ROOT, ".claude/state/logs/ctx-events.log")).split("\n"):
            if "요약(" in x: line = x
        cols = line.split(" | ")
        last = cols[2] if len(cols) > 2 else ""
        soft = ""
        for x in harness_lib.read_text(os.path.join(ROOT, ".claude/hooks/ctx.conf")).split("\n"):
            m = re.match(r"CTX_SOFT_TOKENS=([0-9]*)", x)
            if m: soft = m.group(1)
        if re.fullmatch(r"[0-9]+", last) and re.fullmatch(r"[0-9]+", soft) and int(last) < int(soft) and "요약(auto" in line:
            j = harness_lib.read_json(os.path.join(C, sid + ".json"))
            model = jstr(j.get("model")).rstrip("\n") if isinstance(j, dict) else ""
            head += f"""
!! 교대 기준({soft})보다 작은 {last} 토큰에서 자동 압축됐습니다. 이대로는 교대가 일어나지 않고 압축만 반복됩니다. 사용자에게 알리세요. 원인은 둘 중 하나입니다.
   (1) 지금 모델({model or '이름 모름'})의 컨텍스트가 100만 토큰보다 작다 → .claude/hooks/ctx.conf의 CTX_SOFT_TOKENS·CTX_TOKENS·CTX_GATE_TOKENS를 압축이 일어난 {last}보다 충분히 작게 낮춘다(사용자가 고친다).
   (2) .claude/settings.json의 autoCompactWindow·idleCompaction이 적용되지 않았다."""
    else:
        head = f"=== 세션 시작({src}): 아래 인계가 앞 세션이 남긴 상태입니다. 대화 기억보다 파일과 Git을 믿되, 비교표에서 다른 것이 있으면 멈추고 사용자에게 알리세요. ==="
    if other:
        head = f"""!! 이 폴더에 다른 Claude 세션이 열려 있습니다: 세션 {other}. 하네스는 메인 세션을 한 번에 하나만 씁니다.
   이 창에서는 파일을 고치거나 커밋하지 말고, 먼저 사용자에게 이 사실을 알리세요. 다른 창을 닫은 뒤 이 창에서 /clear 하면 이 창이 이어받습니다.
{head}"""
    if team: head = team_head(team, tok, twhy, tinfo) + "\n" + head
    try: out = harness_lib.run_py(ROOT, ".claude/scripts/records.py", "start", head).stdout.rstrip("\n")
    except Exception: out = ""
    harness_lib.utf8_stdio()
    if out:
        print(out)
    else:
        print(head)
        print("!! 시작글을 만들지 못했습니다(records.py 고장). 사용자에게 알리고, 아래 파일을 직접 읽으세요.")
        print(f"{H} · {U} · {ROOT}/.claude/state/decisions.md · {ROOT}/.claude/handoff/승인기록.md · {ROOT}/.claude/state/status")
    sys.exit(0)


main()
