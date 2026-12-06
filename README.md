# Claude Code 하네스

Claude Code로 며칠 걸리는 개발을 할 때 쓰는 규칙·훅·스크립트 묶음입니다. 컨텍스트가 차면 인계 파일을 남기고 새 세션으로 넘어갑니다. 다음 단계로 가려면 사용자가 승인해야 하고, 원본 자료와 비밀 파일은 훅이 지킵니다.

> A set of rules, hooks and scripts for multi-day work with Claude Code: hand-off files and automatic session swaps instead of context compaction, user approval gates, and write-protection hooks. The documents are in Korean.

## 왜 만들었나

Claude Code에 며칠짜리 일을 맡기면 아래 문제가 생겼습니다.

| 문제 | 하네스가 하는 일 |
|---|---|
| 자동 압축이 되면 정한 것과 그 이유가 사라짐 | 도구를 쓸 때마다 컨텍스트 크기를 잽니다. 기준을 넘으면 단계가 끝날 때 인계 파일을 커밋하고 새 세션으로 교대합니다. 새 세션은 인계에 적힌 내용이 Git 기록·파일과 맞는지 비교한 표부터 봅니다 |
| 세션이 사용자의 말을 바꿔 옮기거나 빠뜨림 | 사용자의 말은 훅이 원문 그대로 `사용자지시.md`에 적습니다. 인계에 사용자 결정을 쓸 때는 그 줄 번호와 말 일부를 붙이고, 검사기가 원문에 그 말이 있는지 봅니다 |
| 승인 없이 설계가 바뀌고 코드부터 나감 | 관문에서 멈춥니다. `설계 확인 승인` 전에는 앱 코드를 쓸 수 없습니다 |
| 원본 데이터나 `.env`를 실수로 고치거나 출력함 | 보호 폴더(원본 자료)를 고치거나 지우는 것과 `.env`를 읽거나 출력하는 것을 보호 훅이 막습니다. 개발 담당 서브에이전트는 맡은 폴더와 보고서 폴더에만 씁니다 |
| 만든 세션이 자기 결과를 검토함 | 맥락을 모르는 새 세션이 세 번 검토합니다(다른 회사 모델 포함). 지적은 하나도 빠짐없이 지적 표에 옮깁니다 |

## 실제로 써 본 결과

교육 과정의 웹앱 실습 프로젝트(FastAPI·React·MariaDB, 2026-12-03~06)에 적용한 기록입니다.

| 항목 | 값 |
|---|---|
| 세션 | 22개 |
| 자동 교대 | 15번 |
| 자동 압축 | 0번 |
| 가장 컸던 컨텍스트 | 469,689 토큰(교대 안전선 48만 아래) |
| 커밋 | 219개 |
| 훅이 적은 승인 | 17건 |
| 커밋 전에 막은 틀린 인계 | 2번(v6.7을 쓴 마지막 두 세션) |

잘 안 된 것도 있었습니다. 관문 뒤 교대 확인처럼 세션이 기억해서 해야 하는 규칙은 한 번 빠졌습니다. 인계 안에서 서로 다른 버전을 적은 모순은 검사가 잡지 못했습니다. v6.7.1에서는 승인 훅이 교대 확인을 알려 주게 했고, 검사로 잡을 수 없는 것은 `CLAUDE.md`에 적어 두었습니다.

## 흐름

```text
요구사항 → 관문 ⓪(문제 확정) → 설계 → 설계 확인 → 뼈대·핵심 기능 → 관문 ① → 나머지 기능 → 관문 ②(구현 검토) → 제출 준비 → 관문 ③
```

관문에서는 사용자가 첫 줄에 `설계 확인 승인`이나 `관문 ② 승인`처럼 칩니다. 훅이 이 말을 `.claude/handoff/승인기록.md`에 적고, 여기 적힌 것만 승인으로 봅니다.

## 구성

