#!/usr/bin/env python3
"""관문 요약팩을 자동 생성한다. 메인 세션이 여러 보고서를 일일이 열어 취합하느라 컨텍스트를 쓰지 않게 한다.
사용법: .claude/scripts/gate-pack.py <관문이름> [토큰비율(기본 30)]
출력:   .claude/state/reports/<관문이름>_요약팩.md (표준 출력에는 5줄 요약과 파일 경로)
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib
if len(sys.argv) < 2 or not sys.argv[1]:
    print(f"{sys.argv[0]}: 관문 이름을 주세요 (예: 관문2, 설계확인)", file=sys.stderr); sys.exit(1)
GATE = sys.argv[1]
RATIO = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else "30"
SAFE_GATE = GATE.replace(" ", "_").replace("/", "_")
OUT = ROOT + "/.claude/state/reports/" + SAFE_GATE + "_요약팩.md"
os.makedirs(ROOT + "/.claude/state/reports", exist_ok=True)
import glob, os, re, subprocess, sys, time, unicodedata

root, gate, ratio, out_path = ROOT, GATE, RATIO, OUT
nfc = lambda s: unicodedata.normalize("NFC", s)
reports_dir = os.path.join(root, ".claude/state/reports")
reviews_dir = os.path.join(root, ".claude/reviews")

# 1. 토큰 표
tok = harness_lib.run_py(root, ".claude/scripts/token-report.py", ratio)
tok_md = (tok.stdout or tok.stderr or "(token-report.py 출력 없음)").strip()

# 2. QA 보고서들의 ## 미실행 절 취합
qa_files = sorted(glob.glob(os.path.join(reports_dir, "*_qa_*.md")), key=os.path.getmtime)
unrun = []
for f in qa_files[-20:]:
    txt = nfc(open(f, encoding="utf-8", errors="replace").read())
    m = re.search(r"^##\s*미실행[^\n]*\n(.*?)(?=^##\s|\Z)", txt, re.M | re.S)
    if not m:
        continue
    for ln in m.group(1).splitlines():
        s = ln.strip()
        if not s or s == "없음" or s.startswith("<!--"):
            continue
        if s.startswith(("-", "*")):
            body = s.lstrip("-* ").strip()
            if body and body != "없음":
                unrun.append((os.path.basename(f), body))

# 3. 지적표에서 '버림' 처리된 심각·중요 지적 별도 추출 (편향 견제)
dropped_hi = []
for f in sorted(glob.glob(os.path.join(reports_dir, "*지적표*.md")), key=os.path.getmtime)[-5:]:
    for ln in nfc(open(f, encoding="utf-8", errors="replace").read()).splitlines():
        if not ln.startswith("|"):
            continue
        cols = [c.strip() for c in ln.strip("|").split("|")]
        if len(cols) >= 5 and cols[2] in ("심각", "중요") and "버림" in cols[3]:
            dropped_hi.append((os.path.basename(f), cols[0], cols[1], cols[2], cols[4]))

# 4. 인계 5절(사용자 결정 대기) & 8절(검증 상태)
H = os.path.join(root, ".claude/handoff/인계.md")
sec5, sec8 = [], []
if os.path.exists(H):
    ht = re.sub(r"<!--.*?-->", "", nfc(open(H, encoding="utf-8", errors="replace").read()), flags=re.S)
    cur = ""
    for ln in ht.splitlines():
        m = re.match(r"^##\s+(\d+)\.", ln)
        if m:
            cur = m.group(1); continue
        if ln.strip():
            if cur == "5": sec5.append(ln.strip())
            elif cur == "8": sec8.append(ln.strip())

# 5. 최근 decisions.md 기록 10줄
D = os.path.join(root, ".claude/state/decisions.md")
recent_dec = []
if os.path.exists(D):
    dlines = [ln.strip() for ln in nfc(open(D, encoding="utf-8", errors="replace").read()).splitlines() if ln.startswith("|") and not re.match(r"^\|\s*[-:]+", ln)]
    recent_dec = dlines[1:][-10:] if len(dlines) > 1 else []

# 6. 최근 검토 파일 목록
rev_files = sorted(glob.glob(os.path.join(reviews_dir, "*.md")), key=os.path.getmtime)[-5:] if os.path.isdir(reviews_dir) else []

md = [
    f"# {gate} 관문 요약팩",
    f"\n생성: {time.strftime('%Y-%m-%d %H:%M')}",
    "\n## 1. 사용자 결정 대기 (인계 5절)",
    "\n".join(sec5) if sec5 else "없음",
    "\n## 2. 버림 처리된 심각·중요 지적 (재확인 권장)",
]
if dropped_hi:
    md.append("| 지적표 | 번호 | 심각도 | 문제 | 버린 이유 |")
    md.append("|---|---|---|---|---|")
    for fn, no, prob, sev, why in dropped_hi:
        md.append(f"| {fn} | {no} | {sev} | {prob} | {why} |")
else:
    md.append("없음")

md.append("\n## 3. QA 미실행 항목 모음")
if unrun:
    md.append("| 출처 보고서 | 내용 |")
    md.append("|---|---|")
    for fn, body in unrun:
        md.append(f"| {fn} | {body} |")
else:
    md.append("없음")

md += [
    "\n## 4. 검증 상태 (인계 8절)",
    "\n".join(sec8) if sec8 else "없음",
    "\n## 5. 토큰 사용량",
    tok_md,
    "\n## 6. 최근 결정·기록 (decisions.md 끝 10줄)",
    "\n".join(recent_dec) if recent_dec else "없음",
    "\n## 7. 최근 검토 결과 파일",
    "\n".join(f"- `.claude/reviews/{os.path.basename(f)}`" for f in rev_files) if rev_files else "없음",
    "",
]

with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(md))

rel = os.path.relpath(out_path, root)
print(f"관문 요약팩 생성: {rel}")
print(f"- 사용자 결정 대기: {len(sec5)}줄 · 버린 심각/중요 지적: {len(dropped_hi)}건 · QA 미실행: {len(unrun)}건 · 최근 검토: {len(rev_files)}개")
