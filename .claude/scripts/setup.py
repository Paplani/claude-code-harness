#!/usr/bin/env python3
"""새 프로젝트에서 한 번 실행한다. harness.json이 다 채워졌는지 보고, 허용 명령과 Git 제외 목록을 맞춘다.
사용법: .claude/scripts/setup.py          채움 확인 + 적용
        .claude/scripts/setup.py --check  채움만 확인
부가 기능(팀 방식 등. .claude/scripts/harness_ext.py)이 설치돼 있으면 그 설정도 함께 확인하고 필요한 파일을 만든다.
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import json, os, subprocess, sys
root, mode = ROOT, (sys.argv[1] if len(sys.argv) > 1 else "")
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
# ---- 부가 기능(팀 방식 등): 설치돼 있으면 그 설정도 확인한다. 절만 있고 설치가 빠졌으면 알린다 ----
sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, P(".claude/scripts"))
import harness_lib
EXT = harness_lib.ext_module(root)                # 읽지 못하면 None이고 아래 ext_missing이 이유를 알린다
miss = harness_lib.ext_missing(root, c)
if miss: bad.append(miss)
elif EXT and not bad: bad += EXT.setup_problems(root, c)
if bad: print("\n".join("- " + x for x in bad)); sys.exit(1)
if EXT:
    tb = EXT.setup_apply(root, c, mode == "--check")   # 없는 파일을 만들고(--check면 보기만) 남은 문제를 돌려준다
    if tb:
        print("\n".join("- " + x for x in tb) + ("\n(.claude/scripts/setup.py를 실행하면 없는 파일을 만듭니다)" if mode == "--check" else "")); sys.exit(1)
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
# 교대 기준은 훅이 모델의 컨텍스트 크기를 알 수 없어 고정값이다. 맞지 않는 모델이면 교대 없이 압축만 일어나므로 미리 알린다
try:
    conf = dict(x.split("=", 1) for x in open(P(".claude/hooks/ctx.conf"), encoding="utf-8").read().splitlines() if "=" in x and not x.startswith("#"))
    print(f"알림: 세션 교대 기준은 {int(conf['CTX_SOFT_TOKENS']):,}·{int(conf['CTX_TOKENS']):,} 토큰으로, 컨텍스트 100만 토큰 모델에 맞춰져 있습니다. "
          "더 작은 모델을 쓰면 교대 전에 자동 압축이 먼저 일어나니 .claude/hooks/ctx.conf의 숫자를 낮추세요.")
except Exception: pass
if EXT: EXT.setup_notes(root, c)
