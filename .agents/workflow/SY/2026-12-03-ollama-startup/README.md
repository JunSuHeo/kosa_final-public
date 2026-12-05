# Ollama 설치 및 로컬 실행

- 날짜: 2026-12-03 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI: Codex 단독
- 목표: infra.md에 따라 Ollama를 준비하고 make up 실행.
- 완료 조건: 임베딩 digest·응답 검사 통과, 앱 health 및 API/worker 설정 일치.
- 변경 범위: 사용자 계정 Ollama 설치·서비스, 로컬 앱 재기동. DB migration·모델 공급자 변경 없음.

## 근거와 계획

- PRJ/rules/infra.md, Makefile, backend/app/prepare_embedding.py, 공식 Ollama Linux 설치 안내 확인.
- WSL Docker Engine, 브리지 172.17.0.1, systemd 사용자 서비스 사용 가능.
- sudo 비밀번호가 필요하여 공식 배포 파일을 사용자 경로에 설치한다.
- 공식 배포 파일 다운로드·압축 해제 → 사용자 서비스 → make up → 상태 확인.
- 이전 make up은 Ollama 연결 실패로 종료했으며 기존 앱은 유지되었다.

## 변경과 실행 결과

- 공식 Ollama 0.40.19 Linux 배포 파일을 `/home/ubuntu/.local/opt/ollama`에 설치하고 `.local/bin/ollama` 링크를 생성했다.
- 사용자 서비스 `/home/ubuntu/.config/systemd/user/ollama.service`를 enable/start했다. `OLLAMA_HOST=172.17.0.1:11434`, 전체 인터페이스 바인딩 없음. 시스템 전역 설치 대신 사용자 서비스로 실행한다.
- `make up`에서 embeddinggemma:latest 다운로드, 팀 지정 digest와 실제 임베딩 응답 검사가 통과했다.
- 첫 앱 갱신에는 동일 이름 컨테이너 충돌이 발생했다. 소유·설정·상태를 확인한 후 재실행했고 최종 make up은 종료 코드 0.
- 최종 API/worker/web healthy, 웹 5178 HTTP 200, API 8014 health ok/database ready.
- API와 worker의 Graphify 경로·임베딩 주소·모델 일치, API 컨테이너에서 실제 768차원 벡터 확인.
- 최종 서비스의 기존 환경 파일이 지정하는 대화 모델은 openai/gpt-6-luna, AI_MODE=live다. 이 작업에서 모델 환경 파일은 수정하지 않았다. 과거 gpt-6.1-sol 검증 결과와 현재 실행 모델을 구분한다.
- 제품 코드·DB migration·저장소 재분석은 수행하지 않았다. 브라우저 로그인·기획 생성의 전체 동작 검증은 미실행이다.

## 결과·인계

- 접속: http://localhost:5178/ 및 http://localhost:8014/docs
- 재실행: 저장소 루트 `make up`.
- Ollama 상태: `systemctl --user status ollama.service`; 필요 시 `systemctl --user start ollama.service`.
- 모델 경로: `/home/ubuntu/.ollama/models`; 서비스는 사용자 systemd 세션 기준 자동 시작이다.
- 공식 수동 설치 근거: https://docs.ollama.com/linux
