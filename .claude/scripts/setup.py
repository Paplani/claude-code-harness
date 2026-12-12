#!/usr/bin/env python3
"""새 프로젝트에서 한 번 실행한다. harness.json이 다 채워졌는지 보고, 허용 명령과 Git 제외 목록을 맞춘다.
사용법: .claude/scripts/setup.py          채움 확인 + 적용
        .claude/scripts/setup.py --check  채움만 확인
팀 방식(harness.json에 team 절이 있을 때): team 절을 확인하고, .github/CODEOWNERS · .github/workflows/harness-team.yml · .gitignore의 .claude/local/을 만든다.
  --check는 이 컴퓨터의 파일만 본다(네트워크를 쓰지 않는다). GitHub에 걸 설정(브랜치 보호)은 목록으로 안내만 한다. 설명: .claude/docs/team.md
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
# ---- 팀 방식 ----
TEAM = c.get("team")
if TEAM is not None:
    sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
    sys.path.insert(0, P(".claude/scripts"))
    import harness_lib
    if not bad: bad += harness_lib.team_problems(TEAM)
if bad: print("\n".join("- " + x for x in bad)); sys.exit(1)
if TEAM is not None:
    import re
    T = harness_lib.team(root, c)
    CO, WF, GI = P(".github/CODEOWNERS"), P(".github/workflows/harness-team.yml"), P(".gitignore")
    WORKFLOW = f"""# 하네스 팀 방식의 PR 검사. setup.py가 만든 파일이다. 설명: .claude/docs/team.md
# base 브랜치의 워크플로·스크립트·설정으로 돈다. PR의 코드는 체크아웃하지도 실행하지도 않는다(git으로 읽기만 한다).
# 결과는 PR 머리 커밋의 커밋 상태 "harness-team"으로 남는다. 브랜치 보호의 필수 검사에 이 이름을 건다.
name: harness-team
on:
  pull_request_target:
    types: [opened, synchronize, reopened, ready_for_review, edited]
    branches: [{T["base"]}]
  push:
    branches: [{T["base"]}]
permissions:
  contents: read
  pull-requests: read
  statuses: write
concurrency:
  group: harness-team-${{{{ github.event.pull_request.number || 'push' }}}}
  cancel-in-progress: ${{{{ github.event_name == 'pull_request_target' }}}}
jobs:
  check:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
        with:
          ref: {T["base"]}
          fetch-depth: 0
          persist-credentials: true   # PR의 커밋을 받아 오는 데(fetch) 쓴다. PR의 코드는 실행하지 않는다
      - name: PR 검사
        env:
          GITHUB_TOKEN: ${{{{ github.token }}}}
        run: python3 -I .claude/scripts/team-check.py ci
"""
    def gi_has():
        return os.path.exists(GI) and any(x.strip().rstrip("/") == ".claude/local" for x in open(GI, encoding="utf-8").read().splitlines())
    def team_bad():
        out = []
        co = open(CO, encoding="utf-8").read() if os.path.exists(CO) else None
        if co is None: out.append(".github/CODEOWNERS가 없습니다")
        elif not harness_lib.codeowners_ok(co, T): out.append(f".github/CODEOWNERS의 모든 줄의 소유자는 @{T['maintainer']}와 @{T['deputy']} 두 사람뿐이어야 하고 `* @{T['maintainer']} @{T['deputy']}` 줄이 있어야 합니다")
        wf = open(WF, encoding="utf-8").read() if os.path.exists(WF) else None
        if wf is None: out.append(".github/workflows/harness-team.yml이 없습니다")
        elif wf != WORKFLOW: out.append(".github/workflows/harness-team.yml이 setup.py가 만드는 것과 다릅니다(base 이름이 바뀌었으면 지우고 setup.py를 다시 실행하세요)")
        if not gi_has(): out.append(".gitignore에 .claude/local/이 없습니다")
        if harness_lib.branch(root) == T["base"]:
            old = harness_lib.base_records(root, "HEAD")
            if old: out.append(f"{T['base']}에 1인용 때의 작업 기록이 남아 있습니다({', '.join(old[:3])}{' 등' if len(old) > 3 else ''}). 팀 방식에서는 {T['base']}의 기록 파일이 비어 있어야 합니다. "
                               f"남길 것은 .claude/tasks/solo/ 아래로 옮기고(git mv) 나머지는 지워(git rm) 커밋한 뒤 다시 하세요")
        m = re.search(r"(\d+)\.(\d+)", subprocess.run(["git", "--version"], capture_output=True, text=True).stdout)
        if not m or (int(m.group(1)), int(m.group(2))) < (2, 38): out.append("Git 2.38 이상이 필요합니다(팀 방식의 검토 뒤 변경 판정이 git merge-tree --write-tree를 씁니다)")
        return out
    if mode != "--check":   # 없는 것만 만든다(있는 파일은 덮어쓰지 않는다)
        made = []
        if not os.path.exists(CO):
            os.makedirs(os.path.dirname(CO), exist_ok=True)
            with open(CO, "w", encoding="utf-8") as f:
                f.write(f"# 하네스 팀 방식: 모든 PR은 관리인의 승인이 필요하다(작성자가 관리인이면 대리 승인자). 줄을 더할 때는 이 두 사람만 적는다.\n* @{T['maintainer']} @{T['deputy']}\n")
            made.append(".github/CODEOWNERS")
        if not os.path.exists(WF):
            os.makedirs(os.path.dirname(WF), exist_ok=True)
            with open(WF, "w", encoding="utf-8") as f: f.write(WORKFLOW)
            made.append(".github/workflows/harness-team.yml")
        if not gi_has():
            with open(GI, "a", encoding="utf-8") as f:
                if os.path.exists(GI) and os.path.getsize(GI) and open(GI, "rb").read()[-1:] != b"\n": f.write("\n")
                f.write(".claude/local/\n")
            made.append(".gitignore(.claude/local/)")
        if made: print("팀 방식 파일을 만들었습니다: " + ", ".join(made))
    tb = team_bad()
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
if TEAM is not None:
    print(f"""
팀 방식: 관리인 @{T['maintainer']} · 대리 승인자 @{T['deputy']} · base {T['base']}
GitHub에서 관리인이 한 번 할 일({T['base']} 브랜치 보호. Settings → Branches 또는 Rules):
  1. PR 필수(직접 push 금지) · 승인 1명 이상 · 코드 소유자 검토 필수 · 새 커밋이 오면 지난 승인 무효
  2. 필수 상태 검사에 harness-team 추가("병합 전 최신 상태 필수"는 켜지 않습니다)
  3. 관리자도 예외 없음(규칙 우회 금지)
  4. 병합 방식은 Squash와 Merge commit만(Rebase and merge는 끕니다)
  5. 위 보호를 켠 뒤에 요구사항·설계 PR을 올립니다(보호 전에 {T['base']}에 들어간 문서는 승인된 것으로 볼 근거가 없습니다)
브랜치 보호를 쓸 수 없는 저장소에서는 검사가 표시로만 남습니다(권고 방식). 이때 "{T['base']}에 있는 것이 승인된 것"은 팀의 약속일 뿐입니다.
작업은 터미널에서 .claude/scripts/task.py start feat/<이름> 으로 시작합니다. 설명: .claude/docs/team.md""")
