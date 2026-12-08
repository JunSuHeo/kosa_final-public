# 놓친 정답 원인 확정과 LLM 선택 융합 규칙 조정

- 날짜: 2026-12-08 (Asia/Seoul)
- 상태: 완료(측정·기록). 제품 반영 없음. 브랜치 `feat/retrieval-miss-fusion` 로컬 커밋까지, push·PR 없음
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) — 평가 스크립트 변경·측정·기록. 사전 조사(아래 research/)는 이전 세션의 읽기 전용 분석
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: JS 요청 "1번 2번 진행". (1) 평가가 근거 묶음 전체 순서와 검색기별 전체 순위, 묶음 precision·파일 수를 남기게 하고, 저장된 `gpt-6-luna` 선택으로 `hybrid_tests`·`llm_vote_w2`를 재현한 뒤 놓친 정답 105개를 원인별로 확정 분류한다. (2) 융합 규칙 후보를 사전 등록하고 무료 시뮬레이션으로 고르기용/확인용 판정을 한다.
- 완료 조건: 이전 값(확인용 MES 0.947, 전체 `hybrid_tests` 0.763) 재현, 105개 전부 분류, 사전 등록 → 측정 → 결과 문서, `uv run pytest ../scripts/tests -q` 통과와 새 테스트, 격리 DB 내림
- 변경 범위: `PRJ/scripts/knowledge_retrieval/`(평가 전용), `PRJ/scripts/tests/`, `PRJ/docs/`, `PRJ/rules/backend.md`, 이 기록. 제품 코드(`PRJ/backend/app`)는 바꾸지 않았다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md, .agents/workflow/README.md
- [사전 조사 보고서](<research/코드 근거 검색 추가 개선.md>), [놓친 파일 분석](<research/코드 근거 검색 추가 개선/local_failures.md>) 외 같은 폴더의 조사 노트(루트 `reports/`·`research_notes/`에서 옮김. 상대 링크만 새 위치에 맞게 고쳤다. 본문의 `/private/tmp/.../382839867221/...` 경로 자료는 `.research/retrieval-gv3/`에 같은 이름으로 옮겨져 있다)
- 이전 실행: [골든셋 v3](../2026-12-07-retrieval-golden-v3/README.md), [설정 실험과 LLM 비교](../2026-12-07-retrieval-tuning-llm-compare/README.md), `.research/retrieval-gv3/out/gptmanifest.log`
- 소스: `PRJ/backend/app/repositories.py`(`fuse`, `hybrid_evidence`, `take_evidence`, `planning_context`), `source_knowledge.py`(`expand`), `PRJ/scripts/knowledge_retrieval/evaluate.py`, `tune_report.py`

## 계획

1. `evaluate.py`에 precision·묶음 전체·검색기 순위 저장 → 순수 테스트
2. 격리 pgvector로 `hybrid_tests,llm_vote_w2` 재측정 → 이전 결과와 케이스별 비교
3. `miss_report.py`로 105개 분류
4. 사전 등록 문서 작성·커밋 → 후보 14개 측정 → `tune_report.py --prefix fuse_ --default llm_vote_w2`
5. 결과 문서·기록, 격리 DB 내림

## 판단·진행 요약

- 검색기 순위는 제품 코드를 바꾸지 않고 평가가 `repositories.fuse`를 감싸 마지막 융합 호출의 입력(keyword, vector, graph, LLM 선택 순)을 남기게 했다. `hybrid_evidence`는 그래프 확장 전후로 두 번 합치므로 마지막 호출이 최종 순위다.
- 후보는 `evaluate.py` `FUSION`이 호출 동안만 융합 함수·그래프 확장을 바꿔 끼운다. 기본 설정의 `fusion()`이 `llm_vote_w2`와 같은 결과를 내는지 테스트로 확인했다.
- `keep`(자리 보장)은 규칙 파일·목록 밖 경로가 자리를 차지하지 않도록 코드 파일만 센다(측정 전 테스트에서 발견해 고침).
- 기존 테스트 `test_llm_vote_through_the_product_path_matches_the_fuse_simulation`은 이 체크아웃의 `PRJ/.env`(로컬 서비스 설정, 내용은 열지 않고 키 이름만 확인)를 `Settings`가 읽어 main에서도 실패했다. 공통 fixture가 `evaluate.py`처럼 작업 폴더를 옮기고 설정 캐시를 비우게 해 환경과 무관하게 만들었다.
- 고르기 규칙(사전 등록)은 후보 중 최고를 고르므로, 고르기용에서 기본값보다 낮은 `fuse_nb0.5`가 선택됐다. 확인용 판정에서 불충족.
- 대안·남은 질문: 파일 내용을 보는 재정렬(유료), 정답이 많은 케이스의 예산 조정, LLM 선택 반복 호출 변동 측정은 이번 범위 밖.

