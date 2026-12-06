# 기획 근거 골든셋 확장 (후속)

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 구현·측정 완료, 커밋만(push·PR 없음). 새 케이스는 **AI 초안, JS 검수 필요**
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-sonnet) — 케이스 작성, 평가 스크립트 확장, 측정, 기록
- 브랜치: `feat/knowledge-followup-golden` (PR #49 브랜치 `feat/knowledge-retrieval-api-spec-pack` 위)
- 배경: [저장소 지식 검색 기록](../2026-12-03-knowledge-retrieval/README.md)의 Q26 기준(채택 하이브리드), [PR3 기록](../2026-12-03-knowledge-retrieval/pr3-api-spec-pack.md)

## 목표와 완료 조건

골든셋이 28개라 하이브리드 채택 판정이 케이스 1~2개에 흔들린다. 공개 저장소 2개를 더해 판정 근거를 늘린다.

1. 새 저장소 2개(각 10~12케이스, 한국어 요청, `needs_graph` 표시), 정답은 고정 커밋 파일을 읽어 정하고 분석에서 빠지는 파일은 정답에서 뺀다.
2. 기존 28개는 수정하지 않고 `version`으로 구분한다.
3. 기존 28개와 확장 전체 각각 `keyword_graph`·`vector_graph`·채택 하이브리드(`hybrid_tests`)를 측정(무료)하고 Q26 기준을 판정한다.
4. 새 케이스 검수용 표를 남긴다. 제품 코드는 바꾸지 않는다.

## 변경

- `PRJ/scripts/knowledge_retrieval/golden.json`: 최상위 `version` 1 → 2, 저장소 `realworld`(gothinkster/spring-boot-realworld-example-app `ee17e31`, MIT)·`mall-tiny`(macrozheng/mall-tiny `a81ec47`(전체 SHA `a81ec4740a0c7c99a06ebffb43a14168beadffc3`), Apache-2.0) 추가, 케이스 24개 추가(각 `"version": 2`, `"review": "AI 초안, JS 검수 필요"`). 기존 케이스·저장소 항목의 내용은 그대로다(텍스트 diff는 추가만).
- `PRJ/scripts/knowledge_retrieval/evaluate.py`: 케이스의 `version`(없으면 1)을 검증하고 결과 행에 남기며, 버전이 둘 이상이면 요약에 `version:N` 범위를 추가한다. 전략·점수 계산은 그대로다.
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 버전 분할·검증 테스트 추가, 골든셋 형태 테스트를 version 2(기존 28개 유지, 추가 케이스는 version 2 + review 표시)에 맞춤.
- `PRJ/rules/backend.md`: 골든셋 구성 설명 한 줄 갱신.

## 케이스 설계와 정답 확인

- 정답 = 고정 커밋에서 요청을 구현할 때 확인·수정할 파일(기존 케이스와 같은 정의). 요청 구현에 필요한 호출 흐름을 `git show <sha>:<path>`로 컨트롤러·서비스·매퍼·XML·설정·보안 필터까지 직접 읽고 정했다. 모든 정답 경로는 해당 커밋에 존재함을 `git ls-tree`로 확인했고, 평가 실행에서 분석 manifest에 있는지(`unanalyzed`)도 확인했다.
- `needs_graph`: 진입점(컨트롤러·필터·설정)에서 서비스→매퍼→XML처럼 호출·참조 관계를 따라야 닿는 파일이 정답에 있으면 true, 한 파일(또는 같은 클래스·열거형 안)에서 끝나면 false. 24개 중 true 20, false 4(mall-01·07·12, real-12).
- 요청은 한국어로 쓰고 식별자·클래스 이름을 쓰지 않았다. mall-tiny 코드 주석은 중국어, realworld는 영어라 교차 언어 검색이다.
- 이미 구현돼 있는 동작(팔로우·즐겨찾기 중복 방지)은 코드를 읽고 케이스에서 뺐다.

### 분석 제외로 정답에서 뺀 파일 (제품 규칙 `exclusion()`)

| 저장소 | 파일 | 제외 사유 | 처리 |
| --- | --- | --- | --- |
| realworld | `src/main/resources/application.properties` (토큰 만료 설정) | `.properties`는 지원 확장자 아님(excluded_file_type) | real-04를 만료 설정 대신 토큰 검증 케이스로 설계 |
| realworld | `src/main/resources/schema/schema.graphqls` | `.graphqls` 미지원 | real-08 정답에서 제외 |
| realworld | `src/main/java/io/spring/application/data/ProfileData.java` | `data` 디렉토리가 제외 목록(excluded_directory) | real-11 정답에서 제거. 첫 측정에서 `unanalyzed`로 발견했고(1건), 정답만 고쳐 다시 측정했다 |
| mall-tiny | `sql/mall_tiny.sql`, 이미지, Dockerfile 등 | 파일 형식·민감 내용 규칙 | 정답에 쓰지 않음 |

- 크기 상한(40,000B)을 넘는 파일은 두 저장소에 없다. 분석된 파일 수: realworld 109, mall-tiny 95. 최종 측정에서 `unanalyzed` 0건, 전략 오류 0건.

## 측정

- 환경(무료, 유료 모델 호출 없음): 격리 pgvector(Compose 프로젝트 `studio-golden-eval`, 127.0.0.1:54351, tmpfs), Graphify 0.9.124(scratch venv), 로컬 Ollama `embeddinggemma`. 서비스 DB·`.env`·서비스 재시작은 쓰지 않았다. 명령: `evaluate.py --strategies keyword_graph,vector_graph,hybrid_tests`. 1회 측정 후 real-11 정답을 고쳐 1회 재측정(조정은 정답 제외 규칙 반영뿐, 전략·가중치 변경 없음). 아래는 재측정 값이다.
- 재현 확인: 기존 28개(version 1) 값이 이전 기록(Q43)과 같다. keyword_graph 0.025/0.060, vector_graph 0.688/0.649, hybrid_tests 0.679/0.779(recall@10/MRR).

| 범위 | 전략 | recall@5 | recall@10 | MRR |
| --- | --- | --- | --- | --- |
| 기존 28 (version 1) | keyword_graph | 0.006 | 0.025 | 0.060 |
| 기존 28 (version 1) | vector_graph | 0.451 | 0.688 | 0.649 |
| 기존 28 (version 1) | hybrid_tests (채택) | 0.538 | 0.679 | 0.779 |
| 전체(52) | keyword_graph | 0.003 | 0.058 | 0.055 |
| 전체(52) | vector_graph | 0.429 | 0.626 | 0.522 |
| 전체(52) | hybrid_tests (채택) | 0.554 | 0.675 | 0.696 |
| 추가 24 (version 2) | keyword_graph | 0.000 | 0.097 | 0.049 |
| 추가 24 (version 2) | vector_graph | 0.403 | 0.555 | 0.374 |
| 추가 24 (version 2) | hybrid_tests (채택) | 0.574 | 0.670 | 0.599 |
| repo:mall-tiny | keyword_graph | 0.000 | 0.111 | 0.041 |
| repo:mall-tiny | vector_graph | 0.493 | 0.604 | 0.410 |
| repo:mall-tiny | hybrid_tests (채택) | 0.604 | 0.674 | 0.454 |
| repo:realworld | keyword_graph | 0.000 | 0.083 | 0.057 |
| repo:realworld | vector_graph | 0.313 | 0.506 | 0.338 |
| repo:realworld | hybrid_tests (채택) | 0.543 | 0.667 | 0.744 |
| needs_graph | keyword_graph | 0.004 | 0.045 | 0.058 |
| needs_graph | vector_graph | 0.418 | 0.607 | 0.522 |
| needs_graph | hybrid_tests (채택) | 0.557 | 0.660 | 0.720 |

(저장소별 hybrid_tests recall@10 / MRR: studio 0.703 / 0.750, jpetstore 0.646 / 0.818, mall-tiny 0.674 / 0.454, realworld 0.667 / 0.744. `:no_rules`(규칙 파일 제외) 순위에서도 hybrid_tests는 수치가 같고, keyword_graph:no_rules는 전체 0.175/0.132(recall@10/MRR)로 여전히 훨씬 낮다.)

### hybrid_tests − vector_graph 케이스별 차이 (참고, 단순 부트스트랩 5,000회 95% 구간)

| 범위 | 지표 | 평균 차 | 95% 구간 | 승/무/패 |
| --- | --- | --- | --- | --- |
| 전체 52 | recall@10 | 0.048 | -0.040 ~ 0.137 | 15/26/11 |
| 전체 52 | MRR | 0.174 | 0.065 ~ 0.287 | 24/19/9 |
| 추가 24 | recall@10 | 0.115 | -0.014 ~ 0.253 | 9/12/3 |
| 추가 24 | MRR | 0.225 | 0.060 ~ 0.395 | 15/5/4 |
| mall-tiny 12 | MRR | 0.044 | -0.164 ~ 0.255 | 7/2/3 |
| realworld 12 | MRR | 0.407 | 0.210 ~ 0.612 | 8/3/1 |

## Q26 기준 판정

기준: (1) `keyword_graph`보다 recall@10·MRR이 명확히 높음, (2) `vector_graph`보다 MRR 높음, (3) recall@10이 `vector_graph`보다 0.03 넘게 낮지 않음.

| 기준 | 기존 28 | 확장 전체 52 | 추가 24만 |
| --- | --- | --- | --- |
| (1) keyword_graph 대비 | 0.679/0.779 ≫ 0.025/0.060 통과 | 0.675/0.696 ≫ 0.058/0.055 통과 | 0.670/0.599 ≫ 0.097/0.049 통과 |
| (2) vector_graph 대비 MRR | 0.779 > 0.649 통과 | 0.696 > 0.522 통과 | 0.599 > 0.374 통과 |
| (3) vector_graph 대비 recall@10 | 0.679 ≥ 0.658 통과 | 0.675 ≥ 0.596 통과(오히려 +0.048) | 0.670 ≥ 0.525 통과(+0.115) |

**판정: 확장 후에도 채택 구성은 Q26 기준을 모두 만족한다.** 기본값 켜짐을 유지해도 된다.

해석상 주의:
- MRR 우위는 확장 전체에서 구간이 0을 넘는다(0.065 ~ 0.287). 추가 24케이스에서도 마찬가지다.
- recall@10 우위(+0.048)는 구간이 0을 포함한다(-0.040 ~ 0.137). 하이브리드가 recall@10에서 `vector_graph`보다 낫다고는 말할 수 없고, "크게 낮지 않다"는 기준 (3)만 점추정으로 확인된다. 구간 하한(-0.040)은 −0.03보다 낮아 통계적으로 기준 (3)을 보장하지는 않는다.
- mall-tiny에서는 hybrid_tests MRR 0.454가 vector_graph 0.410와 구간상 구별되지 않는다(차 0.044). 중국어 주석·`Ums*` 이름 구조에서 한국어 요청의 첫 정답 순위가 낮다. realworld에서는 MRR이 뚜렷이 높다.
- keyword_graph는 한국어 요청과 영어·중국어 코드의 어휘가 겹치지 않아 새 저장소에서도 거의 0이다. 이 비교는 언어 불일치 영향이 크다.
- 정답은 한 사람(AI)의 판단으로 정했고 검수 전이다. 검수에서 정답이 바뀌면 위 수치를 다시 측정해야 한다.

## 검수용 표 (AI 초안, JS 검수 필요)

마지막 열은 hybrid_tests의 recall@10 / MRR(참고). 경로는 `src/main/java/com/macro/mall/tiny/`(mall-tiny, `modules/ums/` 생략) 또는 `src/main/java/io/spring/`(realworld) 기준이고 `.xml`·`.yml`은 `src/main/resources/` 아래다.

| 케이스 | needs_graph | 요청 | 정답 | 결과 |
| --- | --- | --- | --- | --- |
| mall-01 | false | 관리자가 로그인할 때 접속 IP뿐 아니라 접속한 브라우저 정보도 로그인 기록에 함께 남기고 싶어요. | `service/impl/UmsAdminServiceImpl.java`<br>`model/UmsAdminLoginLog.java` | 1.00 / 0.50 |
| mall-02 | true | 비밀번호를 바꿀 때 새 비밀번호가 기존 비밀번호와 같으면 거절하고 이유를 안내하고 싶습니다. | `controller/UmsAdminController.java`<br>`service/impl/UmsAdminServiceImpl.java` | 1.00 / 1.00 |
| mall-03 | true | 비활성화한 계정은 이미 발급된 로그인 토큰으로도 더 이상 API를 쓰지 못하게 막아 주세요. | `security/component/JwtAuthenticationTokenFilter.java`<br>`security/util/JwtTokenUtil.java`<br>`domain/AdminUserDetails.java`<br>`service/impl/UmsAdminServiceImpl.java` | 0.50 / 0.20 |
| mall-04 | true | 역할에 접근 권한 항목을 새로 배정하면 그 역할을 가진 사용자들의 저장된 권한 정보가 바로 갱신되게 하고 싶어요. | `controller/UmsRoleController.java`<br>`service/impl/UmsRoleServiceImpl.java`<br>`service/impl/UmsAdminCacheServiceImpl.java` | 0.67 / 0.50 |
| mall-05 | true | 화면에서 메뉴를 숨김 처리할 때 그 아래 하위 메뉴도 한꺼번에 숨겨지도록 해 주세요. | `controller/UmsMenuController.java`<br>`service/impl/UmsMenuServiceImpl.java` | 1.00 / 1.00 |
| mall-06 | true | 관리자 목록 검색에서 이름과 닉네임뿐 아니라 이메일로도 찾을 수 있게 해 주세요. | `controller/UmsAdminController.java`<br>`service/impl/UmsAdminServiceImpl.java` | 0.50 / 0.33 |
| mall-07 | false | 로그인 없이 접근할 수 있는 주소 목록에 상태 확인용 주소를 하나 더 추가하고 싶어요. | `application.yml` | 0.00 / 0.08 |
| mall-08 | true | 로그인 토큰의 유효 기간을 7일에서 1일로 줄이고 설정 한 곳에서 바꿀 수 있게 하고 싶습니다. | `application.yml`<br>`security/util/JwtTokenUtil.java` | 0.50 / 0.50 |
| mall-09 | true | 권한이 없는 사용자가 접근했을 때 돌려주는 안내 문구와 응답 내용을 더 친절하게 바꾸고 싶어요. | `security/component/DynamicAccessDecisionManager.java`<br>`security/component/RestfulAccessDeniedHandler.java`<br>`common/api/ResultCode.java` | 0.67 / 0.25 |
| mall-10 | true | 자원 분류를 삭제할 때 그 분류에 속한 자원이 남아 있으면 삭제를 막고 이유를 알려 주세요. | `controller/UmsResourceCategoryController.java`<br>`service/UmsResourceCategoryService.java`<br>`service/impl/UmsResourceCategoryServiceImpl.java`<br>`service/impl/UmsResourceServiceImpl.java` | 0.75 / 0.33 |
| mall-11 | true | 사용자 정보를 임시 저장해 두는 시간을 24시간에서 1시간으로 줄이고 싶어요. | `application.yml`<br>`service/impl/UmsAdminCacheServiceImpl.java` | 0.50 / 0.50 |
| mall-12 | false | 입력값 검증에 실패했을 때 응답 코드가 404로 나가는데 400으로 바꾸고 싶습니다. | `common/api/ResultCode.java` | 1.00 / 0.25 |
| real-01 | true | 글 목록 조회에서 태그나 작성자뿐 아니라 제목에 들어간 단어로도 글을 검색할 수 있게 해 주세요. | `api/ArticlesApi.java`<br>`application/ArticleQueryService.java`<br>`infrastructure/mybatis/readservice/ArticleReadService.java`<br>`mapper/ArticleReadService.xml` | 0.75 / 0.50 |
| real-02 | true | 글을 삭제하면 그 글에 달린 댓글, 즐겨찾기, 태그 연결 정보도 함께 정리되게 하고 싶어요. | `infrastructure/repository/MyBatisArticleRepository.java`<br>`infrastructure/mybatis/mapper/ArticleMapper.java`<br>`mapper/ArticleMapper.xml`<br>`mapper/CommentMapper.xml`<br>`mapper/ArticleFavoriteMapper.xml` | 0.20 / 0.10 |
| real-03 | true | 내 정보를 수정할 때 비밀번호를 바꾸면 암호화되어 저장되도록 고쳐 주세요. | `api/CurrentUserApi.java`<br>`application/user/UserService.java`<br>`core/user/User.java` | 1.00 / 1.00 |
| real-04 | true | 로그인 토큰을 확인할 때 만료된 경우와 위조된 경우를 구분해서 처리하고 싶습니다. | `infrastructure/service/DefaultJwtService.java`<br>`core/service/JwtService.java`<br>`api/security/JwtTokenFilter.java` | 1.00 / 1.00 |
| real-05 | true | 글에 달린 댓글 목록도 한 번에 전부 주지 말고 쪽수를 나눠서 가져오게 해 주세요. | `api/CommentsApi.java`<br>`application/CommentQueryService.java`<br>`infrastructure/mybatis/readservice/CommentReadService.java`<br>`mapper/CommentReadService.xml` | 0.75 / 1.00 |
| real-06 | true | 작성자가 아닌 사람이 글이나 댓글을 고치거나 지우려 할 때 거부 이유를 응답에 담아 주세요. | `api/exception/NoAuthorizationException.java`<br>`api/exception/CustomizeExceptionHandler.java`<br>`api/ArticleApi.java`<br>`api/CommentsApi.java` | 0.75 / 1.00 |
| real-07 | true | 태그 목록을 글이 많이 달린 순서로 보여주고 상위 몇 개만 가져올 수 있게 하고 싶어요. | `api/TagsApi.java`<br>`application/TagsQueryService.java`<br>`infrastructure/mybatis/readservice/TagReadService.java`<br>`mapper/TagReadService.xml` | 1.00 / 1.00 |
| real-08 | true | 외부 클라이언트용 그래프 조회에서도 제목 단어로 글을 검색할 수 있게 해 주세요. | `graphql/ArticleDatafetcher.java`<br>`application/ArticleQueryService.java`<br>`infrastructure/mybatis/readservice/ArticleReadService.java`<br>`mapper/ArticleReadService.xml` | 0.75 / 1.00 |
| real-09 | true | 이미 쓴 글을 고칠 때 제목과 본문뿐 아니라 태그도 바꿀 수 있게 하고 싶습니다. | `application/article/UpdateArticleParam.java`<br>`application/article/ArticleCommandService.java`<br>`core/article/Article.java`<br>`infrastructure/repository/MyBatisArticleRepository.java`<br>`mapper/ArticleMapper.xml` | 0.80 / 1.00 |
| real-10 | true | 회원가입할 때 이메일 중복 검사를 대소문자 구분 없이 하도록 바꾸고 싶어요. | `application/user/DuplicatedEmailValidator.java`<br>`infrastructure/repository/MyBatisUserRepository.java`<br>`mapper/UserMapper.xml` | 0.33 / 0.33 |
| real-11 | true | 다른 사용자의 프로필을 볼 때 그 사람을 팔로우하는 사람 수도 같이 보여주고 싶습니다. | `application/ProfileQueryService.java`<br>`infrastructure/mybatis/readservice/UserRelationshipQueryService.java`<br>`mapper/UserRelationshipQueryService.xml` | 0.67 / 1.00 |
| real-12 | false | 글을 쓸 때 제목이 비어 있으면 나오는 오류 문구를 바꾸고 싶어요. | `application/article/NewArticleParam.java` | 0.00 / 0.00 |

검수할 때 볼 점: 정답이 너무 넓거나 좁은지(특히 mall-03·mall-10·real-02·real-06은 구현 방식에 따라 파일이 달라질 수 있음), `needs_graph` 분류, 요청 문장이 자연스러운 업무 요청인지.

## 검증

| 구분 | 명령 | 결과 |
| --- | --- | --- |
| 실행 | `PRJ/backend`: `uv run --frozen pytest ../scripts/tests/test_knowledge_retrieval.py -q` | 11 passed (변경 후) |
| 실행 | `PRJ/backend`: `uv run --frozen pytest ../scripts/tests -q` | 25 passed |
| 실행 | `PRJ/backend`: `uv run --frozen python ../scripts/check_contracts.py` | 계약 4개·예시 4개 확인 |
| 실행 | `PRJ`: `docker compose -p studio-golden-test --profile test run --build --rm test` (격리 `studio_test`) | 469 passed, 4 skipped(opt-in) |
| 실행(실측, 무료) | `evaluate.py` 2회(격리 pgvector 54351, 실제 Graphify·Ollama) | 위 수치, 케이스 오류 0, `unanalyzed` 0(재측정) |
| 미실행 | opt-in `test_source_knowledge`·프론트 build·E2E | 제품 코드·프론트를 바꾸지 않아 실행하지 않음 |
| 미실행 | 유료 모델 호출 | 해당 없음 |

## 인계

- 변경 범위는 평가 데이터·스크립트·테스트·문서뿐이다. 제품 코드는 바꾸지 않았다.
- JS가 검수 표를 확인해 정답·`needs_graph`를 확정한다. 정답을 바꾸면 `review` 표시를 정리하고 같은 명령으로 재측정한다.
- 남은 질문: (1) 케이스를 더 늘려 recall@10 구간을 좁힐지, (2) mall-tiny류(영어/중국어 코드·한국어 요청)에서 MRR 개선이 필요한지, (3) 새 케이스를 기본 골든셋으로 확정하기 전 JS 검수 완료를 병합 조건으로 둘지.
