#!/usr/bin/env python3
"""사용자가 터미널에서 관문을 승인한다. 승인 기록과 status=CONTINUE를 한 번에 하고, --run이면 run.py까지 이어서 실행한다.
사용법: .claude/scripts/approve.py [--run] "<관문 이름>" ["추가 지시"]
  예: .claude/scripts/approve.py "관문 1"                          승인을 적고 status를 CONTINUE로
      .claude/scripts/approve.py --run "설계 확인" "로고는 그대로"   이어서 run.py 실행
대화 창 첫 줄에 "관문 1 승인"이라고 치는 것과 같은 기록을 남긴다(agy-bridge.py approve --continue, 출처는 "터미널").
관문 이름: 관문 0~3(⓪~③), 설계 확인, 성공 기준. 설계 확인은 설계_요약.md가 있어야 한다.
Claude 세션은 protect.py가 이 스크립트의 실행을 막는다(자체 승인 방지). 사용자가 터미널에서 직접 실행한다.
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

ARGS = sys.argv[1:]
RUN = bool(ARGS) and ARGS[0] == "--run"
if RUN: ARGS = ARGS[1:]
if not ARGS or not ARGS[0]:
    print('사용법: approve.py [--run] "<관문 이름>" ["추가 지시"]   (예: approve.py --run "관문 1")', file=sys.stderr); sys.exit(2)
sys.stdout.flush()
rc = harness_lib.run_py(ROOT, ".claude/scripts/agy-bridge.py", "approve", "--continue", *ARGS,
                        capture_output=False, env=dict(os.environ, BRIDGE_SOURCE="터미널")).returncode
if rc: sys.exit(rc if rc > 0 else 128 - rc)
if RUN:
    sys.stdout.flush(); sys.stderr.flush()
    os.execv(sys.executable, [sys.executable, "-I", os.path.join(ROOT, ".claude/scripts/run.py")])
print("이어서 돌리려면: .claude/scripts/run.py")
