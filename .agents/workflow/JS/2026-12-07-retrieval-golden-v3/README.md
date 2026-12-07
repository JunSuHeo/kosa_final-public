# 코드 검색 평가지표와 골든셋 v3

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 진행 중(500개 작성·전수 판정·측정 완료. 보조 지표, 커밋·PR 남음)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션) — 설계 질의, 조사, 격리 환경 실행, 병합·검증, 문서. 하위 작업자: 케이스 작성 8명(Claude Opus), 평가 스크립트 확장 1명(Claude Sonnet), 교차 판정 8명·코드 리뷰 1명(Codex `gpt-6.2-sol` high, Orca 워커)
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 선행 기록은 [검색 평가 기반](../2026-12-03-knowledge-retrieval/README.md), [성능 지표 조사](../2026-12-07-perf-metrics-scan/README.md)
- 요청·목표: "기획서를 만들 때 코드를 얼마나 잘 가져오는가"를 발표용 평가지표로 만든다.
- 완료 조건: 사전 등록 문서, 케이스 300개 이상의 `golden_v3.json`, 현재 main 기준 측정값(전략 3개, 신뢰구간), JS 표본 검수 오류율, 보조 지표 60회.
- 변경 범위: `PRJ/scripts/knowledge_retrieval/`(골든셋·평가 스크립트), `PRJ/docs/`(사전 등록·결과), 이 기록. 제품 코드는 바꾸지 않는다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md
- `PRJ/scripts/knowledge_retrieval/evaluate.py`, `golden.json`, `PRJ/docs/golden-set-retrieval-eval-2026-12-05.md`
- `PRJ/backend/app/repositories.py`(`MAX_FILES` 360, `take_evidence` 조각 40개·32KB), `config.py`(`source_hybrid_retrieval` 기본 True)

## 합의한 설계 (2026-12-07, JS 결정)

| 항목 | 결정 |
| --- | --- |
| 주 지표 | 근거 묶음 recall: 제품이 기획 모델에 넘기는 근거 안에 정답 파일이 든 비율 |
| 부록 지표 | recall@5, recall@10, MRR, nDCG@10 |
| 보조 지표 | 기획서가 정답 파일을 인용한 비율. 무작위 30개 × 2회(유료) |
| 비교 | keyword / 벡터만 / 하이브리드(제품 기본값). 케이스 단위 부트스트랩 95% 신뢰구간 |
| 케이스 | 300개 이상, 새로 작성. 기존 52개는 보존 |
| 저장소 | MES(`uzini-1412/standard-single-process-mes` `b6cf54b`)를 `mes-fe`·`mes-backend` 두 대상으로 150개씩. 그리팅은 코드 파일 7개라 제외하고 realworld·mall-tiny 40개씩으로 대체 |
| 정답 | 파일 단위. 제품이 실제 분석한 파일 안에서만 |
| 작성 | AI가 코드 읽기 → 정답 + 파일별 근거 한 줄 → 요청 문장. 작성 중 검색 결과를 보지 않는다 |
| 교차 판정 | 다른 회사 모델(Codex)이 정답 재판정. 불일치는 JS 검수 표본에 우선 |
| 배분 | 그래프 필요 60%. 정답 수 1개 20% / 2~4개 60% / 5개 이상 20%. 요청 유형 4종 |
| 중복 제한 | 같은 정답 묶음 최대 2개, 한 파일이 정답에 드는 비율 10% 이하 |
| 누출 방지 | 요청 문장에 파일·클래스·함수 이름 금지, 자동 검사 |
| 사람 검수 | JS 무작위 30개, 오류율 보고. 10% 초과면 규칙을 고쳐 재작성 |
| 사전 등록 | 측정 전 문서로 고정. 불리한 결과도 그대로 보고 |

## 실측: MES 분석 범위 (모델 호출 없음)

환경: 격리 pgvector(Compose 프로젝트 `studio-golden-v3`, 127.0.0.1:54391, tmpfs), Graphify 0.9.124(scratch venv), 로컬 Ollama `embeddinggemma`. 제품 분석 함수를 그대로 호출했다. 서비스 DB는 쓰지 않았다.

| 분석 경로 | 분석된 파일 | 상한으로 빠진 파일 | 내용 |
| --- | --- | --- | --- |
| 지정 없음 | 357 | 575 | `mes_fe` 217, `mes_op` 62, `mes_tab` 47, `mes_dashboard` 25, `mes_backend` 2(Java 0개) |
| `mes_fe` | 360 | 575 | 미확인(파일별 분포는 아직 세지 않음) |
| `mes_backend` | 359 | 575 | Java 290개 포함 |

- 경로를 지정하지 않으면 백엔드 Java는 하나도 분석되지 않는다. 화면에서 백엔드로 이어지는 케이스는 이 조건에서 만들 수 없다.
- 실제 제품에 등록된 MES의 분석 경로 설정은 확인하지 않았다(서비스 DB 미조회).

## 진행 (2026-12-07 저녁)