| 위치 | 하는 일 |
|---|---|
| `CLAUDE.md` | 모든 세션이 지킬 규칙의 원본 |
| `.claude/harness.json` | 프로젝트마다 다른 값: 보호 폴더, 앱 폴더, 담당별 쓰기 범위, 시험·실행 명령 |
| `.claude/hooks/` | 보호(`protect.py`), 컨텍스트 재기(`context-guard.sh`), 시작글(`session-start.sh`), 사용자 말·승인 기록(`record-user.sh`), 교대(`swap-on-stop.sh`) |
| `.claude/scripts/` | 인계 커밋·검사(`handoff-commit.sh`, `handoff-check.sh`), 독립 검토(`claude-review.sh`), 실행기(`chat.sh` 대화형, `run.sh` 무인), 하네스 시험(`harness-test.sh`) |
| `.claude/agents/` | 서브에이전트 `backend-dev`, `frontend-dev`, `qa` |
| `.claude/handoff/_양식.md` | 인계 파일 양식 |
| `.claude/prompts/lead.md` | 무인 실행(`run.sh`)의 지시문 |

## 시작하기

필요한 것: Claude Code(2.1.334 이상, 2.1.337에서 확인), git, bash, python3, jq, perl(보호 훅의 시간 제한에 씀).
독립 검토에 `codex` CLI와 `agy` CLI를 쓰지만 없어도 됩니다. 없으면 Claude(Opus)로만 검토합니다.

아래 명령은 하네스가 없는 프로젝트 기준입니다. 이미 `CLAUDE.md`, `.claude/`, `.gitignore`, `.gitattributes`가 있으면 덮어쓰므로 먼저 내용을 합칩니다.

```bash
git clone https://github.com/Paplani/claude-code-harness.git ~/harness
cd my-project            # git init 한 저장소
cp -R ~/harness/.claude ~/harness/CLAUDE.md ~/harness/.gitignore ~/harness/.gitattributes .
```

1. `.claude/harness.json`을 프로젝트에 맞춥니다. `[채움]` 칸 말고도 `protected`(보호 폴더, 실제로 있어야 함), `app`(앱 코드 폴더), `scope`(담당별 쓰기 범위), `screen`·`database`를 확인합니다.
2. `.claude/scripts/setup.sh`를 한 번 실행합니다. 빈칸과 경로를 검사하고, 허용 명령과 Git 제외 목록을 맞춥니다.
3. `.claude/scripts/chat.sh`로 대화형 세션을 띄워 시작합니다. 컨텍스트가 기준을 넘으면 새 세션으로 저절로 바뀝니다.
4. 무인 실행(`.claude/scripts/run.sh`)은 `.claude/state/status` 첫 줄이 `CONTINUE`일 때만 진행합니다. `setup.sh`는 처음에 `GATE`로 둡니다. 관문에서 멈추면 대화 창에 승인을 치고, 첫 줄을 `CONTINUE`로 바꿔 다시 실행합니다.

## 시험

```bash
.claude/scripts/harness-test.sh
```

임시 복사본에서 막아야 할 것은 막히고 지나가야 할 것은 지나가는지 756가지를 봅니다(macOS 15~20분, 리눅스 2~3분). GitHub Actions에서도 우분투로 돌립니다.

## 한계

- 보호 훅은 실수를 막는 장치이고 보안 경계가 아닙니다. 스크립트 파일 안에서 하는 쓰기와 명령 치환(`$(...)`)으로 만든 경로는 보지 못합니다.
- 훅은 `설계_요약.md`가 바뀌었는지만 봅니다. 요약과 다른 구현은 막지 못합니다.
- 인계 검사는 형식, 링크, 앞 인계에서 사라진 항목을 봅니다. 인계 내용끼리의 모순이나, 남은 문제가 있는데 `통과`로 적은 항목은 잡지 못합니다.
- 교대 기준(40만·48만 토큰)은 100만 토큰 모델에 맞춘 값입니다. `.claude/hooks/ctx.conf`에서 바꿉니다.
- 규칙과 출력은 한국어입니다. 주로 macOS에서 썼습니다.

## 만든 방법

Claude Code와 함께 설계하고 작성했습니다. 실습 프로젝트에 적용하면서 고쳤고, 고칠 때마다 Codex와 Gemini에게 독립 검증을 받았습니다. 판마다 바뀐 것은 `CLAUDE.md` 맨 아래 변경 이력에 있습니다.

## 라이선스

MIT
