#!/usr/bin/env bash
# 검토 결과의 지적이 지적 표에 빠짐없이 있는지 본다. 빠진 것이 있으면 exit 1.
# 사용법: .claude/scripts/findings-check.sh <검토 결과 파일> <지적 표 파일>
#   검토 결과: "### 지적 N" 제목과 마지막 "지적 합계: N" 줄.  지적 표: | 번호 | 문제 | 심각도 | 처리 | 이유 | 원문 위치 |
set -uo pipefail
[[ $# -eq 2 ]] || { echo "사용법: findings-check.sh <검토 결과 파일> <지적 표 파일>" >&2; exit 2; }
exec python3 -I - "$@" <<'PYEOF'
import re, sys
a = open(sys.argv[1], encoding="utf-8").read(); b = open(sys.argv[2], encoding="utf-8").read()
want = [int(x) for x in re.findall(r"^#{2,4}\s*지적\s*(\d+)", a, re.M)]
m = re.search(r"지적 합계\s*[:：]\s*(\d+)", a); bad = []
if not m: bad.append("검토 결과에 '지적 합계'가 없습니다. 직접 세어 확인하세요")
elif int(m.group(1)) != len(set(want)): bad.append(f"검토 결과의 지적 합계({m.group(1)})와 제목 수({len(set(want))})가 다릅니다")
rows = {}
for x in b.splitlines():
    c = [y.strip() for y in x.strip().strip("|").split("|")]
    if x.strip().startswith("|") and len(c) >= 6 and re.fullmatch(r"(?:지적\s*)?\d+", c[0]): rows[int(re.sub(r"\D", "", c[0]))] = c
for n in sorted(set(want)):
    if n not in rows: bad.append(f"지적 {n}이 표에 없습니다"); continue
    c = rows[n]
    if c[3] not in ("고침", "사용자가 정함", "버림"): bad.append(f"지적 {n}의 처리는 고침·사용자가 정함·버림 중 하나여야 합니다: {c[3] or '빈칸'}")
    if not c[4]: bad.append(f"지적 {n}의 이유가 비었습니다")
    if not c[5]: bad.append(f"지적 {n}의 원문 위치가 비었습니다")
print("\n".join(bad) or f"지적 {len(set(want))}개가 모두 표에 있습니다")
sys.exit(1 if bad else 0)
PYEOF
