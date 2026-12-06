# 최종 발표 준비 계획과 하위 코딩 평가

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 진행 중
- 담당 팀원: JS (대표 기록). 팀원별 담당은 아래 표를 따른다.
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션) — 계획 정리, 기록, PR 정리, JS 담당 작업 진행
- 공동 작업의 대표 기록·관련 팀원 기록: 이 문서가 대표 기록이다. SY·SW가 별도 기록을 만들면 여기에 링크한다.
- 요청·목표: 2026-12-11(금) 최종 발표 전에 "Studio가 만든 문서를 코딩 에이전트에 주면 단독 상용 LLM 문서보다 오류 없이 더 잘 구현한다"를 측정하고, 시연과 발표 자료를 준비한다.
- 완료 조건: 사전 등록한 판정 규칙으로 본 평가 16회를 실행해 결과(불리한 결과 포함)를 보고한다. 동결된 `main`에서 시연 리허설을 마치고 백업 영상을 녹화한다.
- 변경 범위: 코드 변경은 `PRJ/`만 한다. `workflow/`는 수정하지 않고 현재 상태로 시연한다.

## 읽은 근거

- `AGENTS.md`, `PRJ/rules/project.md`, `PRJ/docs/remaining-work.md`, `PRJ/docs/validation-findings.md`
- `PRJ/docs/llm-comparison-results-2026-12-05.md`, `PRJ/docs/human-evaluation-criteria.md`
- `.agents/workflow/{JS,SY,SW}/README.md`, [후속 작업 기록](../2026-12-04-knowledge-followups/README.md)
- 열린 PR #20·#34·#39·#52·#59, `workflow/README.md`, `PRJ/scripts/knowledge_retrieval/golden.json`

## 판단·진행 요약

- 확인한 사실
  - 2026-12-05 비교에서 문서 생성 자동 지표는 Studio 구조 통과 2/6, 단독 LLM 3/6이다. Studio의 요청 외 변경 키 156개는 번호 재부여인지 확인 전이다. 호출·토큰은 Studio가 약 6~7배다.
  - 저장소 근거 recall@10은 Studio 0.679, 파일 목록을 준 LLM 0.510, 요청만 준 LLM 0.099다.
  - 사람 평가와 3일 사용성 기록은 아직 없다.
  - 로컬에 Java·Maven이 없다. Docker와 Codex CLI 0.173.0이 있다.
