# 상용 LLM 대비 우리 방식의 효과 측정 (2026-12-05)

실제 OpenAI API `gpt-6-luna`를 호출했다. 소표본(입력 3개 도메인 또는 골든셋 28개)이며 사람 평가는 포함하지 않았다. 비용은 OpenAI 응답에 비용 필드가 없어 측정하지 못했다(호출·토큰만 기록).

## 1. 문서 생성 파이프라인 vs 단독 LLM (자동 지표)

격리 Compose 스택(`planning-studio-compare`)에서 `scripts/evaluate_luna.py`를 실행했다. 기준선은 `scripts/compare_baseline.py`의 `openai:gpt-6-luna` 경로다. 원본: `PRJ/docs/comparison-evaluation/comparison-summary.json`, 보고서: `comparison-report.md`.

| 군 | 구조 통과 | 스키마 오류 | blocking | 요청대로만 수정 | 요청 외 변경 키 | 호출 수 | 토큰 | 시간(초) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Studio 파이프라인 | 2/6 | 0 | 0 | 2/6 | 156 | 69 | 727,479 | 543 |
| 단독 LLM | 3/6 | 2 | 3 | 4/6 | 0 | 11 | 100,409 | 284 |

- Studio는 스키마·참조 오류가 없었지만, 수정 결과에서 요청 외 변경이 많았다(events-1·2에서 edge 항목 약 150개). 번호 재부여인지 실제 변경인지 확인이 필요하다.
- 단독 LLM은 6회 중 2회 스키마 오류, 3회 blocking 이슈가 있었다.
- **이 지표로는 Studio 파이프라인이 단독 LLM보다 낫다고 말할 수 없다.** 사람 평가 전이다.

## 2. 저장소 근거 정확도 (골든셋 28개, 기대 파일 맞히기)

`scripts/grounding_eval.py`. 단독 LLM은 `openai:gpt-6-luna`를 3회 반복(총 168 호출, 실패 0). Studio는 기록된 `hybrid_tests` 검색 결과를 사용했다(새 호출 없음).

| 군 | recall@5 | recall@10 | MRR |
| --- | --- | --- | --- |
| 단독 LLM (요청만) | 0.099 | 0.099 | 0.188 |
| 단독 LLM (저장소 파일 목록 제공) | 0.491 | 0.510 | 0.766 |
| Studio 검색 (hybrid_tests) | 0.538 | 0.679 | 0.779 |

- 저장소 정보가 없는 상용 LLM은 기대 파일을 거의 찾지 못한다. 이 차이는 크다.
- 파일 목록을 줘도 LLM은 파일 이름만 보게 된다. 그 조건에서도 Studio 검색이 recall@5·MRR에서 약간 높고, recall@10에서는 뚜렷이 높다(0.68 vs 0.51).
- 골든셋 정답은 우리 팀이 정했다. 소표본이며 케이스 수가 적다.

## 결론과 한계

- "저장소를 모르는 상용 LLM보다 저장소 근거를 찾는 능력이 낫다"는 근거가 있다.
- "문서 생성 품질이 상용 LLM보다 낫다"는 근거가 없다. 자동 지표에서 구조 통과는 비슷하고, 호출·토큰은 약 6~7배다.
- 사람 평가(요구 반영, 일관성, 사용 가능성)는 아직 없다.
- 단독 LLM은 1개 모델(gpt-6-luna)뿐이다. 다른 상용 모델은 측정하지 않았다.

## 이번에 바뀐 스크립트 (미커밋)

- `scripts/compare_baseline.py`: `openai:<id>` 형식으로 OpenAI 직접 호출 경로 추가(OpenRouter 전용 필드 제거).
- `scripts/evaluate_luna.py`: health 검사에 provider=openai 허용, 평가 예산 가드를 US$3에서 US$1000으로 올림(사용자 요청: 비용 상한 없음).
- `scripts/grounding_eval.py`: 신규.
