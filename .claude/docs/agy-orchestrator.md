# Antigravity 단일 창 오케스트레이터 가이드

사용자가 Antigravity 창 하나에서 설계·판단·관문을 총괄하고, Claude Code(`run.py`)를 뒤에서 구현 엔진으로 돌릴 때 따르는 운영 규칙이다.

## 1. 난이도별 라우팅 (S / M / L)과 역할 분담

모든 일을 풀 워크플로우에 태우면 쉬운 일에 과도한 토큰이 든다. 입구에서 난이도를 먼저 판별해 경로를 고른다.

| 난이도 | 예시 | 실행 경로 | `harness.json` profile |
|---|---|---|---|
| **S (소규모·단순)** | 1~2파일 버그 수정, UI 문구·스타일, 간단한 스크립트 | Antigravity가 바로 처리하거나 Claude 1턴 직접 수정 + 테스트 (`run.py`·서브에이전트·관문 생략) | `lite` (또는 미사용) |
| **M (중규모 기능)** | API/화면 1~2개 추가, 기존 앱 기능 확장 | 짧은 10줄 계획 합의 → Claude 단일 세션(가벼운 모델) 구현·테스트 → 필요 시 검토 1회 | `lite` (보안·원본·위험명령만 차단, 관문 ⓪·설계확인 잠금 해제) |
| **L (대규모·장기)** | 며칠짜리 신규 앱, 요구사항 모호·고객 확인 필요 | v7.0 풀 워크플로우 (`agy-bridge.py` → `run.py` → 5관문 → `gate-pack.py` → 독립 검토) | `full` (기본값) |

- **Antigravity (상위 오케스트레이터):** 난이도 판별(S/M/L), 사용자 소통, 요구사항·설계 확정, 관문(⓪·설계 확인·①②③) 최종 판정, `BLOCKED` 원인 진단 및 해결 방향 제시.
- **Claude Code (`run.py`):** 확정된 문서와 지시를 받아 `backend-dev`·`frontend-dev`·`qa`·`research-doc`·`triage`로 구현·시험·커밋·독립 검토 수행.

## 2. 브리지 명령 (`.claude/scripts/agy-bridge.py`)

Claude 세션은 `protect.py`가 이 스크립트 실행을 막는다(자체 승인 방지). 사용자 확인을 거친 Antigravity만 실행한다.

```bash
.claude/scripts/agy-bridge.py brief                                      # 새 대화·/compact 후 상태 복원
.claude/scripts/agy-bridge.py status                                     # 현재 status·승인·git·인계 요약
.claude/scripts/agy-bridge.py say "<사용자의 말 또는 기술 해결 지침>"     # 사용자지시.md 기록(해시 포함)
.claude/scripts/agy-bridge.py approve --continue "<관문>" ["추가 지시"]   # 승인 기록 + status=CONTINUE
.claude/scripts/agy-bridge.py cancel ["변경 사유"]                        # 설계 확인 취소(앱 쓰기 재잠금)
```

## 3. Antigravity 컨텍스트 관리 (장기 프로젝트 대비)

Antigravity 대화도 며칠씩 이어지면 컨텍스트가 길어져 판단력이 떨어질 수 있다. 모든 프로젝트 상태는 파일(`인계.md`, `승인기록.md`, `decisions.md`, `reports/`)에 영속화돼 있으므로 **대화 기억에 의존하지 않는다.**

- **관문(GATE) 하나를 통과한 직후** 또는 대화가 길어졌을 때: `/compact`를 실행하거나 새 Antigravity 대화를 연다.
- **새 대화·`/compact` 직후 첫 명령:** `.claude/scripts/agy-bridge.py brief`를 실행해 현재 상태, 최근 승인, 인계 핵심(1·2·5·8절), 살아있는 조건, 최근 보고서 경로를 한 번에 복원한다.

## 4. `run.py` 실행 및 복귀 루프

1. 사용자가 관문을 승인하면 `agy-bridge.py approve --continue "<관문>"` 실행 후 `.claude/scripts/run.py`를 백그라운드로 실행한다.
2. `run.py`가 다음 `GATE`, `BLOCKED`, 또는 `DONE`에서 종료되면 자동으로 알림을 받는다.
3. 종료 시 `agy-bridge.py brief`와 해당 보고서(`gate-pack.py` 요약팩, 지적표, QA 보고서)를 확인한다:
   - **`GATE`:** 핵심 결과·지적 판정 제안·사용자 결정 필요 사항만 압축해 보고.
   - **`BLOCKED` (2회 수정 실패 등):** 기술 문제라면 원인 진단 후 해결 지침을 `agy-bridge.py say`로 넣고 `status=CONTINUE`로 재개하거나, 업무 판단이 걸렸으면 사용자에게 질문.
   - **`DONE`:** 최종 산출물과 제출 점검 결과를 보고.
