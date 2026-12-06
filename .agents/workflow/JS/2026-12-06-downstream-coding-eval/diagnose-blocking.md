# 진단: Studio 문서 생성 blocking 원인 (2026-12-06)

- 담당 팀원: JS. 참여 AI: Claude Code(메인 세션)
- 목표: 본 평가에서 petstore-08·12의 A군 문서가 blocking으로 나오지 않은 원인을 찾는다. 평가 집계와 별개이며 결과를 바꾸지 않는다.
- 환경: 격리 Compose 프로젝트 `studio-downstream-diag`(본 평가와 같은 설정, mock 인증, live AI, gpt-6-luna). 끝난 뒤 `down -v`. 서비스 컨테이너는 건드리지 않았다.

## 재현 (실측)

| 생성 | 결과 | repair 출력 토큰 |
| --- | --- | --- |
| 본 평가 petstore-01 | 성공 | 5,456 |
| 본 평가 petstore-02 | 성공 | 7,568 |
| 본 평가 petstore-08 | blocking 1 → 실패 | 693 |
| 본 평가 petstore-12 | blocking 1 → 실패 | 1,175 |
| 진단 petstore-08 | 성공 | 7,023 |
| 진단 petstore-12 | blocking 2 → 실패 | 1,791 |

- 6회 모두 첫 구현 계획에 blocking이 있어 `repair`가 돌았다. 성공은 repair가 전체 기획을 다시 낸 경우, 실패는 repair 출력이 짧은 경우다. petstore-08은 같은 조건에서 한 번 실패, 한 번 성공해 확률적이다.
- 진단 petstore-12의 blocking: 작업 `task-stock-flow`·`task-shortage-result`가 없는 요구사항 ID `req-stock-shortage`를 참조(실제 ID `req-shortage-block`). `source_review.py:57` 검사.

## 원인 확인 (repair 단독 재호출 2회, 실측)

실패한 후보와 그 issues로 제품 `generation.generate("repair", …)`를 격리 API 컨테이너에서 직접 2회 호출했다(재현 스크립트는 scratch, 커밋하지 않음).

| 호출 | 출력 토큰 | ID 수정 | 출력 산출물 개수 (PRD 섹션/요구사항/기능/흐름 노드/화면/구현 작업) | worker 보호 조건 |
| --- | --- | --- | --- | --- |
| 입력 후보 | - | - | 4/4/6/12/4/3 | - |
| 1 | 1,932 | 고침 | 0/0/0/0/0/3 | 버림 |
| 2 | 2,872 | 고침 | 0/0/0/0/0/3 | 버림 |

- 모델은 틀린 ID를 맞게 고치지만 구현 계획만 내고 나머지 산출물을 빈 배열로 낸다. `worker.py`의 `artifact_parts` 보호 조건이 "기존 산출물을 잃은 repair"를 통째로 버리므로 원래 blocking이 남는다.
- 지침 `prompts/source.v1.md:6`의 "repair는 지적된 연결 오류만 보정한다"가 축약 출력을 유도하는 것으로 보인다(추정). PR #62(revise 축약 출력으로 흐름이 비던 문제)와 같은 유형이다.
- 결론: 본 평가의 Studio 실패 4회는 모델의 구현 품질이 아니라 repair 결과 병합 방식의 제품 결함 때문이다. 이 결함은 평가뿐 아니라 실제 사용(저장소 기반 기획)에서도 약 절반의 확률로 승인 불가 수정안을 만든다(6회 중 3회, 소표본).

## 수정 선택지 (JS 결정 필요, 제품 코드 변경은 하지 않음)

1. 서버 병합: repair 결과에서 비어 있는 산출물은 원래 후보 것을 유지하고, 병합본 전체를 기존 검사로 다시 검증한다. repair가 산출물 전체를 지우는 것은 정당한 수정이 아니므로 빈 값을 "변경 없음"으로 읽어도 안전하다. 추천.
2. 지침 수정: repair도 전체 snapshot을 반환하라고 명시한다. 모델 순응에 기대므로 확률적으로 남는다.
3. 둘 다.

## 부수 사항

- 진단 petstore-08은 `--stop-worker` 없이 승인해 승인 뒤 API 명세 job이 돌았을 수 있다(worker 로그의 api_spec 언급 0줄). 유료 호출 몇 회가 더 있었을 수 있다.
- 비용: 진단 생성 2회(각 약 7회 호출)와 repair 재호출 2회. OpenAI 응답에 금액 없음.
