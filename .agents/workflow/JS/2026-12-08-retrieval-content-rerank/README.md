# 파일 내용 재정렬 측정

- 날짜: 2026-12-08 (Asia/Seoul)
- 상태: 완료(측정·기록·제품 반영). 2026-12-08 JS 결정으로 `rerank_fill`을 제품에 반영(아래 "제품 반영"). 브랜치 `feat/retrieval-content-rerank` 로컬 커밋까지, push·PR은 메인 세션
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) — 평가 스크립트 추가·유료 측정·기록
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: JS 요청 "파일 내용 보고 재정렬하는 것도 측정해줘". 현재 기본값(`llm_vote_w2`) 융합 상위 30개 후보를 경로 + 파일 골격으로 `gpt-6-luna`에 보여 주고 listwise로 다시 순위를 매기게 해, 같은 근거 예산에서 recall·precision이 오르는지 잰다.
- 완료 조건: 사전 등록 커밋 → 재정렬 호출·저장 → 격리 DB에서 제품 경로로 측정 → 고르기용/확인용 판정, 내용 효과·실행 간 변동 진단 → 결과 문서·기록, `uv run pytest ../scripts/tests -q` 통과, 격리 DB 내림
- 변경 범위: `PRJ/scripts/knowledge_retrieval/`(평가 전용), `PRJ/scripts/tests/`, `PRJ/docs/`, `PRJ/rules/backend.md`, 이 기록. 제품 코드(`PRJ/backend/app`)는 바꾸지 않는다.
- 비용: 유료 호출(OpenAI `gpt-6-luna`). 2026-12-07 JS의 지표 평가 유료 호출 승인(상한 없음)과 이번 명시 요청. 예상 948회. 공개 저장소 파일 골격이 OpenAI로 전송된다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md, .agents/workflow/README.md
- 직전 기록 [놓친 정답 원인 확정과 융합 규칙 조정](../2026-12-08-retrieval-miss-fusion/README.md), [결과 문서](../../../../PRJ/docs/retrieval-miss-fusion-results-2026-12-08.md), 조사 보고서 `research/코드 근거 검색 추가 개선/repo_localization.md`·`query_rerank.md`(SweRank·SWE-Fixer 골격·CodeMonkeys 계열 재정렬 근거)
- 소스: `PRJ/backend/app/repositories.py`(`fuse`, `hybrid_evidence`, `take_evidence`), `PRJ/scripts/knowledge_retrieval/evaluate.py`, `llm_file_pick.py`, `tune_report.py`

## 계획

1. `content_rerank.py`(후보·골격·호출·저장·내보내기·비교)와 `evaluate.py` `RERANK` 전략 → 순수 테스트
2. 재정렬 상한 무료 계산, 저장 순서 그대로의 재정렬로 제품 경로 재현 확인 → 사전 등록 커밋
3. 유료 호출(내용 476, 경로만 확인용 236, 반복 확인용 236) → 사용량 기록
4. 격리 pgvector로 `evaluate.py` 두 번(전체: 반영 후보, 확인용: 진단) → `tune_report.py --prefix rerank_`, `content_rerank.py compare`
5. 결과 문서·기록, 격리 DB 내림

## 판단·진행 요약

- 후보는 저장된 `llm_vote_w2` 결과의 마지막 융합 입력을 제품 `fuse`로 다시 합쳐 만들고(무료), 평가 때 실제 융합에서 다시 계산한 후보와 같은지 케이스마다 확인한다. 저장 순서를 그대로 돌려주는 재정렬로 476개 모두 불일치 0, 묶음이 기본값과 같음을 호출 전에 확인했다.
- 경로만 재정렬과 반복 호출은 비용을 줄이려고 확인용 236개에만 했다(사전 등록). N = 40은 상한만 계산했다.
- 키는 `llm_file_pick.py`처럼 `OPENAI_API_KEY` 환경변수로 넘겼다. 값은 서비스 `PRJ/.env`에서 그 한 줄만 읽어 명령 환경에 넣었고 출력·기록하지 않았다.
- 호출은 재시도 없이 948회 모두 성공했다. 반복 호출은 같은 프롬프트라 공급자 캐시가 입력 대부분을 처리했다.
- 대안·남은 질문: 제품 반영 시 지연(+약 5초), 결과 캐시, 외부 전송 범위 확인 문구가 필요하다. 다른 골격 규칙·N·더 싼 모델, 파일 선택과 재정렬을 한 호출로 합치는 방안은 재지 않았다.

