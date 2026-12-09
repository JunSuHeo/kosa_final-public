# 유료 지표 4묶음 측정 (2026-12-09)

- 날짜: 2026-12-09 12:37~13:50 (Asia/Seoul)
- 상태: 완료(C는 미실행 — 아래 이유). 결과는 측정 기록이며 결론·발표 주장으로 쓰려면 JS 확인이 필요하다.
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션, Opus) — 격리 스택 운영, 평가 스크립트 수정, 실행, 집계, 이 기록. 하위 작업자 없음.
- 공동 작업의 대표 기록·관련 팀원 기록: 선행 기록 [성능 지표 조사](../2026-12-07-perf-metrics-scan/README.md), [동결본 야간 검증](../2026-12-09-overnight-eval/README.md)
- 요청·목표: 현재 제품(`origin/main` fdea679)에서 A 수정안 승인 불가율·수정 보존율, B 역할 검토 토큰 기준값, C 끝까지 걸리는 시간, D PDF 분석 시간을 잰다. 호출은 `PRJ/.env` OpenAI 설정만, 합계 상한 US$10.
- 완료 조건: 항목마다 값·표본 수·제품 커밋·모델·재현 명령·한계. 실제 호출/mock/미실행 구분. 서비스 스택·DB 무접촉, 제품 코드 무변경, `main` 커밋·push 없음.
- 변경 범위: `PRJ/scripts/paid_metrics.py`(신규), `PRJ/scripts/tests/test_paid_metrics.py`(신규), `PRJ/scripts/live_revision_smoke.py`, `PRJ/scripts/evaluate_pdf_planning.py`, `PRJ/scripts/downstream_eval/make_studio_doc.py`(앱 선택 인자 1개), `PRJ/rules/backend.md`, `PRJ/docs/pdf-planning.md`, 이 기록과 `JS/README.md` 링크. 제품 코드(`PRJ/backend/app`, `PRJ/frontend`, `PRJ/prompts`)는 바꾸지 않았다.

## 결과 요약

모든 값은 실제 호출(OpenAI `gpt-6-luna`, 격리 스택 health의 provider·model로 확인)이다. 제품 코드는 fdea679과 같다(작업 브랜치 `eval/paid-metrics-2026-12-09` = `eval/sol-2026-12-09` + `origin/main` 병합, `git diff origin/main -- PRJ/backend PRJ/frontend PRJ/prompts PRJ/infra PRJ/ui-runtime` 비어 있음, 컨테이너 안 `main.py` 해시 일치).

| 항목 | 값 | 표본 | 구분 |
| --- | --- | --- | --- |
| A. 승인 불가(blocking 남음) 수정안 | **1 / 15 (7%)**. 1건은 수정 전 초안에 이미 있던 blocking(구현 작업 인용 불일치)이 그대로 남은 것. 수정이 새로 만든 blocking은 0 | MES 직접 생성 초안 10 + 새 아이디어 스모크 5 | 실제 호출 |
| A. 요청하지 않은 항목이 비거나 사라짐 | **0 / 15**. 항목 단위 0 / 1,047(MES 10회, id 가진 모든 객체). 스모크 5회는 "요청한 필드 외 완전 일치" 검사 통과 | 위와 같음 | 실제 호출 |
| A. 수정 시간 | 수정 job p50 41.3초, p95 59.7초(MES 10회). 호출 1회, 입력 23~27k·출력 5.6~9.9k 토큰 | 10 | 실제 호출 |
| B. 역할 검토 토큰(역할당 평균) | 입력 약 32.3k(다섯 역할 거의 같음), 출력 개발자 790·기획자 780·UX 726·보안 563·QA 425 | 문서 3 × 5역할 = 15 호출 | 실제 호출 |
| B. 검토 시간 | 벽시계 23.1·41.2·29.8초(3개 동시), 역할별 모델 시간 평균 3.6~6.1초 | 3 | 실제 호출 |
| B. 생성 대비 비중 | 토큰 **52.9~62.0%**(검토 / 초안 생성+검토), 추정 비용 49~62%, 모델 시간 26~42% | 3 | 실제 호출 |
| C. 끝까지 걸리는 시간 | **미실행**. 원본 UI 준비를 통과할 방법이 없어 상세 기획 단계가 실패한다(아래) | 0 | 미실행 |
| C 대체 참고 | 직접 생성 초안(원본 UI·업무 대화 없음) p50 70.9초, p95 105.8초. 현재 흐름 값이 아니다 | 13(A 10, B 3) | 실제 호출 |
| D. PDF 분석 시간 | 14쪽 분석 호출 **p50 33.5초, p95 35.3초**(26.4~35.8). 쪽 누락 0 | 8회(같은 파일) | 실제 호출, 직접 모델 호출 |
| D. 인용 검증 | 문서 근거 78개 중 45개 제거(58%): 원문 불일치 10개(13%), 판독 불확실 쪽의 확정 근거 35개. 확정된 문서 정책 0 | 3회 | 실제 호출 |
| 비용 | **182 호출, 입력 2.85M·출력 0.42M 토큰, 추정 US$0.51** / 상한 10 | | 아래 표 |