- 결정 (JS, 2026-12-06)
  - 핵심 주장은 문서 생성 품질이다. 품질은 "코딩 에이전트가 그 문서로 오류 없이 얼마나 잘 구현하는가"로 잰다.
  - 기능 동결: 2026-12-08(화) 밤. 이후에는 버그 수정·평가·시연·발표 자료만 한다.
  - 시연: 공개 저장소 하나로 연결 → 업무 대화 → 정책 초안·모의 테스트 → 역할 검토 → 근거 포함 구현 계획·API 명세 → Workflow 자동 PR(#59 사례). 짧은 단계는 라이브, 긴 단계는 미리 만든 결과. 시연 전용 Compose 프로젝트를 따로 둔다.
  - 열린 PR: #20·#34는 닫는다. #59는 열어 두고 시연 증거로 쓴다. #39는 `main` 기준으로 다시 확인한다. #52는 JS가 검수 후 머지한다.
  - 유료 호출: 이 평가에 한해 상한 US$1000으로 승인했다. 호출·토큰·비용을 기록한다.
  - 결과가 불리하면 그대로 보고하고 발표 메시지를 저장소 근거 능력으로 바꾼다.

## 하위 코딩 평가 설계 (사전 등록)

| 항목 | 결정 |
| --- | --- |
| 대상 저장소 | jpetstore. 빌드·테스트는 Docker Maven 이미지에서 실행한다. |
| 파일럿 과제 | `petstore-06` 카테고리 상품 이름순 정렬. 본 평가에 쓰지 않는다. |
| 본 평가 과제 | `petstore-01` 설명으로 검색, `petstore-02` 재고 없으면 장바구니 차단, `petstore-08` 날짜 포함 주문 번호, `petstore-12` 주문 시 재고 차감·부족 시 차단 |
| 비교 군 | Studio 변경 기획(구현 계획+코드 근거) Markdown vs 단독 LLM 문서(같은 요청+저장소 파일 목록, 같은 목차·길이 상한). 두 군 모두 gpt-6-luna로 생성한다. API 명세는 과제가 API 변경일 때만 두 군 모두에 넣는다. |
| 코딩 에이전트 | Codex CLI, `gpt-6.2-sol` medium. 실행마다 새 체크아웃. 1회 30분 제한, 실행 중 네트워크 차단(의존성은 미리 준비). 시간 초과·오류는 실패로 센다. 모델 ID가 거부되면 임의로 바꾸지 않고 JS에게 알린다. |
| 합격 테스트 | 실행 전에 변경 요청만 보고 작성한다. 작성자(SY)는 두 문서를 보지 않는다. |
| 규모 | 과제 4개 × 2군 × 반복 2회 = 16회 |
| 주 지표 | 군별 8회 합격 테스트 통과 수 합 |
| 보조 지표 | 기존 테스트 회귀 수, 빌드 오류, 요청 범위 밖 파일 수정 수, 에이전트 토큰·시간 |
| 판정 | Studio 통과 수가 더 많고 회귀 수가 더 많지 않으면 "Studio 우세". 같으면 "차이 없음", 적으면 "열세". 실행별 표 전체를 붙이고 "탐색적 결과"로 표시한다. 통계적 유의성은 주장하지 않는다. |

## 일정과 담당

| 날짜 | 할 일 |
| --- | --- |
| 월 12-07 | 합격 테스트 작성(SY), 실행 스크립트(SW), 과제·문서 준비(JS), 판정 기준 기록, 파일럿 실행 |
| 화 12-08 | 파일럿 결과로 제품 수정(JS), UI 버그 수정(SY). **밤에 기능 동결** |
| 수 12-09 | 동결된 `main`에서 본 평가 16회(SW), 사람 평가 미니 버전(3명), 시연 전용 환경(SY) |
| 목 12-10 | 결과 분석(JS), 슬라이드 통합(SW, 각자 오전까지 구간 전달), 리허설 2회, 백업 영상(SY) |

| 담당 | 보강 항목 |
| --- | --- |
| JS | 과제 확정, 두 군 문서 생성, 파일럿에서 나온 Studio 수정(화요일까지), 결과 분석. 요청 외 변경 156개 원인 확인(기존 결과 재계산, 유료 호출 없음). #52 검수·머지, #20·#34 닫기, #39 재확인, 미커밋 작업 PR |
| SW | `PRJ/scripts/`에 실행 스크립트(Codex 실행+테스트 실행, `workflow/runtime` 방식 참고), 16회 실행. 역할 검토 시연 안정화, Workflow 시연 구간, 슬라이드 통합 |
| SY | 과제별 합격 테스트(문서 미열람), 시연 전용 환경과 데이터, 동결 전 UI 버그 수정, 시연 대본, 백업 영상 |
| 3명 공통 | 수요일 사람 평가(산출물 12개 블라인드 채점) |

## 남은 위험

- 사람 평가 시트가 원래 요청과 수정 전 산출물을 보여주지 않는다. 블라인드 매핑 파일이 시트와 같은 디렉토리에 있다(`PRJ/docs/human-evaluation-criteria.md` §0). 수요일 전에 고쳐야 한다.
- 16회는 소표본이다. 과제 간 난이도 차이가 결과를 좌우할 수 있다.

## 진행 기록

- 2026-12-06: 계획 합의, 이 기록 작성. 2026-12-05 미커밋 평가 작업을 브랜치로 옮겨 PR #60으로 게시했다. #20·#34를 닫았다.
- 2026-12-06 #39 재확인(읽기 전용 분석): 프런트엔드 변경은 `main`에 이미 있다. `accounts.py`의 역할 정책 호환 수정과 `test_role_policy_compat.py`는 `main`에 없다. 충돌은 `.agents/workflow/JS/README.md` 하나다. 백엔드 두 파일의 변경만 `fix/role-policy-compat` 브랜치로 옮겼다. backend 전체 574 passed, 4 skipped(격리 Compose, mock). PR 생성과 #39 닫기는 자동 권한 검사에서 거부되어 JS 확인을 기다린다.
- 2026-12-06 요청 외 변경 156개 원인: ID 재부여·순서 착시가 아니라 실제 누락이다. `PRJ/docs/luna-evaluation/events-1.json`·`events-2.json`의 수정 후보(`/revision/proposal/candidate/flow`)에서 흐름 node·edge가 모두 0개다. 수정 전 확정본은 node 18·edge 28, node 23·edge 37이다. reading·rooms 4건은 흐름을 유지했다(메인 세션에서 원시 JSON으로 직접 확인). 원인은 모델 출력이 수정한 block 하나만 담은 축약본이었기 때문이다. 일반 수정 경로(`studio.v1`)에서 revise 출력이 489·1,081 토큰이었다. 서버는 이 후보를 blocking proposal로 저장해 승인을 막았고, 확정본은 바뀌지 않았다. "blocking 0"은 `compare_baseline.py` `score_run`이 수정 후보가 아니라 첫 생성본을 검사한 측정 오류다. 진단 기록과 계약 고정 테스트는 `fix/revision-keeps-flow` 브랜치에 있다(`2026-12-06-revision-keeps-flow`). 제품 코드는 바꾸지 않았다. 재발 방지 선택지(프롬프트, repair 입력, patch 방식 등)는 JS 결정 대기다.
- 2026-12-06 Studio 문서 내보내기: `GET /api/projects/{id}/revisions/{version}/export?format=markdown`(`main.py` `export`, `source_review.py` `source_markdown`)이 구현 계획·코드 근거를 포함한다. API 명세는 포함하지 않는다. 평가에서는 같은 revision의 API 명세를 Markdown 뒤에 붙인다. jpetstore 고정 커밋은 `golden.json`의 `20055b5b`다.
- 2026-12-06 비교 채점 수정: `compare_baseline.score_run`이 생성본과 수정 후보를 따로 검사한다(`generation_*`·`revision_*`). `structural_pass`는 수정 후보의 스키마 오류·blocking도 반영하고, 수정 결과가 없거나 파싱 실패한 실행은 "변경 0 성공"으로 세지 않는다(`revision_missing`). Studio·단독 LLM에 같은 규칙을 적용했다. `validate`는 스키마 오류만 세고 환경 오류(DB 드라이버 없음)는 그대로 올린다. 기존 테스트 3개 실패의 원인은 fixture가 아니라 시스템 python에 `psycopg`가 없어 `validate_snapshot`이 오류를 낸 것이었고(오류 1개로 집계), `PRJ/backend/.venv`에서는 fixture 변경 없이 통과한다. 새 테스트 4개를 먼저 추가해 실패를 확인한 뒤 구현했다. 기존 결과 파일만 읽어 재집계했다(유료 호출·DB 접근 없음). 새 수치: Studio 구조 통과 2/6·생성본 오류 0·수정 후보 blocking 6(events-1 2, events-2 4), 단독 LLM 3/6·생성본 스키마 오류 2·생성본 blocking 3·수정 후보 blocking 2·수정 결과 없음 1. 구조 통과 수는 같지만 이전의 "Studio blocking 0"은 틀렸다. 요청 외 변경 156개는 실제 누락이다. `comparison-summary.json`·`comparison-report.md`는 Git 제외 경로라 로컬에서만 갱신했고, 문서 표는 `PRJ/docs/llm-comparison-results-2026-12-05.md` §1에 반영했다.

## 결과·인계

- 완료 내용: 계획 합의와 기록.
- 미확인·남은 작업: 위 일정 전체.
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음
