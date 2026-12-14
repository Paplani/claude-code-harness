<div align="center">

# Claude Code 하네스

**며칠짜리 개발을 맡겨도 앞에서 정한 것을 잊지 않는 1인용 Claude Code 하네스**

세션이 길어지면 자동 압축 대신 인계 파일로 교대하고, 중요한 지점에서는 승인을 받은 뒤에만 넘어갑니다

![Claude Code](https://img.shields.io/badge/Claude%20Code-%E2%89%A52.1.334-D97757)
![Context](https://img.shields.io/badge/context-1M%20tokens-8A2BE2)
![Python](https://img.shields.io/badge/python-%E2%89%A53.9-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
![OS](https://img.shields.io/badge/OS-macOS%20%7C%20Linux-lightgrey)
![License](https://img.shields.io/badge/license-MIT-blue)

[빠른 시작](#빠른-시작) · [관문과 승인](#관문과-승인) · [세션 교대](#세션-교대) · [선택 기능](#선택-기능) · [팀으로 쓰기](#팀으로-쓰기) · [안전장치](#안전장치의-범위와-한계) · [문제가 생겼을 때](#문제가-생겼을-때)

</div>

---

Claude Code에 긴 작업을 맡기면 코드를 만드는 것만큼, 앞에서 정한 내용과 이유를 끝까지 유지하는 일이 어렵습니다. 이 하네스는 그 부분을 규칙이 아니라 훅과 파일로 지킵니다.

| 파일로 넘기는 기억 | 그대로 남는 사용자의 말 | 승인 전 쓰기 차단 | 원본·비밀 보호 |
|---|---|---|---|
| 컨텍스트가 차면 현재 상태와 다음 할 일을 인계 파일에 적어 커밋하고 **새 세션으로 교대**합니다. | 세션이 말을 바꿔 옮기지 못하도록 훅이 **원문을 따로 기록**하고, 인계의 인용을 원문과 대조합니다. | 문제 정의를 승인하기 전에는 설계 문서를, 설계를 승인하기 전에는 **앱 코드를 쓸 수 없습니다.** | 지정한 원본 폴더와 `.env`는 고칠 수 없고, `.env`는 **읽지도 못합니다.** |

```mermaid
flowchart LR
    A["요구사항"] --> G0{{"관문 0<br/>문제 확정"}}
    G0 --> B["설계"] --> GD{{"설계 확인"}}
    GD --> C["뼈대 ·<br/>핵심 기능"] --> G1{{"관문 1"}}
    G1 --> D["나머지 구현<br/>+ 독립 검토"] --> G2{{"관문 2"}}
    G2 --> E["제출 준비"] --> G3{{"관문 3"}}
    G3 --> F(["완료"])
```

> [!NOTE]
> **한 사람이 한 프로젝트에서 쓰는 1인용**입니다. Claude 세션은 한 번에 하나만 엽니다. 같은 폴더에 세션을 하나 더 열면 시작할 때 알려 줍니다.
> 여러 명이 브랜치를 나눠 함께 쓰려면 이 위에 [팀 부가 기능](https://github.com/Paplani/claude-code-harness-team)을 얹습니다. 이 저장소에는 팀용 파일이 없습니다.

---

## 빠른 시작

| 필요한 것 | 비고 |
|---|---|
| Claude Code 2.1.334 이상 | 2.1.337과 2.1.345에서 확인했습니다 |
| 컨텍스트 100만 토큰 모델 | 교대 기준(40만·48만)이 이 크기에 맞춰져 있습니다 |
| `git`, `python3` 3.9 이상 | 훅과 스크립트는 모두 Python 표준 라이브러리만 씁니다 |
| Git 저장소인 프로젝트 폴더 | 인계와 검토가 커밋을 기준으로 동작합니다 |
| `codex` CLI, `agy` CLI | 선택 사항. 없으면 독립 검토를 Claude Opus가 합니다 |

```mermaid
flowchart LR
    A["하네스 복사"] --> B["harness.json<br/>채우기"]
    B --> C["setup.py로<br/>점검 · 적용"]
    C --> D["chat.py로<br/>시작"]
    D --> E(["요구사항을<br/>말하면 끝"])
```

**1. 복사하기**: 하네스를 받아 프로젝트 폴더에 넣습니다.

```bash
git clone https://github.com/Paplani/claude-code-harness.git ~/claude-code-harness
H=~/claude-code-harness

cd /path/to/project            # 하네스를 넣을 프로젝트 폴더
cp -R "$H/.claude" "$H/CLAUDE.md" .
cat "$H/.gitignore" >> .gitignore
cat "$H/.gitattributes" >> .gitattributes
```

> [!WARNING]
> 프로젝트에 이미 `CLAUDE.md`나 `.claude/settings.json`이 있다면 `cp`가 덮어씁니다. 먼저 백업하고 내용을 합치세요. `.gitignore`와 `.gitattributes`는 덮어쓰지 않고 뒤에 덧붙입니다.

**2. 프로젝트 정보 채우기**: `.claude/harness.json`의 `[채움]` 표시를 모두 바꾸고 경로를 프로젝트에 맞춥니다. ([항목 설명](#harnessjson-항목))

**3. 점검하고 시작하기**: `harness.json 확인: 정상`이 나오면 대화형 세션을 띄웁니다.

```bash
.claude/scripts/setup.py       # 빠지거나 틀린 항목을 목록으로 알려 줍니다
.claude/scripts/chat.py        # --model opus 같은 Claude Code 옵션을 붙일 수 있습니다
```

이제 무엇을 만들지와 원본 자료가 어디 있는지를 말하면 됩니다.

```text
data/ 폴더의 고객 요청서를 읽고 요구사항을 정리해 줘.
모호한 점은 정하지 말고 질문 목록으로 만들어 줘.
```

세션은 `요구사항.md`를 쓰고, 정해지지 않은 업무 내용을 질문 목록으로 올린 뒤 관문 0에서 멈춥니다.

> [!TIP]
> `claude`를 직접 실행해도 훅은 동작합니다. 다만 자동 교대는 `chat.py`로 시작했을 때만 됩니다.

### harness.json 항목

<details>
<summary><b>채운 예시 보기</b> (FastAPI · React 프로젝트)</summary>

<br>

```json
{
  "project": "매출 조회 웹앱",
  "about": "고객사 매출 데이터를 기간별로 조회하는 웹앱",
  "stack": "Python 3.12 · FastAPI · React 18 · MariaDB 11",
  "profile": "full",
  "screen": true,
  "database": true,
  "protected": ["data/"],
  "app": ["backend/", "frontend/"],
  "scope": {
    "backend-dev": ["backend/", ".env.example", "scripts/", "compose.yaml"],
    "frontend-dev": ["frontend/"],
    "qa": []
  },
  "test": ["pytest -q"],
  "test_by": {},
  "run": ["uvicorn app.main:app"],
  "allow": ["Bash(pytest:*)"],
  "sources": "data/요청서.md가 고객 요청서, data/sales.csv가 매출 원본",
  "source_files": ["data/요청서.md"],
  "ignore": ["node_modules", "__pycache__", ".venv", "build", "dist"]
}
```

</details>

| 항목 | 뜻 |
|---|---|
| `protected` | 고치면 안 되는 원본 자료 폴더. 실제로 있어야 하고 `app`과 겹치면 안 됩니다. 없으면 `[]` |
| `app` | 설계 확인 승인 전에 쓰기를 막을 앱 코드 경로. 비워 둘 수 없습니다 |
| `scope` | 담당 에이전트별로 쓸 수 있는 경로. `backend-dev`와 `qa`는 꼭 있어야 합니다 |
| `screen`, `database` | 화면과 DB가 있는지. 화면이 없으면 `scope`에서 `frontend-dev`를 뺍니다 |
| `test`, `run` | 시험 명령과 앱 실행 명령. 담당별로 시험을 나누려면 `test_by`를 씁니다 |
| `allow` | 확인 없이 허용할 명령. `.claude/settings.json`의 허용 목록에 추가됩니다 |
| `sources` | 원본 자료가 어디에 있고 무엇인지에 대한 설명 |
| `source_files` | 검토자가 원문과 대조할 때 읽을 파일. PDF·docx·pptx·hwp가 아닌 글 사본이어야 합니다 |
| `ignore` | `.gitignore`에 추가할 폴더 |
| `profile` | `full`(기본) 또는 `lite`. [가벼운 프로필](#가벼운-프로필) 참고 |
| `review_skip` | 쓰지 않을 검토 엔진. 예: `["codex"]` |

경로는 모두 저장소 기준 상대 경로로 적습니다.

---

## 이런 경우에 맞습니다

| | **맞는 경우** | **맞지 않는 경우** |
|---|---|---|
| **기간** | 요구사항부터 제출까지 며칠 걸리는 프로젝트 | 파일 한두 개를 고치는 짧은 작업 |
| **사람** | 한 사람이 한 프로젝트를 끝까지 | 여러 사람이 같은 저장소에서 동시에 작업하는 팀 ([팀 부가 기능](https://github.com/Paplani/claude-code-harness-team)을 얹으면 됩니다) |
| **자료** | 고객 원본이나 `.env`를 실수로 건드리면 안 될 때 | 보호할 자료가 없고 빨리 고치기만 하면 될 때 |
| **모델** | 컨텍스트 100만 토큰 모델 | 그보다 작은 모델 (교대 기준을 직접 낮춰야 합니다) |

짧은 작업에는 관문을 줄인 [가벼운 프로필](#가벼운-프로필)을 쓸 수 있습니다.

---

## 관문과 승인

작업은 다섯 곳에서 멈춰 승인을 기다립니다. 통과시키려면 **메시지 첫 줄에** 승인 문구를 입력하고, 다른 말은 다음 줄에 씁니다.

```text
관문 0 승인
로고 색은 그대로 두고 진행해 줘.
```

| 멈추는 곳 | 확인할 것 | 승인 문구 | 승인하면 |
|---|---|---|---|
| **관문 0** | `요구사항.md`와 질문 목록 | `관문 0 승인` | 설계 문서를 쓸 수 있게 됨 |
| **설계 확인** | 한 장짜리 `설계_요약.md` | `설계 확인 승인` | 앱 코드를 쓸 수 있게 됨 |
| **관문 1** | 뼈대와 핵심 기능, 시험 결과 | `관문 1 승인` | 나머지 구현으로 |
| **관문 2** | 구현 검토 결과와 지적 표 | `관문 2 승인` | 제출 준비로 |
| **관문 3** | 제출 대조표, 비밀 정보 점검 | `관문 3 승인` | 완료 |

- 숫자는 `0`~`3`으로 쳐도 되고 `⓪`~`③`으로 쳐도 됩니다.
- 첫 줄에 `?`나 `아직`, `보류` 같은 말이 함께 있으면 승인으로 기록하지 않고 알려 줍니다.
- 승인한 `설계_요약.md`가 바뀌면 앱 코드 쓰기가 다시 막히고, 재승인이 필요합니다.
- 요구가 바뀌었다면 메시지를 `요구가 바뀌었어`로 시작합니다. 설계 확인 승인이 취소되고, 문서부터 고친 뒤 다시 승인받습니다.

> [!IMPORTANT]
> 승인은 훅이 `.claude/handoff/승인기록.md`에 적습니다. **세션이 대신 적을 수 없고**, 상태 파일만 바꾸는 것으로도 승인이 되지 않습니다.

### 지금 상태 보기

`.claude/state/status` 파일 첫 줄이 현재 상태입니다.

| 상태 | 뜻 | 할 일 |
|---|---|---|
| `CONTINUE` | 작업 중 | 없음 |
| `GATE` | 관문에서 승인 대기 | 결과를 보고 승인하거나 수정 지시 |
| `BLOCKED` | 막혀서 멈춤 | 둘째 줄의 이유를 확인 |
| `DONE` | 완료 | 없음 |

---

## 세션 교대

컨텍스트가 차면 세션이 스스로 인계를 쓰고 새 세션으로 바뀝니다. 사용자가 할 일은 없습니다.

```mermaid
flowchart LR
    S1["세션 A<br/>작업 중"] -->|"40만 토큰"| H["인계.md 갱신<br/>검사 후 커밋"]
    H -->|"하던 단계 완료"| X["세션 A 종료"]
    X --> S2["세션 B 시작<br/>인계와 실제 비교"]
    S2 -->|"같음"| W(["이어서 작업"])
    S2 -.->|"다름"| U(["멈추고<br/>사용자에게 알림"])
```

| 기준 | 동작 |
|---|---|
| **40만 토큰** | 인계부터 갱신해 커밋하고, 하던 단계를 마친 뒤 교대 |
| **48만 토큰** | 하던 작은 일까지만 마치고 교대 |
| **관문 승인 직후 30만 이상** | 다음 단계에 들어가기 전에 교대 |

- **인계 검사**: 없는 파일, 틀린 커밋, 원문에 없는 인용, 앞 인계에서 사라진 미완료 작업이 있으면 커밋하지 않고 고치게 합니다.
- **비교표**: 새 세션은 인계 내용과 실제 상태(커밋, 파일)를 비교한 표를 먼저 보여 줍니다.
- **직접 교대**: 원할 때 교대하려면 "교대해 줘"라고 말합니다. 미루려면 `rm .claude/state/ctx/swap-requested`를 실행합니다.
- **교대 한도**: `chat.py`는 교대가 10번을 넘으면 멈춥니다. 다시 실행하면 이어집니다.

---

## 선택 기능

### 무인 실행

지켜보지 않고 돌리려면 `run.py`를 씁니다. 상태가 `CONTINUE`일 때만 일하고, 관문이나 막힘에서 스스로 멈춥니다.

```bash
.claude/scripts/run.py          # 최대 12세션. 숫자를 붙이면 바꿀 수 있음
```

설치 직후에는 상태가 `GATE`이므로 대화형 세션에서 먼저 시작합니다. 관문에서 멈추면 결과를 확인한 뒤, 터미널에서 승인과 재실행을 한 번에 합니다.

```bash
.claude/scripts/approve.py --run "관문 1"
```

승인을 기록하고 상태를 `CONTINUE`로 바꾼 뒤 `run.py`를 다시 실행합니다. `--run`을 빼면 승인만 기록합니다. 함께 전할 지시가 있으면 `approve.py --run "관문 1" "로고는 그대로"`처럼 뒤에 붙입니다.

> [!NOTE]
> `approve.py`는 사용자 전용입니다. Claude 세션이 실행하려 하면 훅이 막습니다.

### 독립 검토

설계 문서와 구현은 **작성 과정을 모르는 다른 모델**이 검토합니다.

| 검토 | 맡는 모델 | 쓸 수 없으면 |
|---|---|---|
| 문서 (요구사항·설계) | Gemini (`agy`) | Codex → Claude Opus |
| 구현 (코드·보안·원문 대조) | Codex | Gemini → Claude Opus |
| 수정 후 재확인 | Codex | Gemini → Claude Opus |

검토자에게는 커밋된 파일만 넘기고 인계나 작성자의 결론은 주지 않습니다. 자세한 규칙은 [.claude/docs/review.md](.claude/docs/review.md)에 있습니다.

### 가벼운 프로필

`harness.json`에서 `"profile": "lite"`로 바꾸면 관문 0과 설계 확인의 쓰기 잠금을 생략합니다. 원본·`.env` 보호, 위험한 명령 차단, 에이전트별 쓰기 범위는 그대로 유지됩니다. 기존 앱에 기능을 조금 더하는 정도의 작업에 맞습니다.

### 대시보드

진행 상태를 브라우저에서 볼 수 있습니다. 읽기 전용이고 내 컴퓨터에서만 열립니다. 역할별 방(Main, research-doc, backend-dev, frontend-dev, qa, Review)에 누가 일하는지 보이고, 방이 따로 없는 에이전트는 General 방에 모입니다.

```bash
python3 .claude/dashboard/server.py          # http://localhost:8765
python3 .claude/dashboard/server.py --demo   # 가짜 데이터로 미리 보기
```

### 팀으로 쓰기

여러 명이 같은 프로젝트를 동시에 작업할 때는 [팀 부가 기능(claude-code-harness-team)](https://github.com/Paplani/claude-code-harness-team)을 이 하네스 위에 얹습니다. 브랜치 하나를 작업 하나로 두고, 요구사항과 설계는 관리인이 승인한 PR로만 main에 들어가게 합니다. 작업 브랜치 안에서는 이 하네스가 그대로 돕니다.

```bash
git clone https://github.com/Paplani/claude-code-harness-team.git
python3 claude-code-harness-team/install.py <내 프로젝트 폴더>
```

팀용 파일과 팀 규칙은 모두 그 저장소에 있습니다. 얹지 않으면 이 하네스의 동작은 달라지지 않습니다. `harness.json`에 `team` 절이 있는데 팀 부가 기능이 없으면 팀 규칙 없이 일하게 되므로, 하네스가 쓰기와 커밋을 멈추고 알려 줍니다.

### Antigravity와 함께 쓰기

설계와 승인은 Antigravity 창에서 하고 구현은 뒤에서 `run.py`로 돌리는 방식입니다. [.claude/docs/agy-orchestrator.md](.claude/docs/agy-orchestrator.md)를 참고하세요.

---

## 안전장치의 범위와 한계

네 겹으로 지킵니다. **모두 실수를 막기 위한 장치이지 보안 경계가 아닙니다.**

```mermaid
flowchart LR
    S1["<b>① 보호 훅</b><br/>도구를 쓸 때마다<br/><br/>원본 · .env 보호<br/>승인 전 쓰기 차단<br/>위험한 명령 차단"]
    S2["<b>② 기록 훅</b><br/>말할 때마다<br/><br/>사용자 발언 원문<br/>관문 승인 기록<br/>세션은 못 고침"]
    S3["<b>③ 인계 검사</b><br/>교대 · 커밋할 때<br/><br/>파일 · 커밋 · 인용<br/>사라진 작업 확인<br/>걸리면 커밋 안 함"]
    S4["<b>④ 독립 검토</b><br/>설계 확인 · 관문 2<br/><br/>다른 모델이<br/>커밋된 것만 보고<br/>문제를 알림"]
    S1 --> S2 --> S3 --> S4
```

### 무엇이 막히나

| 대상 | 동작 |
|---|---|
| `protected` 폴더, `.env`·`.env.*` 쓰기 | **막음** |
| `.env` 읽기·출력·검색 | **막음** |
| `사용자지시.md`, `승인기록.md` 쓰기 | **막음** (훅만 씀) |
| 관문 0 승인 전의 설계 문서 쓰기 | **막음** (`lite` 프로필에서는 생략) |
| 설계 확인 승인 전의 앱 코드 쓰기 | **막음** (`lite` 프로필에서는 생략) |
| 서브에이전트의 범위 밖 쓰기, `git commit`·`push` 등 | **막음** |
| `git stash`·`reset --hard`·`clean`·`restore`, 강제 push, DB 통째 삭제 | **막음** (`env`·`nohup`·`timeout`·`nice`·`xargs`를 앞에 붙이거나 `bash -c '…'`로 싸도 같은 검사를 받습니다) |
| 세션이 `approve.py`·`agy-bridge.py`를 실행 | **막음** (자체 승인 방지) |
| 하네스 파일(`CLAUDE.md`, `.claude/`의 설정·훅·스크립트·문서·대시보드) 수정 | 대화형은 **확인 창**, 무인 실행은 **막음** |
| 같은 폴더의 두 번째 Claude 세션 | 시작할 때 **알림**, 기준 파일을 덮어쓰지 않음 |

> [!WARNING]
> **훅이 보지 못하는 것이 있습니다.**
> - 스크립트 파일 안에서 하는 쓰기, 명령 치환 `$(...)`이나 글로브(`*`)로 만든 경로
> - `설계_요약.md`와 다르게 구현하는 것 (요약이 바뀌었는지만 봅니다)
> - 인계 안에서 내용끼리 모순되는 것, 문제가 남았는데 `통과`로 적은 항목
> - 모델의 컨텍스트 크기 (교대 기준은 100만 토큰 모델용 고정값이며 `.claude/hooks/ctx.conf`에 있습니다)

### 설치하면 바뀌는 것

`.claude/settings.json`이 이 프로젝트에서 다음을 적용합니다. 다른 프로젝트에는 영향이 없습니다.

- 훅 연결: 쓰기·명령 검사, 사용자 발언 기록, 컨텍스트 측정, 세션 시작·종료 처리
- `.env`와 `.env.local` 읽기 금지
- `git status`·`diff`·`log`·`add`·`commit`과 하네스 스크립트를 확인 없이 허용
- 자동 압축을 60만 토큰 기준으로 미루고, 대기 중 압축을 끔
- `claude-mem` 플러그인을 끔

> [!CAUTION]
> 채팅에 쓴 말은 `사용자지시.md`에 그대로 남습니다. 비밀번호는 채팅에 쓰지 말고 `.env`에 직접 넣으세요.

---

## 파일 구성

<details>
<summary><b>디렉터리 트리 보기</b></summary>

<br>

```text
.
├── CLAUDE.md                     # 모든 세션이 지키는 규칙
├── CHANGELOG.md                  # 버전별 변경 이력
└── .claude/
    ├── harness.json              # 프로젝트 설정 (사용자가 채움)
    ├── settings.json             # 훅 연결과 권한
    ├── hooks/
    │   ├── protect-hook.py       # 보호 훅 진입점 (고장 나면 쓰기를 막음)
    │   ├── protect.py            # 쓰기·명령 검사 (원본·.env·승인 전 쓰기·위험한 명령)
    │   ├── record-user.py        # 사용자 발언과 관문 승인 기록
    │   ├── context-guard.py      # 컨텍스트 측정, 교대 알림
    │   ├── session-start.py      # 인계·비교표·조건 주입, 두 번째 세션 알림
    │   ├── swap-on-stop.py       # 교대 준비가 끝난 세션을 닫음
    │   └── ctx.conf              # 교대 기준 토큰 수
    ├── scripts/
    │   ├── setup.py              # 설정 점검·적용
    │   ├── chat.py · run.py      # 대화형 자동 교대 · 무인 실행
    │   ├── approve.py            # 터미널에서 관문 승인 (사용자 전용)
    │   ├── handoff-commit.py     # 인계 채우기 → 검사 → 커밋
    │   ├── claude-review.py      # 독립 검토
    │   └── harness-test.py       # 하네스 시험
    ├── agents/                   # backend-dev · frontend-dev · qa · research-doc · triage
    ├── prompts/lead.md           # 무인 실행 지시문
    ├── docs/                     # 필요할 때만 읽는 세부 규칙
    ├── handoff/                  # 인계.md · 승인기록.md · 사용자지시.md · 양식
    ├── state/                    # decisions.md · status · reports/
    └── dashboard/                # 진행 상태 대시보드
```

</details>

| 파일 | 내용 | 누가 쓰나 |
|---|---|---|
| `.claude/handoff/인계.md` | 현재 상태와 다음 할 일. 항상 최신으로 덮어씀 | 세션 |
| `.claude/handoff/사용자지시.md` | 사용자가 한 말의 원문. 커밋되지 않음 | 훅 |
| `.claude/handoff/승인기록.md` | 관문 승인 기록 | 훅 |
| `.claude/state/decisions.md` | 정한 것과 이유, 지킬 조건, 실패한 방법. 추가만 함 | 세션 |
| `.claude/state/reports/` | 에이전트 보고서, 지적 표, 관문 요약 | 세션 |
| `.claude/reviews/` | 독립 검토 결과 | 검토 스크립트 |

---

## 문제가 생겼을 때

| 증상 | 원인과 해결 |
|---|---|
| `차단(protect): 보호 훅이 고장 나서 막습니다` | 훅이 실행되지 못했습니다. `.claude/scripts/setup.py --check`로 `harness.json`을 확인하고 `python3`가 설치돼 있는지 봅니다 |
| `아직 설계 확인 승인 전입니다` | 앱 코드는 `설계 확인 승인` 뒤에 쓸 수 있습니다. `설계_요약.md`를 보고 승인합니다 |
| `승인한 뒤에 설계_요약.md가 바뀌었습니다` | 바뀐 부분을 확인하고 `설계 확인 승인`을 다시 입력합니다 |
| `승인으로 기록하지 않았습니다` | 첫 줄에 승인 문구만 씁니다. 관문 이름이 표의 문구와 같은지 확인합니다 |
| `이 폴더에 다른 Claude 세션이 열려 있습니다` | 같은 폴더에 Claude 창이 둘입니다. 하나를 닫고, 남은 창에서 `/clear`를 입력합니다 |
| 하네스 파일을 고칠 때마다 확인 창이 뜸 | 의도한 동작입니다. 하네스 자체를 고치는 중이면 `HARNESS_DEV=1 .claude/scripts/chat.py`로 시작합니다 |
| 교대가 일어나지 않음 | `chat.py`로 시작했는지 확인합니다. `claude`를 직접 실행했다면 교대 안내가 나올 때 `/clear`를 입력합니다 |
| `교대 기준보다 작은 … 토큰에서 자동 압축됐습니다` | 모델의 컨텍스트가 100만 토큰보다 작습니다. `.claude/hooks/ctx.conf`의 숫자를 낮춥니다 |
| `컨텍스트 크기를 세 번 연달아 재지 못했습니다` | `/context`로 직접 확인하고, 크면 "교대해 줘"라고 말합니다 |
| `run.py`가 바로 끝남 | 상태가 `CONTINUE`가 아닙니다. `.claude/state/status`의 둘째 줄을 확인합니다. 상태 파일이 없다고 나오면 `setup.py`를 먼저 실행합니다 |
| `이미 run.py가 실행 중입니다`, `이미 chat.py가 실행 중입니다` | 다른 터미널에서 돌고 있습니다. 하나만 실행합니다 |

---

## 실습에서 써 본 결과

2026-12-03~06에 FastAPI·React·MariaDB를 쓰는 웹앱 실습 프로젝트에 적용했습니다. 수치는 이 저장소 밖의 실습 기록에서 가져왔습니다.

| 세션 | 자동 교대 | 자동 압축 | 가장 컸던 컨텍스트 | 커밋 | 훅이 기록한 승인 | 인계 검사가 막은 틀린 인계 |
|---:|---:|---:|---:|---:|---:|---:|
| 22개 | 15번 | **0번** | 469,689 토큰 | 219개 | 17건 | 2번 |

- 최대 컨텍스트는 교대 안전선인 48만 아래였습니다.
- 인계 검사가 막은 2번은 v6.7을 적용한 마지막 두 세션에서 나왔습니다.
- **놓친 것도 있었습니다.** 관문 승인 뒤 교대 여부를 확인하는 규칙을 세션이 한 번 빠뜨렸고, v6.7.1에서 승인 훅이 직접 알려 주도록 고쳤습니다. 인계 안에서 제출 파일 버전을 서로 다르게 적은 모순은 검사가 잡지 못했습니다.

---

## 하네스 유지보수

- **시험**: 훅이나 스크립트를 고친 뒤에는 `.claude/scripts/harness-test.py`를 돌립니다. 프로젝트 대신 임시 복사본에서 900여 가지를 검사하며, macOS에서는 15분쯤 걸립니다. `--only "인계"`처럼 제목 일부를 주면 그 부분만 보고, `-v`를 붙이면 부분별 개수와 시간을 보여 줍니다. GitHub Actions에서도 실행합니다.
- **하네스 파일 편집**: 세션이 하네스 파일을 고치려 하면 확인 창이 뜹니다. 하네스 자체를 고치는 중이면 `HARNESS_DEV=1`로 시작해 끕니다.
- **변경 이력**: 버전별 변경 내용은 [CHANGELOG.md](CHANGELOG.md)에 있습니다.
- **만든 방법**: Claude Code와 함께 설계하고 작성했으며, 고칠 때마다 Codex와 Gemini의 독립 검증을 받았습니다.

[MIT 라이선스](LICENSE)로 공개합니다.
