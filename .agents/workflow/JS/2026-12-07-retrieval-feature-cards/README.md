# 기능 카드 검색과 로컬 LLM 선택

- 담당: JS
- 날짜: 2026-12-07 ~ 08 (Asia/Seoul)
- 상태: 완료. 제품 변경 없음. JS 결정(2026-12-08): 결과만 기록하고 평가 코드·로컬 모델은 삭제. 이후 방향은 `gpt-6-luna` 투표
- 선행 작업: [임베딩 모델 비교](../2026-12-07-retrieval-embedding-models/README.md), [검색 설정 실험과 LLM 비교](../2026-12-07-retrieval-tuning-llm-compare/README.md)

## 목표

LLM 투표(외부 전송 문제로 보류) 없이 Studio 검색을 올릴 방법을 찾는다. 1) 파일 단위 기능 카드, 안 되면 2) 로컬 LLM 선택 + 카드. JS가 자리를 비우며 "테스트해볼 수 있는 건 전부" 요청해 3) 추가 탐색을 더했다.

## 결정과 근거

- 사전 등록을 단계마다 측정 전에 썼다(3단계는 2단계 측정 전에 추가 등록).
- `qwen3:8b`가 첫 3개 평균 39초라 규칙대로 `qwen3:4b`로 바꿨다.
- 자율 실행 규칙: 유료 호출·main 커밋·push·서비스 재시작 없음. `gpt-6-luna` 선택은 저장본만 재사용했다.
- 로컬 LLM 실행 중 같은 Ollama로 임베딩하면 5초 제한을 넘는 케이스가 생겨, 측정은 LLM 실행이 끝난 뒤 따로 했다.

## 결과

- 기능 카드: 확인용 MES +1.3%p(구간이 0을 지남). LLM 혼자보다 낮다.
- 로컬 `qwen3:4b`: 혼자 0.45~0.52, 투표 w1은 현재 기본값과 같고 w2부터 낮다. 카드와 함께도 기본값을 넘지 못했다.
- `gpt-6-luna` 투표: 가중치 2~8 차이 없음, 카드 추가 효과 없음.
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-feature-cards-results-2026-12-08.md), [분석 로그](logs/analysis-2026-12-08.json)

## 변경 파일

- `PRJ/docs/retrieval-feature-cards-preregistration.md`, `retrieval-feature-cards-results-2026-12-08.md`(새 파일)
- 측정에 쓴 평가 코드는 병합하지 않았다(JS 결정).

## 검증

| 위치 | 명령 | 결과 | 종류 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 86 passed | 순수 단위 테스트 |
| PRJ/backend | `evaluate.py` 카드·로컬·gpt 저장본 전략 5회 측정 | 종료 코드 0, 케이스 오류 0(Ollama 경합으로 버린 첫 시도 제외) | 실제 실행, 격리 pgvector, 유료 호출 0 |
| PRJ/backend | `llm_file_pick.py pick --ollama-url` `qwen3:4b` 2회 | 각 476회, 실패 0 | 로컬 모델 |

## 인계

- JS 결정: `gpt-6-luna` 투표를 제품에 넣는다(별도 작업).
- 측정용 로컬 모델(`qwen3:8b`, `qwen3:4b`)은 지웠다.
