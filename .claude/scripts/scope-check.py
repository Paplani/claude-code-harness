#!/usr/bin/env python3
"""서브에이전트가 쓰기 범위 밖을 바꿨는지, 부르기 전과 후의 파일 경로와 내용(sha256)을 비교해 찾는다.
사용법: .claude/scripts/scope-check.py before
        .claude/scripts/scope-check.py after <에이전트>[,<에이전트>...] [메인이 직접 고친 경로...]
범위는 .claude/harness.json의 scope를 읽는다(한 곳에만 적는다). 동시에 부른 에이전트는 함께 적는다.
scope에 없는 에이전트(general-purpose 등)는 protect.py와 같은 규칙으로 본다(harness_lib.scope_ok): "기타"가 있으면 그 목록,
  없으면 앱 코드·.claude/(보고서 폴더 말고)·CLAUDE.md 밖은 범위 안.
한계: 동시에 부른 에이전트끼리 서로의 폴더를 스크립트로 바꾼 것은 구별하지 못한다(직접 쓰기는 protect.py가 막는다).
after: 범위 밖 변경이 없으면 exit 0, 있으면 목록을 출력하고 exit 1. 빌드 산출물과 실행 기록은 보지 않는다.
.env처럼 비밀이 든 파일은 내용을 읽지 않고 크기와 수정 시각만 비교한다. 사용자지시.md는 훅이 쓰므로 뺀다.
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import hashlib, json, os, subprocess, sys, unicodedata
root, mode, rest = ROOT, (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
sys.path.insert(0, os.path.join(root, ".claude/scripts"))
sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
import harness_lib
snap = os.path.join(root, ".claude/state/ctx/scope-before.json")
nfc = lambda s: unicodedata.normalize("NFC", s)
CONF = json.load(open(os.path.join(root, ".claude/harness.json"), encoding="utf-8"))
IGNORE = set(CONF.get("ignore", []))
SKIP = (".claude/state/ctx/", ".claude/state/logs/", ".claude/state/run.lock/", ".claude/state/chat.lock/", ".claude/state/review-jobs/", ".claude/local/")
def skip(p):
    parts = p.split("/")
    return p.startswith(SKIP) or IGNORE & set(parts) or parts[-1] == ".DS_Store" \
        or p in (".claude/state/status", nfc(".claude/handoff/사용자지시.md"), nfc(".claude/handoff/승인기록.md"))
def ls(*a):
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", *a], capture_output=True, check=True).stdout.decode()
    return [x for x in out.split("\0") if x]
def take():
    r = {}
    for p in set(ls("-c", "-o", "--exclude-standard") + ls("-o", "-i", "--exclude-standard")):
        q = nfc(p)
        if skip(q): continue
        f = os.path.join(root, p)
        if not os.path.lexists(f): continue
        b = os.path.basename(q)
        if os.path.islink(f): r[q] = "link:" + os.readlink(f)
        elif (b == ".env" or b.startswith(".env.")) and not b.startswith(".env.example"):
            s = os.stat(f); r[q] = f"meta:{s.st_size}:{s.st_mtime_ns}"
        else:
            with open(f, "rb") as fh: r[q] = hashlib.sha256(fh.read()).hexdigest()
    return r
if mode == "before":
    os.makedirs(os.path.dirname(snap), exist_ok=True)
    now = take(); json.dump(now, open(snap, "w")); print(f"기록: 파일 {len(now)}개"); sys.exit(0)
if mode != "after" or not rest:
    print("사용법: scope-check.py before | after <에이전트>[,...] [메인이 고친 경로...]", file=sys.stderr); sys.exit(2)
if not os.path.exists(snap):
    print("before 기록이 없습니다. 에이전트를 부르기 전에 scope-check.py before를 실행하세요", file=sys.stderr); sys.exit(2)
SCOPE = {k: [nfc(x) for x in v] for k, v in CONF["scope"].items()}
APP = [nfc(x) for x in CONF.get("app", [])]
agents, mine = [a.strip() for a in rest[0].split(",") if a.strip()], [nfc(m).removeprefix("./") for m in rest[1:]]
if not agents: print("에이전트 이름을 주세요", file=sys.stderr); sys.exit(2)
own = lambda p: any(p == s.rstrip("/") or (s.endswith("/") and p.startswith(s)) for s in mine)
# 팀 방식: 작업 범위(task.json의 scope)도 함께 지켜야 한다
TSCOPE, TTASK = [], ""
if harness_lib.team(root, CONF):
    _k = harness_lib.task_of(harness_lib.branch(root))
    _m = harness_lib.task_meta(root, _k[2]) if _k else None
    if _m: TSCOPE, TTASK = _m.get("scope") or [], _k[2]
in_task = lambda p: not TSCOPE or harness_lib.task_scope_ok(p, TSCOPE, TTASK)
inside = lambda p: own(p) or (in_task(p) and any(harness_lib.scope_ok(a, p, SCOPE, APP) or (a in SCOPE and p == ".claude/state/reports") for a in agents))
old, now = json.load(open(snap)), take()
out = [(("새 파일" if p not in old else "지움" if p not in now else "고침"), p)
       for p in sorted(set(old) | set(now)) if old.get(p) != now.get(p) and not inside(p)]
for k, p in out: print(f"범위 밖 {k}: {p}")
print(f"범위 밖 변경 {len(out)}개 ({', '.join(agents)})")
sys.exit(1 if out else 0)
