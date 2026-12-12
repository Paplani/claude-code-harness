#!/usr/bin/env python3
"""인계를 커밋한다. 교대·단계 끝·관문에서 git commit 대신 이것을 쓴다.
사용법: .claude/scripts/handoff-commit.py [--swap] "<커밋 메시지>" [경로...]
  --swap   교대할 때. 인계 '교대' 행을 '준비됨'으로 쓴다(없으면 '진행 중').
  경로     주면 그 경로와 인계.md만 커밋한다(범위 밖 쓰기로 멈출 때 등. 먼저 올려 둔 다른 파일은 넣지 않는다). 없으면 git add -A.
순서: 인계의 작성·Git·9절·교대 행을 채움 → 커밋 전 검사(handoff-check.py --pre) → 걸리면 커밋하지 않고 끝(exit 1)
      → 커밋 → 커밋 뒤 검사 → 통과하면 .claude/state/ctx/handoff-ok에 HEAD를 적는다(context-guard.py가 본다).
Git 행에는 커밋 전 HEAD를 적는다. 검사는 "그 다음 커밋에 인계.md가 있고, 그 뒤 커밋은 인계.md만"이면 맞다고 본다.
"""
import os, re, subprocess, sys, time, traceback, unicodedata
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib


def say(s=""):
    """표준 출력에 한 줄. git이 같은 출력에 바로 쓰므로 순서가 섞이지 않게 그때그때 내보낸다."""
    print(s, flush=True)


def err(s):
    print(s, file=sys.stderr, flush=True)


def gitrc(*a):
    """git을 그대로 실행한다(출력은 터미널로). 종료 코드를 돌려준다."""
    sys.stdout.flush(); sys.stderr.flush()
    return subprocess.run(["git", "-C", ROOT, *a]).returncode


def gitout(*a):
    """git의 표준 출력(오류 글은 터미널로)."""
    sys.stdout.flush(); sys.stderr.flush()
    return subprocess.run(["git", "-C", ROOT, *a], stdout=subprocess.PIPE, text=True, errors="replace").stdout


