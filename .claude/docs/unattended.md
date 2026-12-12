# 무인 실행(`run.py`) 및 대화형 자동 교대(`chat.py`)

무인 실행이나 자동 교대 절차를 확인할 때 읽는다.

## 무인 실행 (`run.py`)

- 시작: `.claude/scripts/run.py [최대 세션 수]`. 세션 하나 = `claude -p` 한 번. 지시문은 `.claude/prompts/lead.md`.
- `.claude/state/status` 첫 줄: `CONTINUE` | `GATE`(관문, 승인 대기) | `DONE` | `BLOCKED`(둘째 줄에 이유).
- 멈추는 조건: 첫 단어가 `CONTINUE`가 아님 / 인계 검사 실패 / 2세션 연속 진척 없음 / 비정상 종료 3회 연속(5분 대기 재시도) / 최대 세션 수 도달. 사전 점검(`setup.py --check`) 실패 시 status를 바꾸지 않고 시작만 거절한다.
- 잠금(`.claude/state/run.lock`)으로 동시 실행을 막는다. 상태 파일이 없으면 시작하지 않는다(`setup.py`가 `GATE`로 만든다). 대화 창이 열려 있으면 시작할 때 알린다.
- 무인 실행 중(`HARNESS_UNATTENDED=1`)에는 하네스 파일(`CLAUDE.md`, `.claude/harness.json`, `.claude/settings.json`, `docs/`, `hooks/`, `scripts/`, `agents/`, `prompts/`, `dashboard/`, `_양식.md`, `_성공기준.md`, `.claude/state/.gitignore`) 쓰기가 금지된다.
- 기술 세부는 기본값을 고르고 `decisions.md`에 기록한다. **업무 해석**은 기본값으로 정하지 않고 질문으로 올리며, 할 수 있는 다른 작업이 없으면 `BLOCKED`로 멈춘다.
- **2회 연속 수정 실패 시 에스컬레이션:** 같은 단계 수정이 2회 연속 실패하면(0단계 포함) 임의로 보류하지 않고 원인·시도한 방법·관련 파일 위치를 적어 `BLOCKED`로 멈춘다(상위 오케스트레이터나 사용자가 판단).
- 멈추는 관문 5곳: 관문 ⓪ · 설계 확인 · 관문 ① · 관문 ② · 관문 ③. 사용자가 터미널에서 `.claude/scripts/approve.py --run "<관문>" ["추가 지시"]`를 실행하면 승인 기록, `CONTINUE`, 재실행을 한 번에 한다(Claude 세션은 실행하지 못한다). 대화 창에서 승인했다면 `status` 첫 줄을 `CONTINUE`로 바꾸고 다시 실행한다.

## 대화형 자동 교대 (`chat.py`)

- 시작: `.claude/scripts/chat.py [claude 옵션]`. 컨텍스트 기준에서 자동 교대한다. 무인 실행이 아니므로 하네스 파일 쓰기는 막지 않고 사용자 확인 창을 띄운다(하네스 자체를 고치는 중이면 `HARNESS_DEV=1 .claude/scripts/chat.py`).
- 잠금(`.claude/state/chat.lock`)으로 `chat.py` 동시 실행을 막는다. 다른 Claude 프로세스가 살아 있는 폴더에서 세션을 열면 시작 훅이 기준 파일(`start-commit`·`current-session`)을 덮어쓰지 않고 시작글 맨 위에 알린다(주인은 `.claude/state/ctx/owner`).
- 흐름: `context-guard.py`가 교대 표시(`.claude/state/ctx/swap-requested`) 생성(또는 `swap-now.py`) → 백그라운드 서버·작업 정리 → `handoff-commit.py --swap` → 응답 종료 → `swap-on-stop.py`가 1초 뒤 세션 종료 → `chat.py`가 새 세션 실행.
- 끝내지 않는 경우: 교대 행이 `준비됨`이 아님 / 이 세션(또는 `swap-now.py` 뒤)의 인계 커밋이 없음 / `handoff-check.py` 실패 / 1초 사이 새 사용자 입력 / 교대 표시 삭제.
- 교대 한도: `CHAT_MAX_SWAPS`(기본 10)회. 기록: `.claude/state/logs/chat.log`.
- `chat.py` 밖 일반 대화형 세션은 교대 알림 시 사용자가 `/clear`한다.
