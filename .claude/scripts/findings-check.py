#!/usr/bin/env python3
"""검토 결과의 지적이 지적 표에 빠짐없이 있는지 본다. 빠진 것이 있으면 exit 1.
사용법: .claude/scripts/findings-check.py <검토 결과 파일> <지적 표 파일>
  검토 결과: "### 지적 N" 제목과 마지막 "지적 합계: N" 줄.  지적 표: | 번호 | 문제 | 심각도 | 처리 | 이유 | 원문 위치 |
"""
import sys
if len(sys.argv) != 3:
    print("사용법: findings-check.py <검토 결과 파일> <지적 표 파일>", file=sys.stderr); sys.exit(2)
import os, sys
sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.dirname(os.path.realpath(os.path.abspath(__file__))))
import harness_lib   # 판정은 harness_lib.findings_ok 한 곳에 둔다(팀 방식의 PR 검사도 같은 것을 쓴다)
a = open(sys.argv[1], encoding="utf-8").read(); b = open(sys.argv[2], encoding="utf-8").read()
bad, n, _ = harness_lib.findings_ok(a, b)
print("\n".join(bad) or f"지적 {n}개가 모두 표에 있습니다")
sys.exit(1 if bad else 0)
