#!/usr/bin/env python3
"""Antigravity(외부 오케스트레이터)와 Claude Code 하네스를 잇는 브리지 스크립트.
사용자가 Antigravity 창에서 승인·지시를 내리면, 터미널을 옮기지 않고 하네스 규격 그대로 기록하고 run.py를 이어갈 수 있게 한다.
Claude 세션은 protect.py가 이 스크립트의 실행을 막는다(자체 승인 방지).
사용자가 터미널에서 승인할 때는 approve.py를 쓴다(이 스크립트의 approve --continue를 부르고 출처를 "터미널"로 남긴다).

사용법:
  .claude/scripts/agy-bridge.py say "<사용자의 말>"
  .claude/scripts/agy-bridge.py approve [--continue] "<관문 이름>" ["추가 지시"]
  .claude/scripts/agy-bridge.py cancel ["변경 사유"]
  .claude/scripts/agy-bridge.py brief
  .claude/scripts/agy-bridge.py status
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
if len(sys.argv) < 2 or not sys.argv[1]:
    print("사용법: agy-bridge.py say|approve|cancel|status|brief ...", file=sys.stderr); sys.exit(2)
import hashlib, os, re, subprocess, sys, time, unicodedata

root, cmd, args = ROOT, sys.argv[1], sys.argv[2:]
U = os.path.join(root, ".claude/handoff/사용자지시.md")
A = os.path.join(root, ".claude/handoff/승인기록.md")
S = os.path.join(root, ".claude/state/status")
C = os.path.join(root, ".claude/state/ctx")
KNOWN = ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준", "제출 전", "문제 확정")
# 기록에 남길 출처. 기본은 agy(Antigravity), approve.py는 "터미널"로 부른다
SRC = re.sub(r"[^0-9A-Za-z가-힣_-]", "", unicodedata.normalize("NFC", os.environ.get("BRIDGE_SOURCE", "")))[:12] or "agy"


def nfc(s):
    return unicodedata.normalize("NFC", s)


def canon(s):
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", nfc(s)))
    return {x.replace(" ", ""): x for x in ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")}.get(k, nfc(s).strip())


sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(root, ".claude", "scripts"))
import harness_lib
# 팀 방식: 쓸 수 없는 상태에서는 기록하지 않는다. 작업 브랜치에서는 허용 목록의 승인만 받고(기능 = 관문 ①·②, 공통 = 없음), 취소는 받지 않는다
TEAM, TINFO = harness_lib.team(root), {}
if TEAM and cmd in ("say", "approve", "cancel"):
    _ok, _why, TINFO = harness_lib.writable_state(root, None, TEAM)
    if not _ok:
        print(f"팀 방식: 지금은 기록할 수 없는 상태입니다. {_why}", file=sys.stderr); sys.exit(2)


def summary_sha():
    try:
        with open(os.path.join(root, "설계_요약.md"), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:16]
    except FileNotFoundError:
        return "없음"


def append_user(text):
    """record-user.py와 동일한 형식으로 사용자지시.md에 덧붙이고 user-sha·user-lines를 갱신한다."""
    os.makedirs(os.path.dirname(U), exist_ok=True)
    os.makedirs(C, exist_ok=True)
    os.umask(0o077)
    lines_file = os.path.join(C, "user-lines")
    sha_file = os.path.join(C, "user-sha")
    if os.path.exists(U):
        raw_before = open(U, "rb").read()
        now_lines = raw_before.count(b"\n")
        if os.path.exists(lines_file):
            saved = open(lines_file, encoding="utf-8").read().strip()
            if saved.isdigit() and now_lines < int(saved):
                with open(os.path.join(C, "user-lost"), "a", encoding="utf-8") as g:
                    g.write(f"{time.strftime('%F %T')} {saved}줄 → {now_lines}줄\n")
        if os.path.exists(sha_file):
            v = open(sha_file, encoding="utf-8").read().split()
            if len(v) == 2 and v[0].isdigit() and hashlib.sha256(raw_before[:int(v[0])]).hexdigest() != v[1]:
                with open(os.path.join(C, "user-tamper"), "a", encoding="utf-8") as g:
                    g.write(f"{time.strftime('%F %T')} 앞 {v[0]}바이트가 바뀜\n")
    else:
        with open(U, "w", encoding="utf-8") as f:
            f.write("# 사용자 지시\n\n훅이 사용자의 말을 그대로 적는 파일입니다. 세션은 고치지 못합니다. 사용자는 맨 끝에 직접 덧붙일 수 있습니다.\n")
    before_lines = len(open(U, encoding="utf-8").read().splitlines())
    quoted = "\n".join("> " + ln for ln in nfc(text).splitlines())
    block = f"\n### {time.strftime('%F %T')} · 채팅({SRC}) · 세션 {SRC}\n{quoted}\n"
    with open(U, "a", encoding="utf-8") as f:
        f.write(block)
    raw_after = open(U, "rb").read()
    with open(sha_file, "w", encoding="utf-8") as g:
        g.write(f"{len(raw_after)} {hashlib.sha256(raw_after).hexdigest()}\n")
    after_lines = len(raw_after.decode("utf-8", errors="replace").splitlines())
    with open(lines_file, "w", encoding="utf-8") as g:
        g.write(f"{after_lines}\n")
    return before_lines + 3, after_lines


def append_approval(name, kind):
    os.makedirs(os.path.dirname(A), exist_ok=True)
    new = not os.path.exists(A)
    h = summary_sha()
    with open(A, "a", encoding="utf-8") as f:
        if new:
            f.write("# 승인 기록\n\n훅이 사용자의 승인을 적는 파일입니다. 세션은 고치지 못합니다. (시각 | 이름 | 승인·취소 | 설계_요약.md 지문 | 세션)\n\n")
        f.write(f"- {time.strftime('%F %T')} | {name} | {kind} | {h} | {SRC}" + (f" | {harness_lib.user_name(root)}" if TEAM else "") + "\n")
    return h


def set_continue():
    os.makedirs(os.path.dirname(S), exist_ok=True)
    with open(S, "w", encoding="utf-8") as f:
        f.write("CONTINUE\n")


if cmd == "say":
    if not args or not args[0].strip():
        print("사용법: agy-bridge.py say \"<사용자의 말>\"", file=sys.stderr)
        sys.exit(2)
    a, b = append_user(args[0].strip())
    print(f"사용자지시.md {a}~{b}줄 기록")
    sys.exit(0)

if cmd == "approve":
    cont = False
    rest = []
    for x in args:
        if x == "--continue":
            cont = True
        else:
            rest.append(x)
    if not rest:
        print("사용법: agy-bridge.py approve [--continue] \"<관문 이름>\" [\"추가 지시\"]", file=sys.stderr)
        sys.exit(2)
    name = canon(rest[0])
    extra = rest[1].strip() if len(rest) > 1 else ""
    if name not in KNOWN:
        print(f"알 수 없는 관문 이름입니다: {rest[0]} (가능: {', '.join(KNOWN)})", file=sys.stderr)
        sys.exit(2)
    if TEAM and name not in harness_lib.TEAM_APPROVE.get(TINFO.get("kind"), ()):
        print(f"팀 방식에서 이 브랜치는 '{name}' 승인을 받지 않습니다(기능 브랜치: 관문 ①·②만, 공통 브랜치: 없음). 요구사항·설계 승인은 공통 작업 PR을 관리인이 승인하는 것으로 합니다", file=sys.stderr)
        sys.exit(2)
    if name == "설계 확인" and summary_sha() == "없음":
        print("설계_요약.md가 없어 설계 확인을 승인할 수 없습니다", file=sys.stderr)
        sys.exit(2)
    if name == "성공 기준" and not os.path.exists(os.path.join(root, "성공기준.md")):
        print("성공기준.md가 없어 성공 기준을 승인할 수 없습니다", file=sys.stderr)
        sys.exit(2)
    msg = f"{name} 승인" + (f"\n{extra}" if extra else "")
    a, b = append_user(msg)
    h = append_approval(name, "승인")
    if cont:
        set_continue()
    print(f"승인 기록: {name} (지문 {h}, 사용자지시 {a}~{b}줄)" + (" · status=CONTINUE" if cont else ""))
    sys.exit(0)

if cmd == "cancel":
    if TEAM:
        print("팀 방식에서는 승인을 취소하지 않습니다. 설계 변경은 공통 작업 브랜치(common/…)에서 PR로 올리세요", file=sys.stderr); sys.exit(2)
    reason = args[0].strip() if args else ""
    msg = "요구가 바뀌었어" + (f": {reason}" if reason else "")
    a, b = append_user(msg)
    h = append_approval("설계 확인", "취소")
    print(f"설계 확인 취소 기록 (지문 {h}, 사용자지시 {a}~{b}줄)")
    sys.exit(0)

if cmd == "status":
    st = open(S, encoding="utf-8").read().strip() if os.path.exists(S) else "없음"
    print("=== status ===")
    print(st)
    print("\n=== 최근 승인 기록 ===")
    if os.path.exists(A):
        ap_lines = [x for x in open(A, encoding="utf-8").read().splitlines() if x.startswith("- ")]
        print("\n".join(ap_lines[-5:]) if ap_lines else "없음")
    else:
        print("없음")
    print("\n=== git status ===")
    gs = subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", "status", "--short"], capture_output=True, text=True).stdout.strip()
    print(gs or "깨끗함")
    H = os.path.join(root, ".claude/handoff/인계.md")
    if os.path.exists(H):
        print("\n=== 인계 첫 표 ===")
        for ln in open(H, encoding="utf-8").read().splitlines():
            if ln.startswith("## "):
                break
            if ln.startswith("|"):
                print(ln)
    sys.exit(0)

if cmd == "brief":
    """Antigravity 새 대화 또는 /compact 직후 프로젝트 상태를 1화면으로 복원한다."""
    st = open(S, encoding="utf-8").read().strip() if os.path.exists(S) else "없음"
    print(f"=== [브리핑] status ===\n{st}")
    print("\n=== 최근 승인 기록 ===")
    if os.path.exists(A):
        ap_lines = [x for x in open(A, encoding="utf-8").read().splitlines() if x.startswith("- ")]
        print("\n".join(ap_lines[-5:]) if ap_lines else "없음")
    else:
        print("없음")
    H = os.path.join(root, ".claude/handoff/인계.md")
    if os.path.exists(H):
        ht = re.sub(r"<!--.*?-->", "", nfc(open(H, encoding="utf-8", errors="replace").read()), flags=re.S)
        tbl, secs, cur = [], {}, ""
        for ln in ht.splitlines():
            m = re.match(r"^##\s+(\d+)\.\s*(.+)$", ln)
            if m:
                cur = m.group(1); secs[cur] = [f"## {cur}. {m.group(2)}"]; continue
            if not cur and ln.startswith("|"):
                tbl.append(ln)
            elif cur in ("1", "2", "5", "8") and ln.strip():
                secs[cur].append(ln.strip())
        print("\n=== 인계 핵심 ===")
        print("\n".join(tbl))
        for k in ("1", "2", "5", "8"):
            if k in secs:
                print("\n".join(secs[k][:8]))
    D = os.path.join(root, ".claude/state/decisions.md")
    if os.path.exists(D):
        dlines = [ln.strip() for ln in nfc(open(D, encoding="utf-8", errors="replace").read()).splitlines() if ln.startswith("|") and not re.match(r"^\|\s*[-:]+", ln)]
        rows_ = dlines[1:] if len(dlines) > 1 else []
        print(f"\n=== decisions.md (총 {len(rows_)}줄, 끝 5줄) ===")
        print("\n".join(rows_[-5:]) if rows_ else "없음")
    import glob
    reps = sorted(glob.glob(os.path.join(root, ".claude/state/reports/*.md")), key=os.path.getmtime)[-5:]
    revs = sorted(glob.glob(os.path.join(root, ".claude/reviews/*.md")), key=os.path.getmtime)[-3:]
    print("\n=== 최근 보고서·검토 ===")
    for p_ in reps + revs:
        print(f"- {os.path.relpath(p_, root)}")
    sys.exit(0)

print(f"알 수 없는 명령: {cmd} (say | approve | cancel | status | brief)", file=sys.stderr)
sys.exit(2)