- 사전 등록 문서를 측정 전에 썼다: `PRJ/docs/retrieval-golden-v3-preregistration.md`. 측정 전에 한 줄을 더했다(`vector` 근거 묶음의 정의).
- 케이스 380개를 작성자 8명이 나눠 썼다. 병합 검사(분석 목록 포함 여부, 규칙 파일, 영문 식별자, 배분, 중복 제한, 근거 키)에서 위반 0건이었다.
- `evaluate.py`에 `--golden`, 근거 묶음 recall, nDCG@10, 묶음 파일 수, `vector`·`hybrid_tests_nograph` 전략, 짝지은 부트스트랩 비교를 더했다. 메인 세션이 고친 것: `--golden` 상대 경로(스크립트가 작업 폴더를 바꾸므로 절대 경로로 변환), `bundle_files` 필드와 그에 따른 테스트, `golden_v3.json` 형태 테스트.
- 측정 3회(같은 골든셋 2회, Codex 수정안 반영본 1회). 유료 호출 0.
- 결과: `PRJ/docs/retrieval-golden-v3-results-2026-12-07.md`. MES 300개 근거 묶음 recall은 제품 기본값 0.712, 키워드 0.551, 벡터만 0.705, 그래프 뺀 것 0.637.
- 교차 판정 동의율 78.7%(299/380). 수정안을 반영해도 결론은 같다.
- 코드 리뷰(Codex `gpt-6.2-sol` high) 지적 2건. (1) `vector`의 걸러내기가 근거 예산 적용 뒤에 일어난다: 걸러내지 않은 변형으로 재측정해 380개 모두 같은 값임을 확인했고 코드는 그대로 뒀다. (2) `all` 범위가 사전 등록 밖 합산이다: 결과 문서는 이 값을 쓰지 않으며 문서에 그 사실을 적었다.
- 실패·우회: Codex 중계 에이전트가 판정 JSON을 파일로 저장하지 않았다. 메인 세션이 각 워커 터미널에 저장을 요청해 8개 모두 받았다.

## 진행 (2026-12-07 밤, 500개 확장·전수 판정)

- JS 요청: 500개로 늘리고, Codex가 1차 판정한 뒤 Claude가 JS 판정을 전부 넣는다(표본이 아니라 전체).
- 새 케이스 120개(`mes-fe`·`mes-backend` 각 60개)를 작성자 4명(Claude Opus)이 썼다. 보강 규칙: 전제 확인, 대상 범위 안 완결, 근거의 "추가" 금지. 병합 검사 위반 0건.
- Codex 1차 판정 500개(기존 380개 판정 재사용 + 새 120개). Claude 최종 판정 500개(Opus 하위 작업자 12명). JS가 직접 동의한 표본 30개는 그 판정을 썼다. Claude 전수 판정과 표본 판정은 30개 중 25개가 같았다(다른 5개: be-b-29, rw-15, fe-b-13, be-c-23, fe-a-47).
- 결과: 맞음 412, 틀림 88(17.6%). 처음 380개에서 20.0%, 새 120개에서 10.0%. 사전 등록 기준(10%) 초과라 전수로 정답을 고친 `golden_v3_reviewed.json`(476개)을 만들었다.
- 측정: 작성본 500개와 고친 정답 476개 모두 오류 0. 고친 정답의 MES 399개 근거 묶음 recall은 제품 기본값 0.724, 키워드 0.565, 벡터만 0.720, 그래프 뺀 것 0.656. 결론은 380개 때와 같다.
- 판정 전문: [js-review-full.md](js-review-full.md). 로그: [Claude 판정](logs/claude-verdicts-2026-12-07.json), [Codex 판정](logs/codex-cross-judge-2026-12-07.json).

## 변경 파일

- `PRJ/scripts/knowledge_retrieval/golden_v3.json`·`golden_v3_reviewed.json`(새 파일), `evaluate.py`
- `PRJ/scripts/tests/test_knowledge_retrieval.py`
- `PRJ/docs/retrieval-golden-v3-preregistration.md`, `retrieval-golden-v3-results-2026-12-07.md`(새 파일)
- `PRJ/rules/backend.md`(평가 스크립트 설명 한 줄)
- 이 기록, `js-review-sample.md`, `logs/`

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 82 passed | 순수 단위 테스트(mock) |
| PRJ/backend | `evaluate.py`로 `golden_v3.json`(500)·`golden_v3_reviewed.json`(476) 측정 | 종료 코드 0, 케이스 오류 0, 분석 밖 정답 0 | 실제 실행, 유료 호출 0 |
| PRJ/backend | `evaluate.py --golden golden_v3.json --strategies keyword,vector,hybrid_tests,hybrid_tests_nograph` 2회 | 종료 코드 0, 케이스 오류 0, 두 번 값 동일 | 실제 실행. 격리 pgvector·Graphify·로컬 Ollama. 유료 호출 0 |
| PRJ/backend | 같은 명령, 기존 `golden.json` 52개 | 종료 코드 0, 오류 0 | 실제 실행(하위 작업자 보고) |
| PRJ/backend | `vector` 걸러내기 없는 변형(scratch 스크립트)으로 재측정 | 380개 모두 근거 묶음 recall 동일 | 실제 실행. 스크립트는 저장소 밖 |
| 저장소 밖 | Codex 교차 판정 380개 | 8개 파일 모두 회수 | 실제 모델 호출(Codex 구독) |
| PRJ/ | 보조 지표(기획서 인용 recall) | 미실행 | 유료, 12-09 예정 |
| PRJ/ | 백엔드 전체 테스트·E2E | 미실행 | 제품 코드 무변경 |

## 결과·인계

- JS 표본 검수 완료(2026-12-07): Claude가 판정 초안을 쓰고 JS가 30개 모두 동의. 틀림 7개, 추정 오류율 약 7.4%로 기준(10%) 아래. 상세는 결과 문서.
- 남은 작업: (1) 보조 지표 30개 × 2회(유료). (2) 커밋·push·PR은 JS 요청 시. (3) 실제 제품에 등록된 MES의 분석 경로 확인.
- 발견: 경로 미지정이면 MES 백엔드 Java가 0개 분석된다. MES에서는 키워드 투표가 손해를 주고 그래프가 그만큼을 메운다. 키워드 투표를 줄인 조합은 재지 않았다.
- 정제한 로그: [측정 요약](logs/result-2026-12-07.json), [교차 판정](logs/codex-cross-judge-2026-12-07.json)