## 항목별 내용

### A. 수정안 승인 불가율·보존율

- `live_revision_smoke.py` 확인: 현재 제품에서 그대로는 돌지 않았다. (1) API 주소가 `localhost:8010`으로 고정돼 있었고 지금 그 포트는 서비스 스택 `planning-studio-overnight`이라 실행하지 않았다. (2) 격리 스택에서 돌리니 승인이 409 `검토 질문을 먼저 준비해 주세요.`(PR #99·#100의 승인 전 초안 검토). 고친 것: `--base-url` 인자(기본값 유지), 승인 전 검토 준비 → 답 필요 없는 항목 확인 → 검토 token으로 승인. 소스 없는 새 아이디어 프로젝트는 지금도 만들 수 있다(`planning_type=new`, `start_mode=generate`).
- 표본 1(스모크, 새 아이디어 "독서 기록"): 승인본(버전 1)의 저장 버튼 라벨 1개 수정. 6회 시도(A 스택 5, 스크립트 확인용 C 스택 1) 중 5회가 수정까지 갔고 모두 다섯 검사 통과(승인본 불변, 버전 1 유지, 라벨 반영, 요청한 필드 외 완전 일치, blocking 없음). 1회는 승인 전 검토 준비에서 답이 필요한 blocking 항목이 생겨 스모크 규칙대로 수정 전에 멈췄다(수정이 없어 분모에서 제외).
- 표본 2(MES 10회, `paid_metrics.py revise`): 직접 생성 초안(아래 C 이유로 원본 UI·업무 대화 없이 `start_mode=generate`, `studio.v1`)의 승인 전 초안에 `kind=revise`·`target_id` 1개로 AI 수정 1회(`revision.v1`). 대상은 기능·요구사항·화면을 번갈아(4·3·3). 요청은 설명 끝 문장 추가 또는 화면 제목 변경과 "다른 항목은 그대로" 문장.
  - 보존 판정: 수정 전 초안의 `id`를 가진 모든 객체(대상 제외)가 수정 후에 없어졌거나, 비어 있지 않던 필드가 비었으면 손실. 최상위 구역이 빈 경우도 손실. 10회 모두 손실 0, 요청 반영 10/10.
  - 승인 불가 1건(revise-09-fe-b-02): blocking `task-004` "기존 파일 또는 심볼이 연결된 원문 근거와 일치하지 않습니다." 수정 전 초안에도 같은 blocking이 있었다. 나머지 9건은 경고만 있다(수정 전후 경고 수 동일).
- 한계: MES 표본은 현재 화면 흐름(business.v10)이 아니라 직접 생성 초안이다. 요청은 한 항목의 좁은 수정이라 넓은 수정의 보존율은 재지 않았다. "비어 있음" 판정은 필드 단위라 문장 일부가 지워진 경우는 잡지 못한다(스모크의 완전 일치 검사는 잡는다).

### B. 역할 검토 토큰 기준값

- 방식(`paid_metrics.py review`): MES 직접 생성 초안 → 초안 검토 규칙으로 승인(make_studio_doc 규칙, 2건은 검토 반영 수정 1회씩) → 승인 버전에 다섯 역할 검토(`review.source.v2+roles.v1`). 검토 대상이 초안이면 409 `현업이 확정한 기획서에서 IT상세검토를 시작해 주세요.`라서 승인본으로 시작했다.
- 문서별: 초안 생성 6·6·7 호출(토큰 106.9k·109.5k·128.8k), 역할 검토 5 호출(174.6k·174.6k·144.9k). 검토 입력의 대부분은 역할마다 같은 묶음(약 32k)이다. 재시도 0, 실패 0.
- 12-06 이전 기록(새 아이디어 경로 6회, 역할 검토 5종 62%)과 비슷한 비중이다. 다만 분모가 직접 생성 초안이므로 현재 화면 흐름(업무 대화 + business.v10)에서는 비중이 다를 수 있다. 검토 반영 수정 2 호출(DB 집계)은 위 생성 토큰에 넣지 않았다.

### C. 끝까지 걸리는 시간 — 미실행

- 현재 흐름의 상세 기획(`business.v10`)은 원본 UI 화면이 없으면 바로 실패한다: `지금 쓰는 업무 화면을 불러오지 못했어요…`(`business_readiness.py` `MISSING_SOURCE`). 그래서 원본 UI 준비가 필수다.
- MES 원본 UI 준비를 통과시키지 못했다.
  1. GitHub 연결(`https://github.com/uzini-1412/standard-single-process-mes`, MES 전용 어댑터 경로): 원본 UI 준비가 `GitHub 읽기 한도에 도달했습니다.`로 실패. 한도 초기화 직후 다시 해도 비인증 60회를 약 30초 만에 다 쓰고 같은 실패. `PRJ/.env`의 `GITHUB_LOCAL_TOKEN`은 비어 있고 `GITHUB_USER_TOKENS`는 빈 맵이다. 개인 `gh` 토큰은 승인 없이 쓰지 않았다.
  2. 로컬 체크아웃(`mes`, b6cf54b): MES 전용 어댑터는 GitHub URL일 때만 쓰인다(`native_ui.is_mes`). 공통 어댑터(`ui.adapter.v2`) 호출 1회가 `unsupported`("페이지·대화상자 소스가 모두 제공되지 않아 어댑터를 확정할 수 없음")로 끝났다.
  3. `prepare_ui=false` 등록(야간 인용 recall 방식): 게시와 업무 대화(4.2~6.2초)는 되지만 상세 기획이 위 `MISSING_SOURCE`로 실패(3회).
  4. 참고로 이 저장소 자체(`studio` 로컬)는 `원본 파일에 비밀값 형식이 있어 준비를 중단했습니다`로 모델 호출 전에 실패했다.
- 측정된 부분: 소스 분석(로컬 MES, mes_fe 우선 360개 파일) 133~134초(3개 스택), 게시 0.5~1.6초, 업무 대화 첫 job 4.2~6.2초.
- 다시 돌리려면 GitHub 읽기 토큰이 필요하다(아래 재현 명령).

### D. PDF 분석 시간

- 입력: 요청서의 경로 칸이 비어 있었다(`<10쪽 이상 실제 PDF의 절대 경로>`). 저장소의 PDF는 4쪽짜리 하나뿐이라, B에서 승인한 MES 기획서 2개를 제품 PDF 내보내기로 받아 합친 14쪽 PDF(399KB, sha256 `9a86539b…8f99c9`)를 썼다. 사람이 쓴 업무 문서가 아니라 제품이 만든 문서라는 한계가 있다. 내용은 기록하지 않았고 파일은 작업 임시 폴더에만 두었다.
- `evaluate_pdf_planning.py`에 `--pdf`를 더했다: 제품 업로드와 같은 1~30쪽 확인, 쪽 누락 검사(`attachments.py`와 같은 조건), 일반 요청 문장으로 첫 대화·정책 추출, `validate_evidence` 인용 검증. 보고서에는 시간·개수·토큰·해시만 남긴다(분석·정책·답변 본문 제외). 시간은 직접 모델 호출 시간이라 업로드·큐·API 지연은 빠진다.
- 결과(최종 필드 3회 + 필드 보정 전 5회, 같은 파일): 분석 26.4~35.8초(p50 33.5), 첫 대화 5.3~6.8초, 정책 추출 12.3~17.5초. 14쪽 모두 분석, 매번 14쪽 모두 판독 불확실(uncertainties)로 표시. 그래서 확정 정책의 문서 근거는 전부 제거되어 확정 문서 정책은 0이다(제품 규칙: 불확실한 쪽은 확정 근거가 될 수 없음). 원문 불일치로 제거된 근거는 78개 중 10개(13%), 검증 오류(구조 오류)는 0.

## 비용

추정 비용 = 응답 usage 토큰 × OpenRouter 공개 단가(openai/gpt-6-luna, 2026-12-09 조회: 입력 $0.10, 출력 $0.50, 캐시 읽기 $0.01, 캐시 쓰기 $0.125 / 1M 토큰, 272k 초과 입력은 2배 안팎). OpenAI 실제 청구액은 확인하지 않았다(조직 사용량 API 키 없음). 각 격리 DB의 usage 전체를 집계해 스크립트 기록(`ledger.jsonl`)과 대조했다(A 74호출 일치, B는 검토 반영 2호출 차이).

| 묶음 | 호출 | 입력 토큰 | 출력 토큰 | 추정 US$ |
| --- | --- | --- | --- | --- |
| A MES 수정 10회(+흐름 확인 실패 1회) | 74 | 1,322,466 | 178,323 | 0.232 |
| A 스모크(새 아이디어 5회) | 31 | 166,937 | 87,733 | 0.061 |
| B 역할 검토 3문서(+확인 실패 2회) | 44 | 955,276 | 58,492 | 0.138 |
| C 확인(대화 1, 스모크 확인 6, 탐색 1) | 8 | 45,556 | 19,235 | 0.015 |
| C 로컬 공통 어댑터(unsupported) | 1 | 86,705 | 877 | 0.011 |
| D PDF 8회 | 24 | 274,176 | 73,379 | 0.052 |
| **합계** | **182** | **2,851,116** | **418,039** | **0.51** |

## 재현 명령

격리 스택(`PRJ/`, 항목별 `STUDIO_COMPOSE_PROJECT=pm1209{a,b,c}`, API 8062·8063·8061, DB 54362·54363·54361, 웹·원본 UI 포트도 분리, `AUTH_MODE=mock`, `AI_MODE=live`, `PRJ/.env`의 OpenAI 설정):

```bash
DC="docker compose -f compose.yaml -f infra/dev.compose.yaml -f infra/native-ui.compose.yaml -f <repos.overlay.yaml>"
# repos.overlay.yaml: api·worker·ui-builder에 LOCAL_REPOSITORY_ROOT=/repositories, .research/retrieval-gv3/repos 읽기 전용 바인드(작업 임시 파일, 저장소 밖)
STUDIO_COMPOSE_PROJECT=pm1209a STUDIO_API_PORT=8062 ... AI_MODE=mock $DC up -d --wait ...   # 등록용
cd backend && uv run --frozen python ../scripts/paid_metrics.py register --api http://127.0.0.1:8062 --ledger L
STUDIO_COMPOSE_PROJECT=pm1209a ... AI_MODE=live $DC up -d --wait ...
uv run --frozen python ../scripts/paid_metrics.py setup  --api http://127.0.0.1:8062 --out O/a --ledger L --confirm-live
uv run --frozen python ../scripts/paid_metrics.py revise --api http://127.0.0.1:8062 --out O/a --ledger L --cap-usd 10 --draft-flow generate --confirm-live
uv run --frozen python ../scripts/paid_metrics.py review --api http://127.0.0.1:8063 --out O/b --ledger L --cap-usd 10 --draft-flow generate --confirm-live
uv run --frozen python ../scripts/paid_metrics.py summarize --out O --ledger L
cd .. && python3 scripts/live_smoke.py --base-url http://127.0.0.1:8062 --output S.json \
  && python3 scripts/live_revision_smoke.py --base-url http://127.0.0.1:8062 --input S.json --output R.json
cd backend && set -a && . ../.env && set +a && export SOURCE_EMBEDDING_URL= SOURCE_EMBEDDING_MODEL= SOURCE_GRAPHIFY_BINARY= AI_MODE=live \
  && uv run --frozen python ../scripts/evaluate_pdf_planning.py --confirm-live --pdf /abs/14p.pdf --output O/d/pdf-run1.json
```

C 재실행(미실행): `PRJ/.env`(Git 제외)에 `GITHUB_USER_TOKENS={"downstream-eval":"<읽기 토큰>"}`를 넣고, 새 `pm1209c` 스택(`AI_MODE=live`, register 없이)에서 `paid_metrics.py setup --repository https://github.com/uzini-1412/standard-single-process-mes --app mes_fe --analysis-paths mes_fe` → `paid_metrics.py flow --api ... --out O/c --confirm-live`(기본 `--draft-flow conversation`, 8회).

기록 위치(Git 제외): worktree `kosa-paid-metrics-1209`의 `PRJ/.research/paid-metrics-1209/`(`a/`·`b/`·`c/`·`d/`·`ledger.jsonl`·`summary.json`·`smoke-failed/`).

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 130 passed | mock, 호출 없음(새 테스트 6개 포함) |
| PRJ/backend | `paid_metrics.py revise` ×10 | 10 ok | 실제 호출, 격리 pm1209a |
| PRJ | `live_smoke.py` + `live_revision_smoke.py` ×6 | 5 통과, 1 검토 준비에서 중단 | 실제 호출, 격리 pm1209a·c |
| PRJ/backend | `paid_metrics.py review` ×3 | 3 ok | 실제 호출, 격리 pm1209b |
| PRJ/backend | `paid_metrics.py setup`(GitHub MES) ×2, (로컬 MES prepare_ui) ×1, (studio) ×1 | 모두 원본 UI 준비 실패 | 실제 실행(로컬 MES만 모델 호출 1회) |
| PRJ/backend | `paid_metrics.py flow/revise/review`(conversation) ×3 | 3 실패(MISSING_SOURCE) | 실제 호출 |
| PRJ/backend | `evaluate_pdf_planning.py --pdf` ×8 | 8 완료 | 실제 호출, DB 없음 |
| 호스트 | `docker ps`·`docker volume ls` | `pm1209*` 컨테이너·볼륨 0, 서비스 컨테이너 14개 그대로 | 서비스 스택 접속·재시작 없음 |

## 결과·인계

- 완료: A·B·D 실제 측정, C는 미실행(원본 UI 준비 불가)과 그 근거, 비용 기록.
- 남은 일: (1) C — GitHub 읽기 토큰을 정해 주면 위 명령으로 8회 실행. (2) D — 사람이 쓴 10쪽 이상 업무 PDF로 다시 재기. 지금 값은 제품이 만든 기획서 PDF라 판독 불확실 표시가 매 쪽 나온 원인이 문서 특성인지 확인되지 않았다. (3) A·B — 현재 화면 흐름 초안으로 다시 재면 표본 성격이 바뀐다(C와 같은 토큰 문제). (4) 로컬 MES 연결이 공통 어댑터에서 `unsupported`가 되는 것은 제품 동작으로 보인다(전용 어댑터는 GitHub URL만 인식). SY·JS 판단 필요.
- 브랜치 `eval/paid-metrics-2026-12-09`, PR #109로 `main`에 병합(JS 요청, 2026-12-09). 이 브랜치는 #104에서 분기했으므로 #104의 커밋도 함께 들어갔다.
