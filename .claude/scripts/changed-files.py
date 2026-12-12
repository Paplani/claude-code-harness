#!/usr/bin/env python3
"""이번 세션에서 고친 파일을 뽑는다: 세션을 시작할 때의 커밋과 지금(커밋 안 한 것 포함)을 비교한다.
12개를 넘으면 폴더와 개수로 묶는다. 인계·기록 파일은 뺀다. 출력을 인계 9절에 그대로 넣는다.
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import collections, os, subprocess, sys, unicodedata
root = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else ROOT
def git(*a):
    return subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", *a], capture_output=True, text=True)
try: start = open(os.path.join(root, ".claude/state/ctx/start-commit")).read().strip()
except FileNotFoundError: start = ""
sys.path.insert(0, os.path.join(root, ".claude/scripts"))
sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
import harness_lib
team = harness_lib.team(root)
files = set()
if start and start != "없음" and git("cat-file", "-e", start + "^{commit}").returncode == 0:
    if team:   # 팀 방식: 이 브랜치의 자기 커밋만 센다(main을 병합해 들어온 남의 변경은 빼고) + 커밋 안 한 변경
        for c in git("rev-list", "--first-parent", "--no-merges", f"{start}..HEAD").stdout.split():
            files |= set(git("diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", c).stdout.split("\0"))
        files |= set(git("diff", "--name-only", "-z", "--no-renames", "HEAD").stdout.split("\0"))
    else:
        files |= set(git("diff", "--name-only", "-z", "--no-renames", start).stdout.split("\0"))
else:   # 시작 커밋을 모르거나 커밋이 아직 없으면 올린 파일 전부(인덱스)
    files |= set(git("ls-files", "-z").stdout.split("\0"))
files |= set(git("ls-files", "-o", "--exclude-standard", "-z").stdout.split("\0"))
nfc = lambda s: unicodedata.normalize("NFC", s)
out = sorted({nfc(f) for f in files if f} - {nfc(".claude/handoff/인계.md"), nfc(".claude/handoff/승인기록.md"), nfc(".claude/handoff/사용자지시.md")})
out = [f for f in out if not f.startswith((".claude/state/", ".claude/reviews/") + ((".claude/tasks/",) if team else ()))]
if not out: print("- 없음")
elif len(out) <= 12:
    for f in out: print(f"- {f}")
else:
    c = collections.Counter("/".join(f.split("/")[:2]) + "/" if f.count("/") >= 2 else (f.split("/")[0] + "/" if "/" in f else f) for f in out)
    for k in sorted(c): print(f"- {k} ({c[k]}개)" if k.endswith("/") else f"- {k}")
