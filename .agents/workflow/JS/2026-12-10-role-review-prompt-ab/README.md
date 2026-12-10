# 역할별 검토 프롬프트 보완안 live replay 비교

- 날짜: 2026-12-10 (Asia/Seoul). 담당: JS.
- 브랜치·worktree: `js/review-verification-target-2026-12-10`(실험 때 이름 `js/role-review-prompt-ab-2026-12-10`), `../kosa-role-review-ab`.
- 목표: 현재 프롬프트(base), 보완 1~3번 적용(p13), 전부 적용(all)의 출력 차이를 실제 모델로 비교한다.
- 완료 조건: 같은 입력으로 3개 arm을 실행하고 지표·사례를 비교한다. 제품 프롬프트·코드는 바꾸지 않는다.

## 보완 내용
- p13: (1) verification_target 선택 기준 절 추가, (2) 역할 간 담당 구분 절 추가, (3) rationale에 `[모순]/[미정]/[추론]` 접두.
- all: p13 + (4) 보안 OWASP 분류 기준(마스킹 누락은 A01/A04, A02는 암호화만), (5) critical 하한, (6) 입력 부족 시 findings 0~2개.
- 7번(native 문체, previous_review reason)은 replay 입력에 해당 경로가 없어 제외했다.
- 변형 파일: `PRJ/scripts/role_review_ab/variants/`. 실행기 `run.py`, 집계 `analyze.py`.

## 실행
- `structured_completion`을 직접 호출했다. DB·서비스·Compose 미사용. `PRJ/.env` OpenAI `gpt-6-luna`, reasoning low.
- 입력: `docs/spec/example-snapshot.json`(160 항목), `frontend/tests/simulation-fixture.json`(정책 포함, 17 항목), `api_spec_cases_realworld.json` cases[0].plan(thin, 15 항목).
- 3 arm × 3 snapshot × 5 역할 × 2회 = 90회, 오류 0. 비용 추정 US$0.145(입력 $0.10/M, 출력 $0.50/M, 캐시 할인 미적용). 상한 US$2.
- 프로세스 한정으로 불완전한 `SOURCE_*` 지식 인덱스 환경변수를 unset 했다(설정 검증 실패 회피). .env는 수정하지 않았다.

## 결과 (arm당 30회)

| 지표 | base | p13 | all |
| --- | ---: | ---: | ---: |
| findings 수 | 34 | 34 | 32 |
| verification_target spec/judgment/runtime | 33/1/0 | 25/9/0 | 26/6/0 |
| spec 지적의 `명세서에 "…" 문장이 있다` 형식 | 0/33 | 25/25 | 26/26 |
| rationale 근거 유형 접두 | 0/34 | 34/34 (미정 30, 모순 4) | 32/32 (미정 29, 모순 3) |
| 다른 역할 간 같은 target 인용 쌍 | 58/94 (62%) | 42/84 (50%) | 30/74 (41%) |
| 제거된 evidence | 15/87 (17%) | 14/89 (16%) | 23/75 (31%) |
| severity | warning 34 | warning 33, suggestion 1 | warning 32 |
| 보안 OWASP 접두 | A01 5, A04 1 | A01 6 | A01 5 |
| 호출당 평균 입력/출력 토큰 | 11,935 / 775 | 12,474 / 795 | 12,594 / 675 |

## 해석
- 1번: base도 verification_target을 채운다(기본값 judgment로 떨어지지 않음). 차이는 분류: base는 승인 주체·권한 결정 같은 사업 결정도 specification으로 표시했다. p13/all은 이를 judgment로 분리했다. specification은 spec_workflow에서 document_only로 자동 검증될 수 있으므로 의미 있는 차이다.
- 1번 부작용: acceptance가 화면 행동 기준에서 "명세서에 문장이 있다"로 바뀌었다. runtime은 세 arm 모두 0이다. "판단 어려우면 specification" 문장 때문일 수 있다.
- 2번: 같은 target 인용 쌍 비율이 62% → 50% → 41%로 줄었다. 다만 p13에서도 기획자·개발자가 "승인할 발주 특정 규칙"을 함께 지적했다. summary의 "역할 확인 필요" 문구는 드물게만 나왔다.
- 3번: 지시는 100% 따랐다. 그러나 약 90%가 [미정]이고 [추론]은 0건이라 정보량이 적다.
- 4·5·6번: 측정 불가 또는 차이 없음. 입력에 개인정보가 없어 base에서도 A02가 나오지 않았다. 모든 arm에서 critical이 0건이다. thin 입력의 findings 수는 1.7/1.4/1.5로 차이가 없다.
- all의 evidence 제거율 증가(simulation 19/35)는 원인을 확인하지 않았다. 회당 2회 표본이라 잡음일 수 있다.

