# 사람 평가 블라인드 시트 수정

- 담당: JS
- 요청·목표: 12-09 사람 평가 전에 블라인드 시트 문제를 고친다. 시트가 원 아이디어와 수정 전 산출물을 보여주지 않았고, 매핑 파일이 시트와 같은 디렉토리에 있었다(`PRJ/docs/human-evaluation-criteria.md` §0, 발표 계획의 남은 위험).
- 완료 조건: 시트에 아이디어·수정 요청·수정 전·수정 후(edge, 예외·검수 조건 포함)가 나온다. 실패는 실패로 표시한다. 매핑은 평가자용 디렉토리와 분리된다. 출처 문자열이 시트에 없다.

## 변경

- `PRJ/scripts/compare_baseline.py`
  - `render`: 검수 조건, 기능 예외, 흐름 연결을 추가했다. PRD 제목은 뺐다. Studio 산출물의 PRD 제목이 평가 프로젝트 이름("Luna 평가 · reading-1")이라 출처가 드러났다.
  - `blind_sheet`: 실행마다 원 아이디어를 보여준다. 후보마다 수정 요청 문장, 수정 전·수정 후를 보여준다. 수정 실패 시 수정 전 결과로 대체하던 분기를 없앴다.
  - `main`: `--sheet-dir`(기본 `docs/comparison-evaluation/blind-sheet/`)에는 시트만 쓴다. 필수 `--private-dir`에 매핑과 Studio 검토 시트를 쓴다. 두 디렉토리가 겹치면 거부한다.
- 테스트: `PRJ/scripts/tests/test_compare_baseline.py` (새 동작 테스트 추가, 먼저 실패 확인)
- 문서: `PRJ/docs/comparison-evaluation-plan.md`, `PRJ/rules/backend.md`, `PRJ/docs/human-evaluation-criteria.md`
- 구현은 dev-sonnet 에이전트가 했다. PRD 제목 노출과 수정 요청 없음 문구는 메인 세션이 실제 시트를 확인한 뒤 고쳤다.

## 검증

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `cd PRJ/backend && uv run --frozen pytest ../scripts/tests -q` | 107 passed | 실제 실행(mock) |
| `compare_baseline.py blind-sheet --seed 20261209 --sheet-dir <scratch>/rater --private-dir <scratch>/private` | 6실행 × 후보 2, 시트에 studio·baseline·luna·gpt·openai·블록 id 문자열 없음 | 실제 저장 기록으로 생성(유료 호출·DB 없음) |

## 인계

- 남은 노출: 산출물 형식 자체(Studio의 PRD 섹션 구성, 기준선의 수정 실패 패턴)로 출처를 짐작할 수 있다. 시트로는 가릴 수 없어 평가 한계로 적는다.
- 채점 항목: JS 결정으로 §3.2의 E1~E5 5개로 늘렸다(후속 PR). 새 2개(요청 외 변경 없음·구체성)는 사전 합격 기준에 없어서 따로 보고한다. 수정 결과가 없으면 요청 외 변경 없음은 1점.
- 수요일 평가 전 시트 생성: 평가자에게 줄 디렉토리와 다른 곳을 `--private-dir`로 준다.
