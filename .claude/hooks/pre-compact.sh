#!/usr/bin/env bash
# PreCompact 훅: 요약 직전에 사용량과 원인(자동·수동)을 남긴다.
# 기록: .claude/state/logs/ctx-events.log  "시각 | 세션 | 토큰 | 요약(auto|manual, 대화형|무인) | 작업 트리 변경 수"
# 토큰 = 대화 기록(transcript)의 마지막 assistant 응답 usage 합계(context-guard.sh와 같은 방식).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd -P)"
IN="$(cat)"
SID="$(jq -r '.session_id // empty' <<<"$IN" 2>/dev/null)"
TP="$(jq -r '.transcript_path // empty' <<<"$IN" 2>/dev/null)"
TRIG="$(jq -r '.trigger // "?"' <<<"$IN" 2>/dev/null)"
TOK="?"
if [[ -n "$TP" && -f "$TP" ]]; then
  TOK="$(tail -n 400 "$TP" 2>/dev/null | jq -r 'select(.type=="assistant" and .isSidechain != true and .message.usage != null)
        | .message.usage | ((.input_tokens//0)+(.cache_read_input_tokens//0)+(.cache_creation_input_tokens//0))' 2>/dev/null | tail -n 1)"
fi
MODE="대화형"; [[ "${HARNESS_UNATTENDED:-}" == "1" ]] && MODE="무인"
DIRTY="$(git -C "$ROOT" status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
mkdir -p "$ROOT/.claude/state/logs"
echo "$(date '+%F %T') | ${SID:0:8} | ${TOK:-?} | 요약(${TRIG}, ${MODE}) | 변경 ${DIRTY}개" >> "$ROOT/.claude/state/logs/ctx-events.log"
exit 0
