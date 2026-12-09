# JS 작업 기록

JS가 AI와 진행한 작업의 계획·판단 요약·변경·검증·인계를 기록한다. 공통 형식과 템플릿은 [workflow 기록 규칙](../README.md)을 따른다.

- 새 작업: `.agents/workflow/JS/YYYY-MM-DD-작업명/README.md`
- 작업을 만들면 아래 목록에 연결한다.
- 공동 작업은 대표 담당자의 기록과 서로 링크하고 담당 범위를 명시한다.

## 작업 목록

- [MES 하위 코딩 평가](2026-12-09-mes-downstream-eval/README.md)
- [유료 지표 4묶음 측정(수정 보존·역할 검토 토큰·끝까지 시간·PDF 분석)](2026-12-09-paid-metrics/README.md)
- [게시 업무 대화 시작의 게시 모델 일치 검사 제거](2026-12-09-drop-publication-model-check/README.md)
- [동결본 야간 검증(회귀·검색 재현·하위 코딩 평가·인용 recall)](2026-12-09-overnight-eval/README.md)
- [사람 평가 블라인드 시트 수정](2026-12-08-human-eval-blind-sheet/README.md)
- [골든셋 v4: 웹 저장소 27개로 코드 검색 비교 확장](2026-12-08-retrieval-golden-v4/README.md)
- [같은 커밋 새로고침이 원본 UI 준비를 새로 만들지 않게 수정](2026-12-07-native-refresh-noop/README.md)
- [원본 UI 번들 내보내기·가져오기](2026-12-07-native-ui-bundle-transfer/README.md)
- [코드 그래프 시각화 탭](2026-12-07-code-graph-view/README.md)
- [로그인 버튼 빨간색 변경 원복](2026-12-07-revert-login-button-red/README.md)
- [화면 시안을 원본 저장소 UI로 렌더링](2026-12-06-source-ui-runtime/README.md)
- [프로젝트 개선점 전체 스캔](2026-12-06-improvement-scan/README.md)
- [하위 코딩 평가 사전 등록과 단독 LLM 문서 생성기](2026-12-06-downstream-coding-eval/README.md)
- [연결 오류 정리 작업의 같은 질문 반복 수정](2026-12-06-repair-question-loop/README.md)
- [자동 보정이 비운 산출물을 원래 값으로 유지](2026-12-06-repair-keeps-parts/README.md)
- [저장소 지식 인덱스](2026-12-01-source-knowledge/README.md)
- [저장소 지식 검색 평가 기반 (PR1)](2026-12-03-knowledge-retrieval/README.md)
- [저장소 지식 검색 후속 작업](2026-12-04-knowledge-followups/README.md)
- [기획 근거 검색 지연 재측정](2026-12-05-retrieval-latency-remeasure/README.md)
- [최종 발표 준비 계획과 하위 코딩 평가](2026-12-06-final-presentation-plan/README.md)
- [make up에 임베딩 준비 추가](2026-12-01-make-up-embedding/README.md)
- [Studio vs 단독 LLM 비교 평가 하네스](2026-12-02-studio-vs-llm-comparison/README.md)
- [역할 검토 상태 폴링 백오프](2026-12-02-polling-backoff/README.md)
- [API 명세 정적 경로 확인 문구 보정](2026-12-02-api-route-wording/README.md)
- [임시 저장 실패 표시와 요청 ID 유지](2026-12-02-draft-save-failure/README.md)
- [문서 동기화(폴링·API 문구·임시 저장·불일치 교정)](2026-12-02-docs-sync/README.md)

- [병합 후 로컬 main 갱신 규칙](2026-12-01-post-merge-main/README.md)
- [공용 Superpowers 스킬 제거](2026-12-01-remove-superpowers/README.md)
- [업무 연결에서 GitHub 인증](2026-11-25-github-source-connection/README.md)
- [기획실 진행 표시 갱신 수정](2026-11-28-studio-progress-polling/README.md)

- [Studio 현업 사용성 개선](2026-11-28-studio-usability/README.md)
- [개발자 역할·프로젝트 기획 공유·API 명세](2026-11-30-developer-api-spec/README.md)
- [Wireframes 병합 오류 수정](2026-11-30-wireframes-merge-fix/README.md)
- [로컬 업무 연결 준비 점검](2026-12-07-local-business-connection-prep/README.md)
- [성능 개선 지점과 반복 평가 지표 조사](2026-12-07-perf-metrics-scan/README.md)
- [코드 검색 평가지표와 골든셋 v3](2026-12-07-retrieval-golden-v3/README.md)
- [임베딩 모델 비교](2026-12-07-retrieval-embedding-models/README.md)
- [기능 카드 검색과 로컬 LLM 선택](2026-12-07-retrieval-feature-cards/README.md)
- [검색 설정 실험과 LLM 파일 찾기 비교](2026-12-07-retrieval-tuning-llm-compare/README.md)
- [놓친 정답 원인 확정과 LLM 선택 융합 규칙 조정](2026-12-08-retrieval-miss-fusion/README.md)
- [파일 내용 재정렬 측정](2026-12-08-retrieval-content-rerank/README.md)
- [재정렬 후보 40개 측정](2026-12-08-retrieval-rerank-top40/README.md)
- [재정렬 2회 합치기 측정](2026-12-08-retrieval-rerank-twice/README.md)
- [검토 근거 Playwright 테스트 기대값 갱신](2026-12-09-fix-role-review-evidence-tests/README.md)
- [무료 지표 5종 측정](2026-12-09-free-metrics/README.md)
- [현업 페르소나 사용성 테스트(시뮬레이션)](2026-12-09-persona-usability-test/README.md)
- [고정 모델 설정 일괄 변경과 스택 재기동](2026-12-09-model-pin-reset/README.md)
- [기획 worker 여러 개 실행과 역할 검토 동시 실행](2026-12-09-worker-replicas/README.md)
- [API 명세 탭을 다른 기획 탭과 같은 문서 형태로 정리](2026-12-09-api-spec-layout/README.md)
- [현업 화면에 IT 질문 답변 카드 추가](2026-12-09-planner-handoff-questions/README.md)
- [원본 UI 화면 로딩 지연 개선](2026-12-09-native-ui-load-speed/README.md)
- [원본 UI / 화면 시안 토글 색상 정리](2026-12-09-segmented-light/README.md)