# 저장소 지식 검색 후속 작업 (2026-12-04)

- 날짜: 2026-12-04 (Asia/Seoul)
- 담당 팀원: JS
- 상태: 구현·측정 완료. PR 스택은 병합 대기 중이다(아래 표).
- 참여 AI 에이전트: Claude(구현·기록), GPT/Codex(리뷰), 메인 세션(유료 측정 실행·조율). 각 작업의 담당 범위는 작업별 기록에 있다.
- 배경: [저장소 지식 검색 평가 기반 (PR1)](../2026-12-03-knowledge-retrieval/README.md)의 후속 작업.

## 목표

PR #48(하이브리드 검색)·#49(API 명세 근거 묶음) 이후 남은 일을 처리한다.

- 기획 근거 선택의 지연을 줄인다.
- AI가 지어낸 근거 인용 때문에 생성이 실패하지 않게 한다.
- 골든셋을 확장해 채택 판정을 보강한다.
- 구현 계획·역할 검토에도 단계별 코드 근거 묶음을 둔다.

## 후속 작업과 기록

- #54 리뷰: P1 NUL 문자 `target_id`로 제거 기록 저장 실패·유료 재호출 반복(병합 전 수정 권장), P2 `target_id`에 복사된 원문, P2 8자 미만 제거 인용 미가림, P3 `--review-only --repeats 0`.

