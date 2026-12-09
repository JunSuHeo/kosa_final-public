# 초안 생성과 모의 테스트

## 사용 흐름

업무와 화면에서 원하는 변화가 명확하면 첫 대화에서 **짧은 업무 초안**을 제공한다. 상세 기획에 필요한 결정이 남으면 한 번에 답할 수 있는 항목을 모아 묻는다. 선택지와 직접 입력을 제공한다. 일부만 답하면 남은 필수 결정과 답변으로 새로 드러난 필수 결정만 다시 확인한다. 질문 횟수에 제한은 없다.

필수 결정이 끝나면 **상세 기획 만들기**로 기획 내용, 기능 상세, 업무흐름, 화면시안을 함께 만든다. 서버가 누락을 발견하면 추가 답변을 받은 뒤 같은 생성을 재개한다. 질문은 변경 대상, 화면에서 할 일, 바꿀 화면 구성에 집중한다. 데이터 출처, 내부 로직, 개발 방식은 사내 인계에서 구체화한다.

화면 시안 카드의 기본 화면은 **변경 후**다. **원본**을 누르면 기존 화면의 무변경 원본 또는 신규 화면의 파생 기준 화면을 확인할 수 있다. 원본 화면은 격리된 UI에서 표시한다. 새 입력란은 기존 화면에 연결해 변경 후에만 표시한다. 입력란의 값 처리와 시스템 연동은 개발 단계에서 구현한다.

초안 이후에는 **AI 수정 요청**으로 바꿀 내용을 직접 제출한다. **이 동작 수정 요청**에서도 의견을 적어 화면 ID와 관찰한 안내를 포함한 수정안을 요청할 수 있다. 두 경로 모두 횟수 제한 없이 요청할 수 있다. AI는 추가 질문 없이 요청한 변경의 수정안을 만들며, 적용 여부는 사용자가 결정한다. 모의 입력과 가상 데이터 변경은 서버나 브라우저 저장소에 저장하지 않으며 새로고침·계정/기획/초안/버전 전환 시 초기화한다.

## 서버 계약

- 새 업무대화는 `business.v9`을 고정하고 `partial.discussion.questions`에 필수 질문을 제공한다. 원본 UI 준비가 필요하면 `partial.discussion.source_blocker`를 제공한다.
- 첫 상세 초안은 `business.v10`과 `partial.pipeline_version=planning.v1`(PDF가 있으면 `planning.v2`)을 고정한다. 산출물 생성 전에 `readiness` 단계에서 필수 질문과 고정 원본 기준을 확인한다. 질문 대기는 기존 `awaiting_answers`와 answers API를 사용한다. 해당 회차의 질문 중 결정된 답변 하나 이상을 제출하면 같은 작업에서 확인을 재개한다. 이전 버전의 질문 규칙은 기존 계약을 따른다.
- `partial.history_cutoff`까지의 메시지를 ID 순서로 구간 처리한다. 메시지 ID·정확한 짧은 원문을 검증하고, 과거 정책을 누락한 출력은 실패 처리한다. 출처 규칙(확정 정책은 근거가 있어야 하고 출처에 맞는 종류여야 함, 추정은 확정 불가)은 모델 출력 그대로 먼저 검사해 어기면 실패한다. 그 뒤 제공되지 않은 사용자 메시지·코드 근거 ID(`unknown_evidence`)나 원문에 없거나 공백뿐인 인용(`quote_mismatch`)은 job을 실패시키지 않고 그 근거만 제거하며, 근거가 모두 빠진 확정 정책은 `unresolved`/`inference`(확인 필요)로 낮춘다. 낮춘 정책의 대체(`replaces`)는 무효로 하고, 대체된 정책은 모델에 준 이전 상태로 되돌린다. 검사·정리는 체크포인트를 저장하기 전에 하므로 제거한 인용문은 job에 저장되지 않으며, 제거·강등·대체 취소는 job `partial.policy_evidence_removed`에 단계별로 ID·이유만 남긴다(`planning.validate_evidence`, `planning_pipeline.call`의 `check`). 확정 사용자 정책에는 사용자 메시지, 코드 동작에는 코드 근거가 필요하다.
- 정책 상태는 confirmed/unresolved/excluded/superseded, 출처는 user/existing_code/inference다. 추론만으로 확정할 수 없다. 명시적 번복은 기존 ID를 보존한 채 대체한다.
- 기존 `business.v3/v6` 작업의 중요한 질문은 `partial.question_round`와 회차가 붙은 question key를 사용한다. 기존 answers API에 `question_round`를 전달한다. 답변 key·기준 버전·회차를 검증하며, 같은 회차/답변은 멱등이고 다른 답변은 409다.
- 답변 후 정책 검사뿐 아니라 이후 생성·보정·의미 검토의 공통 입력에도 전체 `partial.decisions`를 전달한다. 각 회차의 질문·답변·근거 message_id를 유지하므로 고정 history 이후의 결정도 검토할 수 있다.
- 완료한 구간·생성·검토·보정은 partial에 저장한다. 질문은 worker를 점유하지 않는다. 외부 호출은 저장 직전 중단되면 반복될 수 있다. 새 비용·시간 제한 없이 단계별 usage·소요 시간을 기록하며 비용은 공급자가 보고하는 범위에서만 확인할 수 있다.
- 구조 오류와 의미 검토의 blocking을 모아 최대 한 번 보정하고 재검증한다. 새 첫 초안의 필수 질문은 산출물 생성 전 `readiness`에서 처리한다. 후속 정책·의미 검토의 충돌은 기존 보정 흐름으로 전달한다. 남은 blocking은 승인 불가다. 의미 검토 결과는 candidate 해시에 묶고 승인 시 확인한다. 검토 실패는 mock으로 대체하지 않는다. 의미 검토는 구현 근거 묶음을 보지 않으므로 근거 ID·기존 대상·모의 ID 참조 연결은 서버 검증(`source_review`·`planning`)에 맡기고 업무 의미만 판단한다.
- 초안 이후의 명시적 수정은 `revision.v1`(PDF가 있으면 새 `revision.v2`)의 `revise` 한 단계로 실행한다. 서버는 구조와 바뀐 정책의 근거를 검사하고, 기존 의미 검토 중 대상이 바뀌지 않은 항목은 유지한다. 자동 보정과 추가 질문은 실행하지 않는다. 직접 편집은 기존처럼 정책 자체를 바꾸지 못하며, 남은 연결 오류와 의미 검토 차단 항목은 승인을 막는다.

