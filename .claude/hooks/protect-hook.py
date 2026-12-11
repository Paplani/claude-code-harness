#!/usr/bin/env python3
"""PreToolUse 훅 진입점. 판단은 protect.py가 한다(따옴표·heredoc을 해석하려고 파이썬으로 씀).
  protect-hook.py         쓰기·명령 검사. 고장(오류·잘못된 입력·8초 넘김)이면 막는다(exit 2).
  protect-hook.py --read  읽기 검사. 고장이면 지나간다(원인을 볼 수 있게). .env는 settings.json의 deny가 따로 막는다.
파일이 아예 없을 때는 settings.json의 "|| exit 2"가 막는다. 8초 제한은 settings.json의 timeout(20초)보다 짧아야 한다.
이 파일은 작게 두고 표준 라이브러리만 쓴다(harness_lib도 불러오지 않는다). 나머지가 고장 나도 막을 수 있어야 한다.
"""
import os, subprocess, sys

rc = 1                                    # protect.py가 없거나 실행하지 못하면 1
try:
    here = os.path.realpath(os.path.dirname(os.path.abspath(__file__)))
    target = os.path.join(here, "protect.py")
    try: limit = int(os.environ.get("PROTECT_LIMIT", "8"))
    except ValueError: limit = 8
    if os.path.isfile(target):
        child = subprocess.Popen([sys.executable, "-I", target])   # 입력(stdin)과 출력은 그대로 물려준다
        try:
            rc = child.wait(timeout=limit)
            if rc < 0: rc = 128 - rc      # 신호로 끝남(셸의 128+신호 번호)
        except subprocess.TimeoutExpired:
            child.kill(); child.wait(); rc = 142                    # 시간 초과
except BaseException:
    rc = 1
if rc in (0, 2): sys.exit(rc)
if "--read" in sys.argv[1:]: sys.exit(0)
msg = f"차단(protect): 보호 훅이 고장 나서 막습니다(코드 {rc}, 142면 시간 초과). 사용자가 터미널에서 .claude/hooks/와 .claude/harness.json을 확인해야 합니다. 우회하지 말고 사용자에게 알리세요.\n"
try:
    sys.stderr.flush(); sys.stderr.buffer.write(msg.encode("utf-8")); sys.stderr.buffer.flush()
except BaseException:
    pass
sys.exit(2)
