# make up에 임베딩 준비 추가

- 담당 JS · 2026-12-01 (Asia/Seoul)
- 목표: 팀원이 각자 Ollama를 설치하면 `make up`만으로 지식 인덱스까지 같은 설정으로 실행한다. 팀원은 Windows WSL을 사용한다.
- 완료 조건: 장비별 Compose 파일 없이 API·worker가 같은 설정을 사용한다. Ollama를 사용할 수 없으면 원인을 안내하고, 실행 중인 서비스는 바꾸지 않는다. linux/amd64에서도 Graphify를 사용할 수 있다.

1. 공용 설정을 `infra/dev.compose.yaml`로 옮긴다. 검증: 주소가 없을 때와 비었을 때의 Compose 설정.
2. 서비스 시작 전에 Ollama와 모델을 준비한다. 검증: 자동 테스트, 실제 다운로드, 연결 실패.
3. amd64 이미지와 `make up`을 확인하고 WSL 안내를 작성한다.

## 결정

- 사용자가 Compose로 Ollama를 실행하는 대신 각자 설치하기로 결정했다.
- 장비마다 다른 값은 주소뿐이므로 `.env`의 `SOURCE_EMBEDDING_URL`로 바꾼다. `local.compose.yaml`과 이를 읽는 Makefile 조건은 제거했다.
- WSL 터미널과 컨테이너의 `localhost`는 다르므로 worker와 같은 설정의 컨테이너에서 확인한다. Ollama 명령 대신 HTTP API를 사용해 운영체제별 분기를 두지 않는다.
- 같은 DB에서 모델 가중치가 다르면 오류 없이 검색 결과가 부정확해질 수 있다. 그래서 모델 이름과 digest를 함께 확인한다. `latest`의 digest가 바뀌면 새 장비의 `make up`이 멈추며, 이때 팀에서 기준 모델을 다시 정해야 한다.

## 검증과 인계

- `make test`(격리 DB, mock)는 400개 통과, 1개 건너뜀이다. 새 테스트는 로컬 HTTP 서버로 모델 다운로드, 다운로드 오류, digest 불일치, 임베딩 실패와 연결 실패를 확인한다.
- macOS에서 모델이 없는 별도 Ollama를 실행해 실제 다운로드를 확인했다. 첫 실행은 70초, 두 번째는 1초가 걸렸다.
- Ollama에 연결할 수 없는 주소로 `make up`을 실행하면 안내를 출력하고 실패했다. 실행 중이던 컨테이너의 ID는 바뀌지 않았다.
- macOS의 정상 `make up`에서 API·worker의 설정과 임베딩, 검색 함수, 서비스 응답을 확인했다.
- 에뮬레이션한 linux/amd64 이미지를 빌드했다. 네트워크를 차단하고 Java·TSX·SQL·MyBatis 예제의 그래프 생성을 확인했다.
- 실제 Windows와 WSL에서는 실행하지 않았다. Docker Desktop과 WSL Docker Engine의 연결 안내는 실제 장비에서 확인해야 한다. E2E도 실행하지 않았다.