## Snapshot 확장과 모의 실행

선택 필드 `planning`에 정책·추적 관계·gaps·BDD scenarios·simulation을 담는다. 정의가 없는 과거 snapshot은 기존 미리보기로 열린다. 규약은 [snapshot schema](spec/snapshot.schema.json), 실행 예시는 [합성 발주 시안](../frontend/tests/simulation-fixture.json)이다.

simulation은 평면 scalar fields, 입력 블록 연결, 표와 초기 행, 버튼 동작으로 구성한다. 표 행 선택 시 해당 필드 값을 현재 상태에 복사한다. create는 현재 필드로 행을 추가하고, update는 지정한 key field로 선택한 행을 찾아 값을 바꾼다. assignments는 고정 값 대입이다. navigate/message와 실행 후 화면 이동도 지원한다.

시안의 날짜 입력 블록은 `presentation.control=date`로 표시하고 연결된 모의 필드는 날짜 값을 `text`로 보관한다. 이 표현 차이는 초안 검토나 승인을 차단하지 않는다. 날짜 형식, 필수 여부와 허용 범위는 합의한 업무 기준에 따라 기획·기능 명세와 검수 조건에서 정의한다. 시안 입력 동작과 실제 저장·재조회 검증은 구분한다.

조건은 eq/ne/lt/lte/gt/gte/in/exists와 all/any 조합만 허용한다. 빈 all은 참, 빈 any는 거짓이다. 등록·수정 시 현재 화면의 연결된 입력에 필수값·숫자 범위를 검사하고 guards의 조건을 확인한다. 임의 수식·스크립트·외부 호출은 지원하지 않는다.

서버는 정책/기능/화면/블록/필드/표 참조, 중복 ID, 값·열 형식과 시나리오 연결을 검사한다. 실행 가능한 동작에는 확정 정책 연결이 필요하다. 공유 조회에는 정책 원문 근거를 제거한 명세와 합성 데이터만 추가한다. 내부 job·대화·검토 결과는 공유하지 않는다. 승인 revision의 JSON export는 전체 정의, Markdown은 정책·확인 필요·검수 시나리오를 포함한다.

## 검증

- `make test`: 분리된 PostgreSQL의 서버 회귀 테스트.
- `make e2e`: 분리된 인증·DB·API·worker·웹의 브라우저 회귀 테스트. 모의 테스트 시나리오 포함.
- `(cd PRJ/frontend && npm ci && npm run build)`
- `node --experimental-strip-types PRJ/frontend/tests/simulation.test.ts`: Node22 이상에서 모의 실행기 검사.
- `(cd PRJ/backend && APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py)`

