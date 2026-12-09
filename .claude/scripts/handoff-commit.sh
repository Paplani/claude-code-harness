#!/usr/bin/env bash
# 인계를 커밋한다. 교대·단계 끝·관문에서 git commit 대신 이것을 쓴다.
# 사용법: .claude/scripts/handoff-commit.sh [--swap] "<커밋 메시지>" [경로...]
#   --swap   교대할 때. 인계 '교대' 행을 '준비됨'으로 쓴다(없으면 '진행 중').
#   경로     주면 그 경로와 인계.md만 커밋한다(범위 밖 쓰기로 멈출 때 등. 먼저 올려 둔 다른 파일은 넣지 않는다). 없으면 git add -A.
# 순서: 인계의 작성·Git·9절·교대 행을 채움 → 커밋 전 검사(handoff-check.sh --pre) → 걸리면 커밋하지 않고 끝(exit 1)
#       → 커밋 → 커밋 뒤 검사 → 통과하면 .claude/state/ctx/handoff-ok에 HEAD를 적는다(context-guard.sh가 본다).
# Git 행에는 커밋 전 HEAD를 적는다. 검사는 "그 다음 커밋에 인계.md가 있고, 그 뒤 커밋은 인계.md만"이면 맞다고 본다.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
rm -f "$ROOT/.claude/state/ctx/handoff-ok"   # 어떤 이유로 끝나든 지난 성공 표시는 지운다. 이번 실행이 끝까지 통과해야만 다시 적는다
SWAP=0; [[ "${1:-}" == "--swap" ]] && { SWAP=1; shift; }
MSG="${1:-}"; [[ -n "${MSG// /}" ]] || { echo "커밋 메시지를 주세요: handoff-commit.sh [--swap] \"메시지\" [경로...]" >&2; exit 2; }
shift
H=".claude/handoff/인계.md"
[[ -f "$ROOT/$H" ]] || { echo "인계.md가 없습니다. 양식(.claude/handoff/_양식.md)대로 먼저 쓰세요" >&2; exit 2; }
for p in "$@"; do [[ -e "$ROOT/$p" || -n "$(git -C "$ROOT" ls-files -- "$p")" ]] || { echo "없는 경로: $p" >&2; exit 2; }; done
CF="$("$ROOT/.claude/scripts/changed-files.sh" "$ROOT")" || { echo "고친 파일을 뽑지 못했습니다(changed-files.sh)" >&2; exit 1; }

# 1. 채우기
python3 -I - "$ROOT" "$SWAP" "$CF" "$@" <<'PYEOF' || exit 1
import os, re, subprocess, sys, time, unicodedata
root, swap, cf, paths = sys.argv[1], sys.argv[2] == "1", sys.argv[3], sys.argv[4:]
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
PYEOF

# 2. 커밋 전 검사
if ! WHY="$("$ROOT/.claude/scripts/handoff-check.sh" --pre "$ROOT" 2>&1)"; then
  echo "인계 검사에 걸려 커밋하지 않았습니다. 아래를 고치고 다시 실행하세요:"; echo "$WHY"; exit 1
fi
[[ -n "$WHY" ]] && echo "$WHY"

# 3. 커밋
if (( $# )); then   # 경로를 주면 그 경로와 인계만 커밋한다(먼저 올려 둔 다른 파일은 올린 채로 남는다)
  git -C "$ROOT" add -A -- "$H" "$@" || exit 1
  if git -C "$ROOT" diff --cached --quiet -- "$H" "$@"; then echo "바뀐 것이 없어 커밋하지 않았습니다"
  else git -C "$ROOT" commit -q -m "$MSG" -- "$H" "$@" || { echo "커밋하지 못했습니다" >&2; exit 1; }; fi
else
  # git add -A 전 안전 점검: 비밀 키·인증서나 대용량 파일(>10MB)이 실수로 커밋되는 것을 막는다
  if ! SAFE_ERR="$(python3 -I - "$ROOT" <<'PYEOF' 2>&1
import os, re, subprocess, sys
root = sys.argv[1]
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
if bad:
    print("\n".join(bad)); sys.exit(1)
PYEOF
  )"; then
    echo "커밋 전 안전 점검에 걸려 커밋하지 않았습니다(.gitignore에 넣거나 제거하세요):"; echo "$SAFE_ERR"; exit 1
  fi
  git -C "$ROOT" add -A || exit 1
  if git -C "$ROOT" diff --cached --quiet; then echo "바뀐 것이 없어 커밋하지 않았습니다"
  else git -C "$ROOT" commit -q -m "$MSG" || { echo "커밋하지 못했습니다" >&2; exit 1; }; fi
fi

# 4. 커밋 뒤 검사
if ! WHY="$("$ROOT/.claude/scripts/handoff-check.sh" "$ROOT" 2>&1)"; then
  echo "커밋했지만 인계 검사에 걸렸습니다. 아래를 고치고 다시 실행하세요(그 커밋에는 인계.md만 들어갑니다):"; echo "$WHY"; exit 1
fi
mkdir -p "$ROOT/.claude/state/ctx"
git -C "$ROOT" rev-parse -q --verify HEAD > "$ROOT/.claude/state/ctx/handoff-ok"
echo "인계 커밋 $(git -C "$ROOT" rev-parse --short=7 HEAD) · 검사 통과 · 교대 행: $( ((SWAP)) && echo 준비됨 || echo 진행 중)"
