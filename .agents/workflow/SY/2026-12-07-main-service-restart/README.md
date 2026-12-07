# main 반영 서비스 재시작

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI: Codex, 현재 main 이미지 빌드·서비스 재생성·상태 확인. 하위 에이전트 없음.
- 요청·목표: main pull 후 서비스를 내렸다 올려 현재 소스를 반영한다.
- 완료 조건: planning-studio-supabase 8개 서비스 실행, 웹 5178/API 8014/원본 UI 5191 응답, 기존 영속 볼륨과 Supabase/live/OpenAI gpt-6-luna 유지.
- 기준: main 2790eea. 다른 Compose 프로젝트, 환경/모델/DB migration/사용자 데이터는 변경하지 않는다.
- 근거: root/PRJ AGENTS, .agent-local.md, Makefile, PRJ/rules/infra.md와 실제 Compose 실행 목록. 변경 소스는 main의 로그인 버튼 revert를 포함한다.

## 계획

1. 기존 서비스의 health·설정·영속 볼륨 연결을 확인하고 현재 main 이미지를 빌드한다.
2. 같은 Compose 프로젝트만 down 후 새 이미지로 up한다. 볼륨 삭제와 migration은 실행하지 않는다.
3. 8개 서비스·HTTP·모델과 영속 볼륨 연결을 확인한다. 이 기록 외 제품 코드·설정과 Git 원격은 수정하지 않는다.

## 검증

- 시작 전: 8개 running, API health ok/database ready/Supabase/live/OpenAI gpt-6-luna.
- main 2790eea의 API/worker/web/원본 UI 준비 이미지 7개 빌드 성공. 웹 TypeScript/Vite build 통과(6.09초). 모델 설정 준비 명령이나 migration은 실행하지 않았다.
- 같은 Compose 프로젝트·env-file·4개 overlay로 down 후 up --no-build --detach --wait --wait-timeout 120 성공(종료 코드 0). 8개 서비스 running, API healthy.
- docker inspect로 시작 전후 8개 서비스의 영속 volume 연결이 동일함을 비교했다. 볼륨 삭제 옵션은 사용하지 않았다.
- localhost:5178 웹 HTTP 200, localhost:8014/health 및 웹 경유 /health는 ok/database ready/Supabase/live/OpenAI gpt-6-luna 유지.
- localhost:5191의 기존 MES preparation 298cc76b-a2f4-4c28-bc71-6e099cb9cb25/index.html HTTP 200.
- 서비스 재시작/빌드만 수행했다. 다른 Compose 프로젝트, 원격 Git, 사용자 DB 데이터·설정은 변경하지 않았다. backend/E2E와 실제 모델 검사는 재실행하지 않았다.

## 결과·인계

- 현재 main을 반영해 서비스 재시작 완료. 접속 주소 http://localhost:5178/.
- 모델·인증·영속 볼륨을 유지했다. 작업 공간은 main에 두고 재시작 기록/인덱스만 로컬 변경으로 남긴다. 추가 commit/push/PR은 수행하지 않는다.
