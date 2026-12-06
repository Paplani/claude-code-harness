#!/usr/bin/env bash
# PreToolUse 훅 진입점. 판단은 protect.py가 한다(따옴표·heredoc을 해석하려고 파이썬으로 씀).
#   protect.sh         쓰기·명령 검사. 고장(오류·잘못된 입력·8초 넘김)이면 막는다(exit 2).
#   protect.sh --read  읽기 검사. 고장이면 지나간다(원인을 볼 수 있게). .env는 settings.json의 deny가 따로 막는다.
# 파일이 아예 없을 때는 settings.json의 "|| exit 2"가 막는다. 8초 제한은 settings.json의 timeout(20초)보다 짧아야 한다.
DIR="$(cd "$(dirname "$0")" && pwd -P)" || exit 2
rc=1; [[ -f "$DIR/protect.py" ]] && { perl -e 'alarm shift; exec @ARGV or exit 127' "${PROTECT_LIMIT:-8}" python3 -I "$DIR/protect.py"; rc=$?; }
[[ $rc -eq 0 || $rc -eq 2 ]] && exit $rc
if [[ "${1:-}" == "--read" ]]; then exit 0; fi
echo "차단(protect): 보호 훅이 고장 나서 막습니다(코드 $rc, 142면 시간 초과). 사용자가 터미널에서 .claude/hooks/와 .claude/harness.json을 확인해야 합니다. 우회하지 말고 사용자에게 알리세요." >&2
exit 2