## 한계
- 표본이 작다(역할·snapshot당 2회). fixture 3개뿐이며 실제 페르소나 기획·MES native·source 경로는 포함하지 않았다.
- 품질 판정은 자동 지표와 사례 확인뿐이다. 별도 judge 모델이나 사람 평가는 하지 않았다.

## 인계
- 제품 프롬프트 반영 미진행. 반영 시 새 파일 + `roles.v3` 버전 증가가 필요하다.
- 반영 전 후보 수정: runtime 선택 기준 보강, specification도 행동 기준 1개를 함께 쓰게 하기, 3번 태그는 제외 검토.

## 2차: 1번 수정본 + 2번 (p12, 2026-12-10)
- 변경: verification_target 절을 다시 썼다. 결정 주체 기준으로 judgment, 실행 확인이 남으면 runtime(예시 포함). "애매하면 specification" 문장은 뺐다. 모든 지적에 동작 기준 acceptance를 1개 이상 요구한다. `명세서에` 형식은 선택이다. 3번 태그는 제외했다. 2번 문구는 p13과 같다.
- 실행: p12만 30회 추가, 오류 0, 추정 US$0.048. base/p13/all은 1차 결과를 재사용했다.

| 지표 | base | p13 | p12 |
| --- | ---: | ---: | ---: |
| findings | 34 | 34 | 39 |
| spec / judgment / runtime | 33/1/0 | 25/9/0 | 23/14/2 |
| 동작 기준 acceptance 포함 | 34/34 | 18/34 | 39/39 |
| 다른 역할 같은 target 인용 쌍 | 62% | 50% | 58% |
| 제거된 evidence | 17% | 16% | 16% |

- judgment 14건: 승인 주체, 권한 범위, 반복 저장 시 갱신/추가, 발행 후 처리, 지표 판정 방식. 대부분 사업 결정으로 타당하다. 개발자 역할의 "반복 저장 규칙"은 경계 사례다.
- runtime 2건(QA 경계값·단종 상품 거부)은 사실상 시나리오 문서 추가에 가깝다. runtime 기준은 아직 불안정하다.
- 2번 효과는 재현되지 않았다(같은 문구인데 50% → 58%). 1차 차이는 표본 잡음일 수 있다.
- 결론: 1번 수정본은 동작 기준 회귀 없이 사업 결정을 분리한다. 2번은 근거가 부족하다.

## 3차: 제품 반영 (1번 수정본만)
- 결정: JS 요청으로 1번 수정본만 반영한다. 2·3번과 4~6번은 제외한다.
- 추가: `PRJ/prompts/review.v3.md` (review.v2 + p12의 확인 방법 절, 출력 필드에 verification_target 명시). 역할 파일은 그대로다.
- `role_reviews.py`: 조합 버전 `+roles.v3`. roles.v3만 공통 `review.v3.md`를 쓴다. `+roles.v2`·`+roles.v1` 검토는 공통 `review.v2.md`로 재개·재시도하고 `pinned_version_allowed`가 둘 다 허용한다.
- 테스트: `test_role_reviews.py` 기대 파일·버전 갱신, roles.v2 재개 테스트 2건 추가. `test_native_ui.py` 기대 버전 갱신.
- 문서: PRJ/README.md, rules/backend.md, rules/project.md, docs/spec/README.md, docs/spec/repository-native-ui.md.
- 실험 하네스: `PRJ/scripts/role_review_ab/`(run.py, analyze.py, variants). 원시 결과 `out/`은 커밋하지 않았다.

### 검증 (mock, 격리 Compose `studio-vt-test`, 전용 test-db, 서비스 DB·모델 키 미사용)
- backend 전체: 769 통과 / 4 실패 / 5 skip.
- 실패 4건(test_native_ui 3건, test_attachments 1건)은 main 체크아웃(`studio-vt-main`)에서도 같은 테스트가 실패한다. 기존 실패이며 이번 변경과 무관하다.
- 테스트용 Compose 프로젝트는 `down -v`로 정리했다.
- 미실행: roles.v3 실제 버전 경로로 live 호출. 프롬프트 효과는 2차 replay(p12, 같은 문구)로 확인했다.