## 결과

- 재정렬 상한(후보 30개 안 정답 비율): 확인용 MES 0.976(현재 0.947), N = 40은 0.985.
- 선택: `rerank_fill`(고르기용 MES 0.9707, 기본값 0.9352). 확인용 MES recall 0.947 → **0.971, +2.5%p (+1.2%p ~ +4.0%p)** → **반영 조건 충족**. mes-backend +4.2%p, mes-fe +0.7%p, realworld +2.5%p, mall-tiny +2.9%p(구간 모두 0 아래 아님). precision 0.180 → 0.185(+0.5%p, +0.1%p ~ +0.9%p).
- `rerank_vote_w2`·`rerank_vote_w4`: 확인용 MES 0.955·0.959.
- 내용 효과: 경로만 재정렬은 기본값 −0.8%p(−2.2%p ~ +0.6%p), 내용 − 경로만 +3.2%p(+1.5%p ~ +5.2%p).
- 실행 간 변동: 1회차 − 2회차 −0.04%p(−0.9%p ~ +0.8%p), recall이 달라진 MES 케이스 4/196, 묶음 코드 파일 Jaccard 0.84.
- 호출 948회(내용 476, 경로만 236, 반복 236), 실패 0, 입력 4,658,034·출력 703,888(추론 226,076) 토큰, 금액 미확인. 내용 재정렬 지연 평균 4.78초(중앙값 4.78, 90번째 5.61).
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-content-rerank-results-2026-12-08.md), [사전 등록](../../../../PRJ/docs/retrieval-content-rerank-preregistration.md), [정제한 수치](logs/content-rerank-report-2026-12-08.json)(코드 원문 없음)

## 변경 파일

- `PRJ/scripts/knowledge_retrieval/content_rerank.py`(새 파일): 상한 계산, 후보·골격, 재정렬 호출·저장, 내보내기, 사용량, 짝 비교
- `PRJ/scripts/knowledge_retrieval/evaluate.py`: `rerank`·`RERANK` 전략 5개
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 새 테스트 4개(골격, 후보·파싱·전체 순서, 호출 기록 재사용·실패·내보내기, 제품 경로 전략)
- `PRJ/docs/retrieval-content-rerank-preregistration.md`, `retrieval-content-rerank-results-2026-12-08.md`(새 파일)
- `PRJ/rules/backend.md`: 평가 스크립트 안내 한 줄
- 이 기록, `logs/`, `.agents/workflow/JS/README.md` 링크

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 통과(98 passed) | 순수 단위 테스트(mock, DB·모델 호출 없음) |
| PRJ/backend | `content_rerank.py ceiling` | 상한 표 | 실제 실행, 저장 결과로 계산, 유료 호출 0 |
| PRJ/backend | 저장 순서 그대로의 재정렬로 `evaluate.py --strategies llm_vote_w2,rerank_fill` | 종료 코드 0, 오류 0, 476개 묶음 일치, `llm_vote_w2`도 이전 실행과 476개 일치 | 실제 실행. 격리 pgvector `studio-content-rerank` 127.0.0.1:54398(tmpfs), Graphify 0.9.124 scratch venv, Ollama `embeddinggemma` |
| PRJ/backend | `content_rerank.py rerank --confirm-live`(내용 전체, 경로만 확인용, 반복 확인용) | 종료 코드 0, 948회, 실패 0, 약 7.6분 | 실제 유료 호출(OpenAI `gpt-6-luna`, low). 시험 2회는 전체 실행에서 재사용 |
| PRJ/backend | `evaluate.py --strategies llm_vote_w2,rerank_fill,rerank_vote_w2,rerank_vote_w4`(476) | 종료 코드 0, 케이스 오류 0 | 실제 실행, 저장 재정렬 사용(추가 호출 0) |
| PRJ/backend | 확인용 골든(236)으로 `evaluate.py --strategies llm_vote_w2,rerank_fill,rerank_path_fill,rerank_fill_repeat` | 종료 코드 0, 오류 0. `rerank_fill`·`llm_vote_w2` 묶음이 전체 실행과 236개 일치 | 실제 실행 |
| PRJ/backend | `tune_report.py --prefix rerank_ --default llm_vote_w2` | `rerank_fill` 선택, `adopt: true` | 실제 실행 |
| PRJ/backend | `content_rerank.py compare` 3회 | 위 진단 수치 | 실제 실행 |
| PRJ/scripts/knowledge_retrieval | `docker compose -p studio-content-rerank down -v` | 컨테이너·네트워크 제거 확인 | 서비스 컨테이너(`planning-studio-*`)·서비스 DB는 건드리지 않음 |
| PRJ | 백엔드 전체 테스트(`--profile test`) | 미실행 | 제품 코드 변경 없음 |