## 결과

- 재현: 476개 모두 이전 제품 경로 재측정과 recall·상위 10·묶음 파일 수가 같다. 확인용 MES `llm_vote_w2` 0.947, 전체 `hybrid_tests` 0.763(확인용 MES는 0.762).
- 놓친 105개(72케이스): LLM 선택이 잘림 13, `hybrid_tests` 묶음에서 밀림 28, 투표는 받았으나 짐 42(그래프만 26), 순위 21위 이하 21, 후보 없음 1. 이전 잠정 분류의 "후보 없음 44"는 그래프 순위 미저장 때문이었다.
- 후보 14개: 고르기용 MES에서 기본값(0.9352)을 넘은 후보 없음. 선택된 `fuse_nb0.5`는 확인용 MES +0.2%p(−0.3%p ~ +0.7%p) → **반영 조건 불충족**. precision은 +0.14%p(−0.03%p ~ +0.32%p).
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-miss-fusion-results-2026-12-08.md), [사전 등록](../../../../PRJ/docs/retrieval-miss-fusion-preregistration.md)

## 변경 파일

- `PRJ/scripts/knowledge_retrieval/evaluate.py`: `precision@bundle`·`bundle_files` 요약, 점수의 `bundle`, 케이스의 `retrievers`, `recording`, `fusion`·`FUSION` 후보 14개
- `PRJ/scripts/knowledge_retrieval/tune_report.py`: `check_precision`, `mes_means`
- `PRJ/scripts/knowledge_retrieval/miss_report.py`(새 파일): 놓친 정답 원인 분류
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 공통 fixture, 새 테스트 5개, 지표 키 확인 갱신
- `PRJ/docs/retrieval-miss-fusion-preregistration.md`, `retrieval-miss-fusion-results-2026-12-08.md`(새 파일)
- `PRJ/rules/backend.md`: 평가 스크립트 안내 한 줄
- 이 기록, `research/`(옮긴 조사), `logs/`

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 통과(94 passed) | 순수 단위 테스트(mock, DB·Graphify·임베딩 없음) |
| PRJ/backend | `KNOWLEDGE_EVAL_LLM_PICKS=.research/retrieval-gv3/gptm-picks-by-request.json evaluate.py --golden golden_v3_reviewed.json --strategies hybrid_tests,llm_vote_w2` | 종료 코드 0, 케이스 오류 0, 약 3분 | 실제 실행. 격리 pgvector `studio-miss-fusion` 127.0.0.1:54397(tmpfs), Graphify 0.9.124 scratch venv, Ollama `embeddinggemma`. 유료 호출 0 |
| scratch | 새 결과와 `.research/retrieval-gv3/out/gptmanifest/result-2026-12-07T235836+0000.json` 케이스별 비교 | recall·상위 10·묶음 파일 수 차이 0 | 실제 실행 |
| PRJ/backend | `miss_report.py` | 105개 / 72케이스 분류 | 실제 실행 |
| PRJ/backend | 같은 `evaluate.py`에 `hybrid_tests,llm_vote_w2` + `fuse_*` 14개 | 종료 코드 0, 케이스 오류 0, 약 13분. 기준 두 전략의 묶음이 첫 실행과 케이스마다 같음 | 실제 실행, 유료 호출 0 |
| PRJ/backend | `tune_report.py --prefix fuse_ --default llm_vote_w2` | `fuse_nb0.5` 선택, `adopt: false` | 실제 실행 |
| PRJ/scripts/knowledge_retrieval | `docker compose -p studio-miss-fusion down -v` | 컨테이너·네트워크 제거 확인 | 서비스 컨테이너(`planning-studio-*`)·서비스 DB는 건드리지 않음 |
| PRJ | 백엔드 전체 테스트(`docker compose ... --profile test`) | 미실행 | 제품 코드 변경 없음 |

## 결과·인계

- 완료 내용: 측정 보강·재현·원인 확정 분류·융합 규칙 사전 등록과 판정. 제품 변경 없음(반영 조건 불충족, 발표 동결).
- 큰 결과 파일(gitignore): `.research/retrieval-gv3/out/missfusion-base/`(27MB), `out/missfusion-candidates/`(221MB), `out/missfusion-report.json`, `out/missfusion-base-misses.json`, 실행 로그 `out/missfusion-*.log`
- 정제한 로그: [후보 보고](logs/fusion-report-2026-12-08.json), [놓친 정답 목록](logs/misses-2026-12-08.json)(경로·원인·검색기 순위만, 코드 원문 없음)
- 남은 작업: 융합 규칙으로는 개선 여지가 작다. 다음 후보는 파일 내용을 보는 재정렬(유료, JS 승인 필요)이나 정답이 많은 케이스의 묶음 예산 조정이다. 분석 상한 밖 커버리지 손실은 별도 과제로 남는다(조사 보고서 3절).
