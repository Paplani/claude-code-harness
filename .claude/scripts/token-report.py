#!/usr/bin/env python3
"""구현과 검토에 쓴 토큰을 같은 방법으로 잰다: 새 입력 + 출력 + 캐시 쓰기 (캐시 읽기는 뺀다).
  구현 = context-guard.py가 적어 둔 이 프로젝트의 메인·에이전트 대화 기록.  검토 = review-usage.log(Codex·Neon은 그 계정 한도라 따로 한 줄, 비율에 넣지 않음).
사용법: .claude/scripts/token-report.py [검토 비율 기준 %, 기본 30]
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import glob, json, os, sys
root, limit = ROOT, float(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else "30")
def total(paths):
    seen = {}
    for p in paths:
        try: f = open(p, encoding="utf-8")
        except OSError: continue
        with f:
            for l in f:
                try: d = json.loads(l)
                except ValueError: continue
                m = d.get("message") or {}; u = m.get("usage") if d.get("type") == "assistant" else None
                if not u: continue
                v = (u.get("input_tokens") or 0) + (u.get("output_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                k = m.get("id") or d.get("uuid"); seen[k] = max(seen.get(k, 0), v)     # 한 응답이 여러 줄로 나뉘어 적힌다
    return sum(seen.values())
try: mains = [x for x in open(os.path.join(root, ".claude/state/ctx/transcripts"), encoding="utf-8").read().splitlines() if x]
except FileNotFoundError: mains = []
agents = [a for m in mains for a in glob.glob(glob.escape(m.removesuffix(".jsonl")) + "/subagents/*.jsonl")]
M, A = total(mains), total(agents)
rv, n, miss = 0, 0, 0
ext = {}  # codex·agy: 그 계정(OpenAI·Google) 한도에서 나가므로 Claude 비율에 넣지 않는다
NAMES = {"codex": "Codex", "agy": "Neon"}
try:
    for l in open(os.path.join(root, ".claude/state/logs/review-usage.log"), encoding="utf-8"):
        try: d = json.loads(l)
        except ValueError: miss += 1; continue
        if d.get("status") == "skipped": continue
        e = d.get("engine") or "claude"
        v = [d.get(k) for k in ("input", "output", "cache_write")]
        if v[0] is None and v[1] is None: miss += 1; continue
        if e != "claude":
            x = ext.setdefault(e, [0, 0]); x[0] += 1; x[1] += (v[0] or 0) + (v[1] or 0); continue
        n += 1; rv += sum(x or 0 for x in v)
except FileNotFoundError: pass
print("| 쓴 곳 | 토큰 |\n|---|---|")
print(f"| 메인 세션 {len(mains)}개 | {M:,} |\n| 에이전트 {len(agents)}개 | {A:,} |\n| **구현 합** | **{M+A:,}** |\n| **검토 {n}번** | **{rv:,}** |")
for e, (c, s) in sorted(ext.items()):
    print(f"| {NAMES.get(e, e)} 검토 {c}번 (그 계정 한도, 비율에 넣지 않음) | {s:,} |")
if not M + A: print("\n구현 토큰 기록이 없어 비율을 알 수 없습니다."); sys.exit(0)
pct = rv * 100 / (M + A)
print(f"\n검토 비율 {pct:.1f}% (기준 {limit:g}%) — " + ("기준 안" if pct <= limit else "**기준을 넘음. 검토를 빼지 말고 사용자에게 알리세요**"))
if miss: print(f"잰 값이 없는 검토 {miss}번은 빠져 있습니다.")