## 결과·인계

- 완료 내용: 사전 등록 → 유료 재정렬 948회 → 제품 경로 측정 → 판정·진단. 반영 조건 충족, 제품 변경 없음.
- 큰 결과 파일(gitignore, `.research/retrieval-gv3/`): 호출 기록 `out/rr-content/`·`out/rr-path/`·`out/rr-repeat/`(케이스별 JSON, 응답 원문 포함), 내보낸 순위 `out/rr-reranks.json`, 평가 결과 `out/rr-main/`·`out/rr-check/`, 보고 `out/rr-report.json`, 로그 `out/rr-*.log`, 확인용 골든 `golden_v3_reviewed_check.json`, 호출 전 확인 `out/rr-identity*`
- 남은 작업: 제품 반영 여부 결정(JS). 반영한다면 `planning_context`에 재정렬 호출·캐시·실패 대체·전송 확인 범위를 설계하고 지연을 실제 미리보기에서 다시 잰다. 비용 금액 확인. 다른 골격·N·모델 비교는 미실행.

## 놓친 정답 분석 (2026-12-08 후속)

- 요청: JS "놓친 정답 파일 왜 놓쳤는지 분석하고 더 개선할만한게 있는지 확인해줘". `rerank_fill`이 놓친 53개(476개 전체)를 파일 단위로 분류하고, 저장 자료만으로 개선 상한을 무료 시뮬레이션한다.
- 완료 조건: 원인별 분류(대상·분할·정답 수·요청 유형·needs_graph), 패턴, 정답 품질 의심 표본, 무료 시뮬레이션(고르기용/확인용), 유료 후보 상한, 결과 문서. 유료 호출·DB·제품 코드 변경 없음.
- 방법: 저장 결과(`out/rr-main`)·재정렬 순서(`out/rr-reranks.json`)·호출 기록(`out/rr-content`)과 고정 커밋 클론으로 제품 `planning_context` 조각과 `take_evidence`를 다시 계산했다. 저장되지 않은 vector 최고 조각 위치만 근사(재현: 파일 집합 일치 220/476, recall 차이 1케이스). 분석 스크립트는 일회성이라 scratch에 두고 저장소에 넣지 않았다.
- 결과:
  - 원인: 후보(융합 상위 30) 밖 43(31~40위 14, 41위 이하 7, 투표 없음 21, 검색기 순위 없음 1), 재정렬이 묶음 끝 바로 뒤에 둠 7, 예산 끝에서 조각이 안 들어감 3. 응답 누락·파싱·분석 밖 0. 후보 안 정답은 99.3%(1,336/1,346)가 묶음에 들어갔다.
  - 패턴: needs_graph 거짓 정답 놓침 0/344. 정답 6개 이상 케이스 7.5%, policy 6.3%. 공용 오류 파일 23.1%(ErrorCode 7번). 참고형 근거 문구 정답 6.9% vs 수정형 2.5%. 파일 크기·골격 잘림은 관계 거의 없음.
  - 무료 시뮬레이션(탐색, 사전 등록 아님): +5파일 또는 파일당 조각 2개(32KB 그대로)는 확인용 MES +0.5%p(0.0 ~ +1.2%p), precision −4.5%p. 후보 30 상한 0.976에서 멈춤. 재정렬과 기존 융합 섞기는 모두 손해.
  - 유료 후보 상한(측정 안 함): N=40 확인용 MES 0.980(+0.9%p), 투표 받은 후보 전체(평균 46) 0.989(+1.7%p). 저장된 반복 호출로 본 2회 RRF는 +0.43%p(0.0 ~ +1.11%p).
  - 추천: 정답 필수/참고 등급 점검 → 재정렬 N=40 사전 등록 측정 → 파일당 조각 2개는 하류 평가 뒤 판단.
