# Studio 파이프라인 vs 단독 LLM 비교 평가 계획

작성일: 2026-12-02. 실제 호출 전에 조건을 고정한다. 이 문서와 `scripts/compare_baseline.py`는 코드·mock 테스트까지만 검증됐고 실제 모델 호출은 하지 않았다. 기존 [Luna 평가 계획](evaluation-plan.md)의 입력·수정 규칙·비용 가드를 재사용한다.

## 비교군과 조건

| 군 | 구성 | 호출 |
| --- | --- | --- |
| Studio | 기존 `scripts/evaluate_luna.py` 흐름(질문 응답 → `studio.v1` 생성·서버 검증 → 승인 → 버튼 수정 → 다섯 역할 검토). 이미 저장된 `docs/luna-evaluation/*.json`을 그대로 재사용하며 새로 돌리지 않는다. | 실행당 약 10회(기존 보고서: 6회 합계 58회 보고 + 비용 미확인 실패) |
| 기준선 | 모델 ID를 `--model label=openrouter_id`(또는 `COMPARE_BASELINE_MODELS`)로 받는 단독 LLM. 모델 후보 예: Luna, openai 상용, anthropic 상용. ID는 코드에 고정하지 않는다. | 실행당 최대 2회(생성 1 + 수정 1) |

- 입력: `evaluate_luna.CASES`의 3개 도메인(reading·rooms·events), 도메인당 2회 = 군당 6회. 제외 범위(커뮤니티·결제·외부 캘린더·채팅·외부 공유)는 입력 문장에 포함되어 있다.
- 기준선 프롬프트: 한 번의 단순 프롬프트. 시스템 지시는 "PRD·요구사항·기능명세·유저플로우·와이어프레임을 JSON 하나로, 아래 JSON Schema 형식으로"뿐이며 형식 계약으로 `DraftSnapshot`의 JSON Schema만 전달한다. `studio.v1` 지침, 질문·답변 단계, strict structured output, 서버 보정·재시도, 역할 검토는 쓰지 않는다. 코드 펜스만 제거하고 파싱한다.
- 기준선 수정: 생성 결과가 스키마를 통과해 첫 버튼이 있으면 Studio와 같은 문구로 "버튼 {id}의 label만 ' · 확인'을 붙여 변경, 나머지 유지"를 요청하고 전체 JSON을 받는다. 생성이 실패하면 수정 호출을 하지 않고 수정 실패로 집계한다.
- 알려진 조건 차이: Studio는 질문 응답과 reasoning low, 서버 검증·보정을 거친다. 기준선은 그렇지 않다. 이 차이가 곧 비교 대상(파이프라인 효과)이지만, 모델 차이와 분리되지 않는다. 같은 모델(Luna)끼리의 비교만 파이프라인 효과로 해석하고, 다른 모델 기준선은 "상용 단독 사용 시 참고치"로만 쓴다.
- 기준선도 같은 입력으로 반복 2회. 모델 파라미터는 `max_tokens=16000`, 선택적 `--reasoning-effort`를 쓰며 사용한 값은 보고서에 기록한다.

## 자동 지표

모든 산출물(Studio 후보 포함)을 `app.schema.validate_snapshot`/`changes`로 동일하게 채점한다. 판단 코드는 `compare_baseline.py`.

| 지표 | 정의 |
| --- | --- |
| 스키마 오류 수 | `Snapshot` pydantic 검증 오류 수(추가 필드 금지 포함) |
| 참조 무결성 | `validate_snapshot`의 blocking 이슈 수(요구사항·기능·흐름·화면·버튼 대상 참조, 도달성, 분기). warning은 별도 집계 |
| 제외 범위 위반 | 도메인별 제외 키워드가 "제외·하지 않는" 같은 제외 표현이 아닌 문자열에 나타난 수. 키워드 후보이므로 사람이 확인한다 |
| 수정 요청 정확도 | 요청 버튼 label만 바뀐 결과와 완전 일치 여부, `changes()`로 요청 외 변경된 항목 키 |
| 호출·토큰·비용·시간 | 공급자 보고 usage 합. 비용은 하한이며 비용 미확인 호출 수를 따로 표시 |
| 구조 통과 | 생성됨 + 스키마 오류 0 + blocking 0 + 제외 위반 0 + 요청대로만 수정 |

- 실패(호출 오류, 비JSON, 미완료 응답, 스키마 오류)도 분모 6에 포함한다. 기록이 없는 실행은 실패로 간주한다.
- 실패한 호출을 재호출해 성공만 남기지 않는다. 완료 기록(`finished`)이 있는 실행은 다시 실행되지 않는다.
- Studio의 근거 검증 실패 역할처럼 usage가 없는 실패는 호출·비용 미확인으로 센다.

## 사람 평가

`blind-sheet`가 결과를 실행마다 A/B/C…로 섞어 `blind-sheet.md`를 만든다(2026-12-08 수정됨). 시트는 실행마다 원 아이디어를 한 번 보여주고, 후보마다 수정 요청 문장, 수정 전(생성 결과)과 수정 후 요약(요구사항·기능의 검수 조건, 기능 예외, 흐름 연결 포함)을 같은 형식으로 보여준다. 모델·시스템·비용·오류·블록 id와 PRD 제목(Studio는 평가 프로젝트 이름 "Luna 평가 · …"가 들어가 출처가 드러난다)은 넣지 않는다. 생성·수정 결과가 없으면 "(생성 결과 없음: 실패)"·"(수정 결과 없음: 실패)"로 표시하며 수정 전 결과로 대체하지 않는다. 매핑(`blind-mapping.json`, 시드 기록)과 `studio-review-sheet.md`는 `--private-dir`(필수)에 따로 쓰고, 평가자용 `blind-sheet.md`는 `--sheet-dir`(기본 `docs/comparison-evaluation/blind-sheet/`)에만 쓴다. 두 디렉토리가 같거나 서로 안에 있으면 거부한다. 평가가 끝나기 전에 매핑을 열지 않는다.

