#!/usr/bin/env python3
"""PreCompact 훅: 요약 직전에 사용량과 원인(자동·수동)을 남긴다.
기록: .claude/state/logs/ctx-events.log  "시각 | 세션 | 토큰 | 요약(auto|manual, 대화형|무인) | 작업 트리 변경 수"
토큰 = 대화 기록(transcript)의 마지막 assistant 응답 usage 합계(context-guard.py와 같은 방식).
"""
import json, os, subprocess, sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib


def jstr(v):
    """jq -r '… // empty'와 같다: null·false는 빈 글자, 글자는 그대로, 나머지는 JSON(jq처럼 2칸 들여쓰기)."""
    if v is None or v is False: return ""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=2)


def main():
    try: d = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError: d = None
    sid = tp = trig = ""                             # 입력을 읽지 못하면 모두 빈 글자
    if isinstance(d, dict):
        sid, tp = jstr(d.get("session_id")).rstrip("\n"), jstr(d.get("transcript_path")).rstrip("\n")
        trig = (jstr(d.get("trigger")) or "?").rstrip("\n")
    ext = harness_lib.ext(ROOT)
    if ext and not ext.state(ROOT, sid or None)[0]: sys.exit(0)   # 부가 기능(팀 방식 등): 쓸 수 없는 상태면 적지 않는다
    tok = None
    if tp and os.path.isfile(tp):
        tok = harness_lib.last_usage(tp)[0]
    mode = "무인" if os.environ.get("HARNESS_UNATTENDED") == "1" else "대화형"
    try: dirty = subprocess.run(["git", "-C", ROOT, "status", "--porcelain"], capture_output=True).stdout.count(b"\n")
    except OSError: dirty = 0
    try:
        os.makedirs(os.path.join(ROOT, ".claude/state/logs"), exist_ok=True)
        with open(os.path.join(ROOT, ".claude/state/logs/ctx-events.log"), "a", encoding="utf-8") as f:
            f.write(f"{harness_lib.now()} | {sid[:8]} | {'?' if tok is None else tok} | 요약({trig}, {mode}) | 변경 {dirty}개\n")
    except OSError:
        pass
    sys.exit(0)


main()