mock은 합성 fixture다. live의 정책 추출·누락 탐지·시안 일치 품질은 별도 평가가 필요하며 위 명령으로 증명되지 않는다. 실제 운영 DB·설정·서비스를 변경하지 않고 격리된 환경에서 검증한다.

### 실제 모델 평가

`scripts/evaluate_planning_live.py`는 합성 저장소 `business-live-fixture`가 읽기 전용으로 연결된 별도 스택을 대상으로 한다. 현재 평가 계약은 mock API 인증·live OpenAI `gpt-6.1-sol`이며, 실행 전에 현재 서비스 API·worker와 공급자·모델 일치를 확인한다. 모델을 자동 변경하지 않는다. Docker CLI가 필요하며, `--isolated-api-container`의 `kosa-planning-live-` 접두어, 실제 loopback 포트 연결, 컨테이너 DB의 `db/studio_live_eval`을 검증한다. 기존 서비스 포트·DB를 지정하지 않는다.

```sh
python3 PRJ/scripts/evaluate_planning_live.py \
  --base-url http://127.0.0.1:<격리-API-포트> \
  --isolated-api-container kosa-planning-live-<실행명>-api-1 \
  --output PRJ/.research/<실행명>/results
python3 PRJ/scripts/summarize_planning_live.py PRJ/.research/<실행명>/results/report.json
node --experimental-strip-types PRJ/scripts/check_live_scenarios.mjs PRJ/.research/<실행명>/results
```

발주·마감·충돌 사례를 각 2회 실행하고 긴 이력 사례를 추가한다. 긴 이력은 평가 전용 `studio_live_eval` DB에 합성 assistant 메시지 35개를 적재해 최근 이력 밖의 사용자 합의 보존을 확인한다. 원시 결과·정책·질문 회차·usage는 Git 제외 경로에 저장한다. 실패 후 자동 재시도나 승인은 하지 않으며, 추가 질문을 확정할 근거가 없으면 해당 사례를 대기/실패로 기록한다. 관찰용 polling은 job을 취소하지 않는다. 관찰 중단 뒤 `--resume`은 저장된 결과와 job을 재사용하며 실패 사례를 다시 호출하지 않는다. 기본은 순차 실행이고 `--concurrency 3`을 사용할 때는 격리 worker도 3개로 구성하고 보고서에 병렬 실행 조건을 명시한다. 비용은 완료/실패 호출을 합산하고 사례 시간은 DB의 최초 job 생성부터 마지막 갱신까지 계산한다.

시나리오 실행기는 실제 UI와 같은 제한된 실행기로 조작 가능성과 모델이 정의한 기대 결과의 일치를 확인한다. 독립적인 업무 품질 검토와 실제 브라우저 조작을 대체하지 않는다. 브라우저 검증에는 별도 테스트 인증을 사용하며 생성 산출물을 fixture로 대체하지 않는다.

비용 집계는 입력·출력·캐시 읽기·30분/12시간 캐시 쓰기를 구분한다. 공식 단가 기반 추정치와 공급자 청구액은 다르다. 단가 확인일과 원문 링크를 실행 보고에 남기고 단가 변경 시 집계식을 갱신한다. usage가 없는 실패는 0원이 아닌 미확인으로 기록한다.

2026-12-02~03의 [실제 모델 평가 결과](planning-live-validation.md)는 mock 회귀와 별도다. `--resume`은 해당 격리 DB와 job이 남아 있을 때 사용한다. 격리 자원을 정리한 뒤에는 새 실행명·출력 경로로 시작한다.

저장소 기반 시안은 [업무 UI 배치](repository-ui-wireframes.md)를 지원한다. 시안 안에서 조작할 수 있고 기존 정책·행위 정의와 이전 시안을 유지한다.

## 초안 검토 목록

기획자는 내용 확인에서 항목마다 확인하거나 답을 입력하고 모아서 반영할 수 있다. 검토 답 일괄 반영은 일반 AI 수정 요청과 별도로 제공한다.

simulation.fixture_controls는 선택적인 모의 검수 전용 표·버튼 목록이다. 각 항목은 screen_id, id, type(table/button), label, columns를 가진다. 실제 화면에 추가하지 않는다. update는 key_field_id로 같은 행을 찾아 현재 입력값을 저장하며, select로 그 행을 다시 불러온 후 expected_tables와 기대 필드를 비교한다.