- 요청 반영·일관성·사용 가능성: 1~5점(1 사용 어려움, 3 수정 후 사용 가능, 5 바로 사용 가능), 근거·사유 기록.
- 검토 근거 타당성: Studio만 해당. 블라인드 점수 기록 후 `studio-review-sheet.md`에서 따로 평가한다.
- 평가자: 가능하면 2인 이상이 독립 평가하고, 사람 평가는 자동 지표로 대체하지 않는다.

## 합격 기준

- 자동 기준(군별): 구조 통과 6회 중 5회 이상, 제외 범위 위반 확인 후 0, 요청대로만 수정 6회 중 5회 이상. 기준선에도 동일 기준을 적용하고 결과를 그대로 보고한다. 기준 미달도 결론으로 기록한다.
- 사람 기준: 요청 반영·일관성·사용 가능성 평균이 각각 3점 이상이고 중대한 누락이 없어야 한다. 검토 타당성은 Studio만 3점 이상.
- "Studio 우위" 주장 조건: 같은 모델 비교에서 Studio의 구조 통과 수가 기준선 이상이고 블라인드 평균 점수가 낮지 않으며, 비용·시간 차이를 함께 보고한다. 그 외는 "차이 없음 또는 불명"으로 쓴다.

## 비용 상한과 호출 수 사전 추정

- `baseline`은 `--max-cost-usd`가 필수다. 매 호출 전 기준선 기록 전체의 누적 비용(보고 비용 + 비용 미확인 호출당 예약 US$0.25)이 상한 이상이면 중단한다. 진행 중 1회 호출 비용은 사후 집계라 하드 결제 한도가 아니다. 호출마다 `max_tokens=16000`으로 출력 상한을 둔다. `--confirm-live`와 `OPENROUTER_API_KEY`가 없으면 실행하지 않는다.
- 호출 수: 모델당 3도메인 × 2회 × 최대 2호출 = 최대 12회, 모델 N개면 최대 12N회. 3개 모델이면 최대 36회. `plan` 명령이 네트워크 없이 이 값과 최악 예약액(호출 수 × US$0.25)을 출력한다.
- 비용: 호출당 입력(스키마 포함 약 수천 토큰, 수정 호출은 산출물 전체) + 출력 최대 16,000토큰. 모델별 단가는 사용자가 확인해 `상한 ≥ 최대 호출 수 × (입력 토큰 × 입력 단가 + 16,000 × 출력 단가)`로 정한다. Luna 기존 6회 Studio 실행의 보고 비용은 약 US$0.11(보고 하한)이었다. 상용 모델은 단가가 훨씬 높을 수 있어 상한을 모델별로 따로 정한다(상한은 `baseline` 기록 폴더 전체의 합이므로 여러 모델을 같은 폴더에서 돌리면 합산 상한이다).
- 사용자가 정할 값: 비교할 모델 ID와 라벨, 누적 비용 상한, 반복 횟수(기본 2), reasoning effort(선택), 블라인드 시드, 평가자.

## 실행 순서(예시, 미실행)

```sh
cd PRJ/backend
uv run python ../scripts/compare_baseline.py plan --model luna=<id> --model gpt=<id> --max-cost-usd <상한>
OPENROUTER_API_KEY=<키> uv run python ../scripts/compare_baseline.py baseline --model luna=<id> --max-cost-usd <상한> --confirm-live
uv run python ../scripts/compare_baseline.py score
uv run python ../scripts/compare_baseline.py blind-sheet --seed <정수> --private-dir <평가자가 접근할 수 없는 디렉토리>
```

산출물은 `docs/comparison-evaluation/`(Git 제외)에 `baseline-<label>/<case>-<n>.json`, `comparison-summary.json`, `comparison-report.md`로 저장된다. 사람 평가용 `blind-sheet/blind-sheet.md`는 `--sheet-dir`, `blind-mapping.json`·`studio-review-sheet.md`는 `--private-dir`에 저장된다. 키는 기록하지 않는다. Studio 쪽은 `evaluate_luna.py`가 필요하면 별도 실행으로 만든다(시작 시 모델 `openai/gpt-6-luna`·mock 인증을 확인한다).

## 한계

- 소표본(군당 6회, 3개 도메인)이다. 통계적 유의성이나 일반 성능을 주장하지 않는다. 다른 도메인·언어·모델 버전으로 일반화하지 않는다.
- Studio와 기준선은 질문 응답, reasoning, 서버 검증·보정이 달라 모델 효과와 파이프라인 효과가 섞인다. 같은 모델 쌍만 파이프라인 효과로 읽는다.
- 모델 버전·공급자 라우팅이 시간에 따라 바뀔 수 있다. 실행 날짜와 사용 모델 ID를 보고서에 남긴다.
- 제외 범위 검사는 키워드 휴리스틱이라 오탐·미탐이 있다. 사람 평가자가 최종 확인한다.
- 블라인드는 산출물 표현(필드 상세, 길이)으로 시스템이 추측될 수 있다. 사람 평가자 수가 적으면 평가자 편향이 크다.
- 비용은 공급자 보고 하한이며 실패 호출의 실제 청구액은 확정하지 못할 수 있다.