def check(*a):
    """handoff-check.py를 돌려 (종료 코드, 출력과 오류를 합친 글)을 돌려준다."""
    r = harness_lib.run_py(ROOT, ".claude/scripts/handoff-check.py", *a, capture_output=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.rstrip("\n")


if harness_lib.team(ROOT):   # 팀 방식: 병합 중이거나 쓸 수 없는 상태(base 브랜치, 끝낸 작업 …)면 커밋하지 않는다
    if harness_lib.merging(ROOT):
        err("병합 중입니다. 충돌을 풀고 커밋한 뒤 다시 하세요"); sys.exit(1)
    _ok, _why, _ = harness_lib.writable_state(ROOT)
    if not _ok:
        err(_why); sys.exit(1)
try: os.remove(ROOT + "/.claude/state/ctx/handoff-ok")   # 어떤 이유로 끝나든 지난 성공 표시는 지운다. 이번 실행이 끝까지 통과해야만 다시 적는다
except OSError: pass
ARGS = sys.argv[1:]
SWAP = bool(ARGS) and ARGS[0] == "--swap"
if SWAP: ARGS = ARGS[1:]
MSG = ARGS[0] if ARGS else ""
if not MSG.replace(" ", ""):
    err('커밋 메시지를 주세요: handoff-commit.py [--swap] "메시지" [경로...]'); sys.exit(2)
PATHS = ARGS[1:]
H = ".claude/handoff/인계.md"
if not os.path.isfile(ROOT + "/" + H):
    err("인계.md가 없습니다. 양식(.claude/handoff/_양식.md)대로 먼저 쓰세요"); sys.exit(2)
for p in PATHS:
    if not (os.path.exists(ROOT + "/" + p) or gitout("ls-files", "--", p).rstrip("\n")):
        err(f"없는 경로: {p}"); sys.exit(2)
r = harness_lib.run_py(ROOT, ".claude/scripts/changed-files.py", ROOT, capture_output=False, stdout=subprocess.PIPE)
if r.returncode:
    err("고친 파일을 뽑지 못했습니다(changed-files.py)"); sys.exit(1)
CF = r.stdout.rstrip("\n")

# 1. 채우기
root, swap, cf, paths = ROOT, SWAP, CF, PATHS
nfc = lambda s: unicodedata.normalize("NFC", s)
git = lambda *a: subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", *a], capture_output=True, text=True).stdout
p = os.path.join(root, ".claude/handoff/인계.md")
t = nfc(open(p, encoding="utf-8").read())
head = git("rev-parse", "-q", "--verify", "--short=7", "HEAD").strip()
left = "없음"
if paths:   # 경로만 커밋하면 나머지는 남는다
    keep = {nfc(".claude/handoff/인계.md"), nfc(".claude/handoff/승인기록.md")}
    ent, dirty = git("status", "--porcelain", "-z", "-uall").split("\0"), []
    while ent:
        x = ent.pop(0)
        if len(x) > 3:
            dirty.append(nfc(x[3:]))
            if x[0] in "RC" and ent: dirty.append(nfc(ent.pop(0)))   # 이름 바꾼 파일의 옛 이름
    want = []
    for x in paths:   # ./a, a/, . 같은 것을 저장소 기준 경로로
        r = os.path.relpath(os.path.normpath(os.path.join(root, x)), root)
        want.append("" if r == "." else nfc(r))
    if any(d not in keep and not any(w == "" or d == w or d.startswith(w + "/") for w in want) for d in dirty): left = "있음"
def row(t, k, v):
    new, n = re.subn(rf"^\|\s*{k}\s*\|.*\|\s*$", lambda m: f"| {k} | {v} |", t, count=1, flags=re.M)
    if not n: sys.exit(f'인계 첫 표에 "{k}" 행이 없습니다. 양식(.claude/handoff/_양식.md)대로 쓰세요')
    return new
t = row(t, "작성", time.strftime("%Y-%m-%d %H:%M"))
t = row(t, "Git", f"마지막 커밋: `{head}` · 커밋 안 한 파일: {left}" if head else f"마지막 커밋: 없음 · 커밋 안 한 파일: {left}")
t = row(t, "교대", "준비됨" if swap else "진행 중")
m = re.search(r"^##\s+9\.[^\n]*\n", t, re.M)
if not m: sys.exit('인계에 "## 9. 이번 세션에서 고친 파일" 절이 없습니다')
e = re.search(r"^##\s", t[m.end():], re.M)
end = m.end() + e.start() if e else len(t)
body = t[m.end():end]
note = "".join(re.findall(r"<!--.*?-->\n?", body, flags=re.S))   # 양식의 안내 글은 둔다
t = t[:m.end()] + note + cf.rstrip("\n") + "\n\n" + t[end:].lstrip("\n")
open(p, "w", encoding="utf-8").write(t)

# 2. 커밋 전 검사
rc, WHY = check("--pre", ROOT)
if rc:
    say("인계 검사에 걸려 커밋하지 않았습니다. 아래를 고치고 다시 실행하세요:"); say(WHY); sys.exit(1)
if WHY: say(WHY)

# 3. 커밋
if PATHS:   # 경로를 주면 그 경로와 인계만 커밋한다(먼저 올려 둔 다른 파일은 올린 채로 남는다)
    if gitrc("add", "-A", "--", H, *PATHS): sys.exit(1)
    if gitrc("diff", "--cached", "--quiet", "--", H, *PATHS) == 0: say("바뀐 것이 없어 커밋하지 않았습니다")
    elif gitrc("commit", "-q", "-m", MSG, "--", H, *PATHS):
        err("커밋하지 못했습니다"); sys.exit(1)
else:
    # git add -A 전 안전 점검: 비밀 키·인증서나 대용량 파일(>10MB)이 실수로 커밋되는 것을 막는다
    try:
        SECRET = re.compile(r"(^|/)(id_rsa|id_ed25519|.*credentials.*\.json|.*secret.*\.json|.*\.(pem|key|p12|pfx))$", re.I)
        ent = subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", "status", "--porcelain", "-z", "-uall"], capture_output=True, text=True).stdout.split("\0")
        bad = []
        while ent:
            x = ent.pop(0)
            if len(x) <= 3: continue
            st, p = x[:2], x[3:]
            if st[0] in "RC" and ent: ent.pop(0)
            if "D" in st: continue
            fp = os.path.join(root, p)
            if not os.path.isfile(fp): continue
            if SECRET.search(p): bad.append(f"비밀·인증 파일로 보입니다: {p}")
            elif os.path.getsize(fp) > 10 * 1024 * 1024: bad.append(f"10MB를 넘는 대용량 파일입니다: {p} ({os.path.getsize(fp)//(1024*1024)}MB)")
        SAFE_ERR = "\n".join(bad) if bad else None
    except Exception:   # 점검이 고장 나도 커밋하지 않는다
        SAFE_ERR = traceback.format_exc().rstrip("\n")
    if SAFE_ERR is not None:
        say("커밋 전 안전 점검에 걸려 커밋하지 않았습니다(.gitignore에 넣거나 제거하세요):"); say(SAFE_ERR); sys.exit(1)
    if gitrc("add", "-A"): sys.exit(1)
    if gitrc("diff", "--cached", "--quiet") == 0: say("바뀐 것이 없어 커밋하지 않았습니다")
    elif gitrc("commit", "-q", "-m", MSG):
        err("커밋하지 못했습니다"); sys.exit(1)

# 4. 커밋 뒤 검사
rc, WHY = check(ROOT)
if rc:
    say("커밋했지만 인계 검사에 걸렸습니다. 아래를 고치고 다시 실행하세요(그 커밋에는 인계.md만 들어갑니다):"); say(WHY); sys.exit(1)
os.makedirs(ROOT + "/.claude/state/ctx", exist_ok=True)
HEAD = gitout("rev-parse", "-q", "--verify", "HEAD")
with open(ROOT + "/.claude/state/ctx/handoff-ok", "w", encoding="utf-8") as f: f.write(HEAD)
say(f"인계 커밋 {gitout('rev-parse', '--short=7', 'HEAD').rstrip(chr(10))} · 검사 통과 · 교대 행: {'준비됨' if SWAP else '진행 중'}")
