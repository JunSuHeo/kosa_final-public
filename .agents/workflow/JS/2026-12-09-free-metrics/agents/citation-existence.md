# 인용 경로 실재율 (citation-existence)

- 날짜: 2026-12-09 (Asia/Seoul), 담당 팀원: JS
- 결과: **snapshot 기록에 파일 목록이 없어 요청한 정의의 실재율은 판정하지 못했다.** 추정값은 내지 않았다. 스크립트는 만들지 않았다(입력이 없어 실행할 수 없고, 목록 없이 돌릴 코드를 미리 만드는 것은 범위 밖).

## 입력 (읽기 전용)

- `kosa-overnight-1209/PRJ/.research/citation-recall/main-1209/`: runs 60개(전부 status=ok), `snapshot-mes-fe.json`, `snapshot-mes-backend.json`, `summary.json`
- 기록 형식 확인: `PRJ/scripts/knowledge_retrieval/citation_recall.py`의 `measure`

## 판정하지 못한 이유 (확인한 사실)

- `snapshot-*.json`에는 `snapshot`(id, status, commit_sha=b6cf54b…, analysis_version, knowledge_status, files_analyzed=360), `timings`, `ui_preparation`(null)만 있다. 파일 경로 목록은 없다.
- 실행 기록에서 경로가 든 필드: `cited_paths`(existing_targets의 '#' 앞 경로), `tasks[].existing_targets`, `tasks[].proposed_targets`(자연어 설명이라 경로가 아님), `evidence_paths`(모델에 준 근거 묶음), `expected_paths`(정답). 다른 인용 경로 필드는 없다. `proposed_targets`는 새로 만들 대상이라 분모에서 제외하는 필드다.
- 대상 저장소(github uzini-1412/standard-single-process-mes, 커밋 b6cf54b) 체크아웃은 로컬에서 찾지 못했다(`~/Desktop/vscode` 아래 mes 디렉터리·`.git` 검색, `.research/e2e.*/repositories`에는 search-fixture·jpetstore-6.git만 있음). 네트워크 클론은 하지 않았다. 클론해도 git 파일 목록은 분석본(360개 상한)의 상위집합이라 "분석본 파일" 판정과 같지 않다.

## 참고: 목록 없이 확인되는 하한 (실재율 아님)

`evidence_paths`는 같은 snapshot에서 뽑아 모델에 준 근거라 실재가 확인된 경로다. `cited_paths`가 `evidence_paths` 또는 `expected_paths`에 든 수(실제 실행, 읽기 전용 집계):

| 저장소 | 실행 수 | 인용 경로 수(실행별 중복 제거 후 합) | 근거·정답에 있음 | 비율(하한) |
| --- | --- | --- | --- | --- |
| mes-fe | 32 | 120 | 120 | 1.000 |
| mes-backend | 28 | 108 | 107 | 0.991 |
| 전체 | 60 | 228 | 227 | 0.996 |

- 근거·정답에 없는 1건: be-c-48 r2의 `mes_backend/mes/src/main/java/com/mes/domain/dashboard/service/DashboardSupport.java`. 같은 디렉터리의 다른 서비스 파일은 근거에 있다. 존재 여부는 미확인이다(오타·새 파일·실존 가능성 모두 열려 있다).
- 이 값은 "snapshot에 있는 것이 확인된 경로의 비율"이라 실재율의 하한이다. macro·상위 10개 유형 분류는 없는 경로가 1건뿐이라 의미가 없어 내지 않았다. 새로 쓸 파일 필드는 `proposed_targets`뿐이고 경로가 아니다.
- 한계: 모델이 근거에 보인 경로만 인용했을 뿐이라는 뜻일 수 있다. 기존 `citation_recall`(정답 recall 0.797)과 별개 값이다.

## 판정하려면 필요한 것

1. b6cf54b 체크아웃의 `git ls-tree -r --name-only` 목록(mes_fe·mes_backend 아래), 또는
2. 스냅샷의 분석 manifest(DB `source_snapshot_files` 등) 경로 목록 내보내기. 서비스 DB에는 접속하지 않았다.

## 실행한 명령

- 실제 실행: python3 -I 로 JSON 읽기·집계(호출·DB·네트워크 없음), `citation_recall.py`·테스트는 실행하지 않음
- 미실행: pytest(추가한 코드 없음)
- 변경한 파일: 이 기록만