- 상세: [놓친 정답 분석](../../../../PRJ/docs/retrieval-content-rerank-misses-2026-12-08.md), [정제한 수치](logs/content-rerank-misses-2026-12-08.json)(경로·수치만)
- 변경 파일: `PRJ/docs/retrieval-content-rerank-misses-2026-12-08.md`(새 파일), `logs/content-rerank-misses-2026-12-08.json`(새 파일), 이 기록

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | scratch 분석 스크립트(`uv run --frozen python`, 제품 `app.repositories` 함수 사용) | 분류 53개, 시뮬레이션 23개 변형 | 실제 실행, 저장 자료만. 유료 호출 0, DB 0 |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 통과(98 passed) | 저장소 코드 변경 없음, 회귀 확인용 |
| — | 서비스 DB·`planning-studio-*` 컨테이너 | 사용 안 함 | 격리 DB도 만들지 않음 |

## 제품 반영 (2026-12-08)

- 결정(JS): `rerank_fill`을 제품에 반영한다. 근거: 확인용 MES 근거 묶음 recall 0.947 → 0.971(+2.5%p, +1.2 ~ +4.0), 반영 조건 충족. 파일 골격이 코드 전송 확인 전에 AI 공급자로 가는 것을 허용("그냥 넘겨도 상관없어")하되 확인 화면 문구와 명세에 적는다.
- 구현:
  - `PRJ/backend/app/repositories.py`: 후보(`rerank_candidates`, 최종 융합의 분석·비규칙 파일 앞 30개), 골격(`skeleton`, 줄 160자·파일 1,200자·import 6줄·`SECRET` 줄 제외), 프롬프트(`RERANK_SYSTEM`·`RERANK_USER`·`rerank_prompt`), 파싱(`parse_ranking`·`full_ranking`: 목록 밖 경로 버림, 빠뜨린 후보는 원래 순서로 뒤)를 평가 스크립트에서 옮겼다. `content_rerank.py`는 이 함수들을 가져다 쓴다(한 곳에서 관리).
  - `planning_rerank`: live·`SOURCE_CONTENT_RERANK`(기본 true, `SOURCE_LLM_PICK`과 같음)·후보가 있을 때만 `generation.json_completion`(reasoning low, 8,000토큰, 15초) 호출. 결과는 스냅샷·요청 해시·공급자·모델 키로 후보 목록과 함께 `RERANKS`(256개)에 저장, 후보가 다르면 재사용 안 함. 실패(HTTP·시간 초과·깨진 JSON)는 기존 순서, 예외 종류만 로그.
  - `hybrid_evidence`: 벡터 후보가 있는 하이브리드 경로에서 최종 융합 뒤 `rerank(snapshot, candidates)`를 묻고, 순서가 오면 그 순서 + 나머지 융합 순서로 근거를 채운다. `source_context` 계약은 그대로.
  - 미리보기(`source_api.preview`): `reranked`가 연결 안에서 근거를 한 번 계산해 후보를 얻고, 캐시가 없으면 연결을 닫은 뒤 모델을 불러 한 번 더 계산한다(잠금 밖). 직접 생성(`main.create_project`)은 잠금 안에서 `cached_rerank`로 캐시만 읽고, 없으면 근거가 달라 기존 409 재확인. 게시 업무 대화 시작은 잠금 전에 `reranked`로 캐시를 채운다(파일 선택이 새로 고르는 것과 같음).
  - 시간 제한 15초: 측정 476회 지연 평균 4.8초, 90번째 5.6초, 99번째 6.5초, 최대 8.0초. 최대의 약 2배로 두어 정상 호출은 자르지 않고, 파일 선택(20초)과 합친 미리보기 최악 대기를 제한했다.
