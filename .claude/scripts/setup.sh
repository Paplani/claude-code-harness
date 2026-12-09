#!/usr/bin/env bash
# 새 프로젝트에서 한 번 실행한다. harness.json이 다 채워졌는지 보고, 허용 명령과 Git 제외 목록을 맞춘다.
# 사용법: .claude/scripts/setup.sh          채움 확인 + 적용
#         .claude/scripts/setup.sh --check  채움만 확인
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
exec python3 -I - "$ROOT" "${1:-}" <<'PYEOF'
import json, os, subprocess, sys
root, mode = sys.argv[1:3]
P = lambda *a: os.path.join(root, *a)
bad = []
try: c = json.load(open(P(".claude/harness.json"), encoding="utf-8"))
except Exception as e: print(f"harness.json을 읽지 못했습니다: {e}"); sys.exit(1)
for k, kind in (("project", str), ("about", str), ("stack", str), ("sources", str), ("screen", bool), ("database", bool),
                ("protected", list), ("app", list), ("scope", dict), ("test", list), ("run", list), ("allow", list), ("ignore", list)):
    if k not in c: bad.append(f"{k}가 없습니다")
    elif not isinstance(c[k], kind): bad.append(f"{k}의 모양이 틀렸습니다")
if "[채움]" in json.dumps(c, ensure_ascii=False): bad.append("[채움] 표시가 남았습니다: " + ", ".join(k for k, v in c.items() if "[채움]" in json.dumps(v, ensure_ascii=False)))
if not bad:
    if not c["app"]: bad.append("app이 비었습니다. 승인 전에 막을 앱 코드 위치를 적으세요")
    for k in c["protected"] + c["app"] + [x for v in c["scope"].values() for x in v]:
        if not isinstance(k, str) or k.startswith(("/", "~")) or ".." in k.split("/") or k in ("", ".", "./"): bad.append(f"저장소 안의 상대 경로로 적으세요: {k!r}")
    for k in c["protected"]:
        if isinstance(k, str) and not os.path.exists(P(k)): bad.append(f"보호할 폴더가 없습니다: {k}")
        if isinstance(k, str):
            kp = k.rstrip('/') + '/'
            if any(isinstance(a, str) and ((a.rstrip('/') + '/').startswith(kp) or kp.startswith(a.rstrip('/') + '/')) for a in c["app"]):
                bad.append(f"보호 폴더와 앱 폴더가 겹칩니다: {k}")
            parts = [p for p in k.rstrip('/').split('/') if p]
            for ig in c["ignore"]:
                if isinstance(ig, str) and ig.rstrip('/') in parts:
                    bad.append(f"ignore의 {ig!r}가 보호 폴더({k})를 가립니다. protect.py가 내부 비밀 파일을 보지 못합니다")
    if not c["screen"] and "frontend-dev" in c["scope"]: bad.append("화면이 없으면 scope에서 frontend-dev를 빼세요")
    for a in ("backend-dev", "qa"):
        if a not in c["scope"]: bad.append(f"scope에 {a}가 없습니다")
    # 고객 원문·답의 글 사본(관문 ② 구현 검토가 원문 대조에 쓴다). 있는지와 커밋됐는지는 검토 스크립트가 본다
    sf = c.get("source_files", [])
    if not isinstance(sf, list) or not all(isinstance(x, str) for x in sf): bad.append("source_files는 경로 글자의 목록으로 적으세요")
    else:
        for k in sf:
            if k.startswith(("/", "~")) or ".." in k.split("/") or k in ("", ".", "./"): bad.append(f"source_files는 저장소 안의 상대 경로로 적으세요: {k!r}")
            elif os.path.normpath(k) != k.rstrip("/"): bad.append(f"source_files는 ./ 없이 저장소 기준 경로로 적으세요: {k!r} → {os.path.normpath(k)!r}")
            elif k.lower().endswith((".pptx", ".pdf", ".docx", ".xlsx", ".hwp", ".hwpx")): bad.append(f"source_files에는 글로 된 사본을 적으세요(검토자가 읽지 못함): {k}")
    # 담당별 시험 명령. 키가 없으면 그 담당은 test 전부, 목록이 비면 시험 없음
    tb = c.get("test_by", {})
    if not isinstance(tb, dict): bad.append("test_by는 {담당: [명령, ...]} 모양으로 적으세요")
    else:
        for k, v in tb.items():
            if k not in c["scope"]: bad.append(f"test_by의 {k}는 scope에 없는 담당입니다")
            if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v): bad.append(f"test_by의 {k}는 명령 글자의 목록으로 적으세요")
    prof = c.get("profile", "full")
    if prof not in ("full", "lite"): bad.append(f"profile은 full 또는 lite여야 합니다: {prof!r}")
    rskip = c.get("review_skip", [])
    if not isinstance(rskip, list) or not all(x in ("codex", "agy", "claude") for x in rskip):
        bad.append("review_skip은 codex·agy·claude 중 건너뛸 목록으로 적으세요")
if bad: print("\n".join("- " + x for x in bad)); sys.exit(1)
print("harness.json 확인: 정상")
if mode == "--check": sys.exit(0)
s = json.load(open(P(".claude/settings.json"), encoding="utf-8"))
al = s["permissions"]["allow"]
for x in c["allow"]:
    if x not in al: al.append(x)
with open(P(".claude/settings.json"), "w", encoding="utf-8") as f: json.dump(s, f, ensure_ascii=False, indent=2); f.write("\n")
gi_path = P(".gitignore")
gi = open(gi_path, encoding="utf-8").read().splitlines() if os.path.exists(gi_path) else []
add = [x + "/" for x in c["ignore"] if x + "/" not in gi and x not in gi]
if add:
    with open(gi_path, "a", encoding="utf-8") as f:
        if gi and open(gi_path, "rb").read()[-1:] != b"\n": f.write("\n")
        f.write("\n".join(add) + "\n")
os.makedirs(P(".claude/state/reports"), exist_ok=True)
if not os.path.exists(P(".claude/state/status")): open(P(".claude/state/status"), "w").write("GATE\n하네스 확인 — 새 세션에서 훅 확인\n")
print(f"허용 명령 {len(c['allow'])}개, Git 제외 {len(add)}개 적용")
PYEOF