| 작업 | 기록 | PR 본문 |
| --- | --- | --- |
| 비밀 스캔·그래프 계산 캐시 | [graph-cache.md](graph-cache.md) | [pr-graph-cache-body.md](pr-graph-cache-body.md) |
| 지어낸 근거 ID·인용만 제거하고 생성 계속 | [evidence-ids.md](evidence-ids.md) | [pr-evidence-ids-body.md](pr-evidence-ids-body.md) |
| 기획 근거 골든셋 52개로 확장 | golden-set.md(#52 브랜치 `feat/knowledge-followup-golden`에 있음. 병합 전에는 이 브랜치에 없다) | #52 PR 본문 |
| 구현 계획·역할 검토 단계별 근거 묶음 | [stage-packs.md](stage-packs.md) | [pr-stage-packs-body.md](pr-stage-packs-body.md) |
| 역할 검토 근거 제거 방식과 검토 묶음 기본 on | [review-evidence-removal.md](review-evidence-removal.md) | [pr-review-evidence-removal-body.md](pr-review-evidence-removal-body.md) |

## PR 스택

| PR | 브랜치 | 대상 | 내용 |
| --- | --- | --- | --- |
| #48 | `feat/knowledge-retrieval-hybrid` | `main` | 하이브리드 검색 |
| #49 | `feat/knowledge-retrieval-api-spec-pack` | #48 | API 명세 근거 묶음 |
| #50 | `feat/knowledge-followup-graph-cache` | #49 | 비밀 스캔·그래프 캐시 |
| #51 | `feat/knowledge-followup-evidence-ids` | #50 | 근거 제거 규칙 |
| #52 (draft) | `feat/knowledge-followup-golden` | #49 | 골든셋 확장(JS 검수 대기) |
| #53 | `feat/knowledge-followup-stage-packs` | #51 | 단계별 근거 묶음 |
| (미생성) | `feat/knowledge-followup-review-evidence-removal` | #53 | 역할 검토 근거 제거, 검토 묶음 기본 on |

## 측정 요약

| 작업 | 측정 | 결과 |
| --- | --- | --- |
| graph-cache | 로컬 지연. 원본·신규 교차 실행, 출력 동일성 확인 | 기획 근거 선택 지연이 크게 줄었다(첫 측정 studio 143 → 약 38ms). 순위·근거는 동일하다. [기록](graph-cache.md) |
| evidence-ids | API 명세 live 20회 | pack 실패 1/10(인용 불일치)을 Q51로 제거 처리했다. 재측정은 생략했다(Q55). |
| golden | 무료 검색 평가 52케이스 | 채택 하이브리드가 Q26 기준을 유지했다(전체 recall@10 0.675, MRR 0.696). 새 24케이스는 AI 초안이라 JS 검수가 필요하다. |
| stage-packs | live 70회 | 구현 계획 재현율 0.826 → 0.891로 통과해 기본 on. 역할 검토는 인용 유효율 0.84 → 0.60으로 미달했다(전체 실패 방식이 원인). |
| review-evidence-removal | live 55회(`--review-only`) | 코드 근거 지적 0.093 → 0.134, 완료율 1.0/1.0, 제거 비율 0.049로 사전 등록 기준을 통과해 검토 묶음 기본 on. 원래 정의(0.68 → 0.72)도 통과. 표본이 작고 묶음 직접 인용은 2건이다. |

## 결정 (JS)

- Q51: API 명세의 인용문 불일치도 근거만 제거하고 그 항목을 미확인으로 처리한다.
- Q52: 같은 제거 규칙을 기획 정책 단계에도 적용한다. 근거가 모두 빠진 확정 정책은 `unresolved/inference`로 강등한다.
- Q53: 골든셋 새 24개 케이스는 JS 검수 후 병합한다. 검수 전에는 초안(draft) PR(#52)로 둔다.
- Q54: `user` 출처 확정 정책에도 강등을 적용한다(범위 확장 유지).
- Q55: Q51 적용 후 유료 재측정은 생략한다. 운영 로그로 빈도를 확인한다.
- Q56: 저장된 검토 묶음이 맞지 않으면 대기 중인 역할을 고정 문구로 실패 처리한다.
- Q57: 단계별 묶음 유료 측정은 사전 등록대로 5역할 70회로 하고 메인 세션이 실행한다.
- Q58: 검토 응답에 묶음 근거의 위치만 노출하고(인용문 없음) 화면에서 위치로 이동하게 한다.
- Q59: revise job은 묶음을 새로 만들지 않는다.
- Q60: PR 순서는 #49 ← graph-cache ← evidence-ids ← stage-packs다.
- Q61: 플래그를 구현 계획(기본 true)과 역할 검토(당시 기본 false)로 나눈다.
- Q62: 역할 검토 근거를 제거 방식으로 바꾸고 재측정한다. 통과해 검토 묶음을 기본 on으로 바꿨다.
- Q63: 판정이 끝난 구현 계획·역할 검토 묶음 PR(#53)을 먼저 열고, Q62는 그 위에 별도 PR로 쌓는다.
- Q64: v2 동의 문구에 "이후 단계 호출 포함" 문장을 추가한다. 문자열 가림은 넓히지 않고, 범위 버전 `plan+stage_packs.v2`는 유지한다.

## 후속 작업

- #53 리뷰 P2 4건([pr-stage-packs-body.md](pr-stage-packs-body.md) "후속 작업")
  - 재개 작업의 falsy 손상값(`worker.py`)
  - 이전 동의 범위로 복구된 데이터의 복사 원문(`role_reviews.py`·`api_specs.py`)
  - 검토 묶음이 손상됐을 때의 ID 충돌(`role_reviews.py`)
  - revise/repair 결과에 저장되는 `[제외된 근거]` 표시(`worker.py`)
- 승인 차단 건수 모니터링: 구현 묶음 on 이후 blocking 건수가 15 → 22로 늘었다. 운영에서 승인 차단 빈도를 지켜본다.
- 8자 미만 조각은 가리지 않는다(`MASK_MIN_QUOTE`). 이 기준이 충분한지 다시 판단한다.
- 골든셋 새 24케이스의 JS 검수(#52 draft).

## 인계

- JS: 위 PR 스택 순서대로 병합한다. 앞 PR이 병합되면 다음 PR의 대상 브랜치를 바꾼다.
- 이번 브랜치(`feat/knowledge-followup-review-evidence-removal`)는 커밋만 했고 push·PR은 하지 않았다.
- Q39 삭제는 JS가 명시적으로 요청할 때만 한다.
- 측정 DB(54373, `studio-stagepack-eval`)는 측정이 끝나 정지·삭제했다.