- 동의: `frontend/src/Sources.tsx` 확인 문구에 "상위 후보 파일 최대 30개의 골격(주석 첫 줄·import·클래스·함수 선언 줄 일부)"이 먼저 전달될 수 있다고 추가. 명세 `docs/spec/README.md` preview 항목, `rules/backend.md`·`rules/infra.md`, `.env.example` 갱신.
- 재측정(제품 경로, 유료 호출 0): 저장 응답(`out/rr-content`)을 `content_rerank.py export`로 `out/rr-reranks-product.json`(응답 원문·프롬프트 길이 포함)에 내보내고, `evaluate.py` `rerank_fill`이 `json_completion`만 저장 응답으로 바꿔 제품 `planning_rerank`를 거치게 했다. 476개 모두 후보 일치, 제품 프롬프트 길이 = 측정 프롬프트 길이(골격 동일), 근거 묶음이 측정 `rerank_fill`과 476/476 일치. 확인용 MES recall 0.9467 → 0.9712, precision 0.1803 → 0.1851, 전체 recall 0.944 → 0.9715(측정과 같음).
- 한계: 제품 호출은 설정한 공급자의 API 형식(OpenAI는 Responses API)을 쓰며 측정은 Chat Completions였다(파일 선택과 같은 차이). 실제 미리보기 지연은 파일 선택(평균 2.5초) + 재정렬(평균 약 5초)만큼 늘며 live에서 다시 재지 않았다. 캐시는 프로세스 메모리라 API 재시작·다중 프로세스에서는 생성이 409로 재확인을 요청한다. 비용 금액 미확인(1회 입력 약 6천 토큰).

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p studio-content-rerank-test --profile test run --build --rm test` 후 `down -v` | 673 passed, 4 skipped(opt-in) | mock, 격리 `studio_test`(tmpfs). 새 테스트 3개(순서 반영·조건 미충족 미호출, live 전용·캐시·실패 대체, 미리보기 재정렬 재사용·지문 동일·캐시 없으면 409) |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 98 passed | 순수 테스트. `rerank_fill` 제품 경로·대체·후보/프롬프트 불일치 오류 |
| PRJ/frontend | `npm run build`(tsc + vite) | 통과 | 문구 변경. lint·단위 테스트 스크립트는 없음 |
| PRJ/backend | `evaluate.py --golden golden_v3_reviewed.json --strategies llm_vote_w2,rerank_fill`(476) | 종료 0, 오류 0, 묶음 476/476 일치 | 실제 실행, 격리 pgvector `studio-content-rerank-product` 127.0.0.1:54399(tmpfs, 끝나고 `down -v`), Graphify scratch venv, Ollama `embeddinggemma`, 저장 응답 |
| — | 서비스 DB·`planning-studio-*` 컨테이너 | 사용 안 함 | 재시작 없음 |

## 단계별 인계

### 1. 내용 재정렬 측정 (2026-12-08, 완료)

- 위 "결과"·"결과·인계" 절. 반영 조건 충족, 제품 반영 결정은 JS.

### 2. 놓친 정답 분석 (2026-12-08, 완료)

- 완료: 53개 원인 확정, 패턴·정답 품질 표본, 무료 시뮬레이션, 유료 후보 상한. 문서와 정제 수치 커밋.
- 미확인: 시뮬레이터의 vector 조각 위치 근사, 정답 품질 표본은 코드 재확인 안 함, 하류(기획 생성) 품질 영향 미측정.
- 다음 작업 후보: (1) 정답 필수/참고 등급을 사전 등록으로 정함 (2) 재정렬 N=40 사전 등록 후 유료 측정 (3) 파일당 조각 수 변경은 하류 평가와 함께.
- scratch 스크립트(`/private/tmp/claude-501/s/832470765279/scratchpad/`의 `sim.py`·`analyze.py`·`simrun.py`·`ub.py`·`pattern.py`)는 보존되지 않을 수 있다. 다시 필요하면 결과 문서 4절 방법대로 만든다.

### 3. 제품 반영 (2026-12-08, 완료)

- 완료: 위 "제품 반영" 절. 로컬 커밋까지.
- 남은 작업: push·PR(메인 세션), live 미리보기 지연 실측, 비용 금액 확인.
