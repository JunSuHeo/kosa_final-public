# API 경로 확인 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** AI가 기존 API라고 한 항목의 메서드와 전체 경로를 Spring MVC, Spring Boot, FastAPI 코드에서 정적으로 확인한다.

**Architecture:** 프레임워크별 추출기가 저장된 파일에서 확실한 경로만 공통 `Route`로 반환한다. 공통 비교기는 메서드, 정규화한 경로, AI가 인용한 파일을 비교한다. 추출할 수 없는 코드는 명세를 실패시키지 않고 미확인으로 남긴다.

**Tech Stack:** Python 3.12 `ast`·`xml.etree.ElementTree`, tree-sitter 0.27.0, tree-sitter-java 0.23.5, pytest

**Spec:** [design.md](../design.md). 계획과 설계를 함께 읽는다. [실행 순서와 공통 명령](README.md)도 적용한다.

## Global Constraints

- 기존 `/api/projects`는 작성자 전용으로 유지한다. `Snapshot`과 기존 작성자 API 응답은 바꾸지 않는다.
- 인증 실패 401, 권한 부족 403, 없거나 배정되지 않은 리소스는 동일한 404, 상태 충돌 409.
- mock 인증은 역할·권한 검사를 생략하고 배정만 검사한다. 역할 검사는 `auth_server` fixture로 테스트한다.
- 서비스 DB·live 모델·실제 배포를 사용하지 않는다. 비밀값과 비공개 코드를 fixture에 넣지 않는다.
- 먼저 2단계를 완료한다. 구현 순서는 Spring MVC → Spring Boot → FastAPI다.
- 네트워크, AI, 프로세스 실행, 대상 코드 import·빌드를 사용하지 않는다. 입력은 `analysis.files`뿐이다.
- 확실하지 않으면 확인하지 않는다. 테스트 코드, 구문 오류 파일, 동적 값, 빠진 설정은 확인 근거로 쓰지 않는다.
- `.properties`를 분석 대상에 추가하지 않고, 파일 상한도 바꾸지 않는다.


## Review Focus

1. 패키지 이름의 앞부분만 같은 경우(`com.a`와 `com.ab`): 같은 패키지로 보지 않는다 (Task 2, 3).
2. 부모 클래스의 경로를 물려받을 수 있는 Spring 컨트롤러: 확인하지 않는다 (Task 2).
3. Spring XML 설정이 서로를 import하는 경우: 멈추지 않고 미확인으로 처리한다 (Task 2).
4. FastAPI에서 router를 연결한 뒤 추가한 경로: 확인하지 않는다 (Task 4).
5. 한 프레임워크의 분석이 실패한 경우: 다른 프레임워크의 확인 결과는 유지한다 (Task 1).


---

## File Structure

모두 `PRJ/backend/app/route_verification/` 아래에 둔다.

- `model.py`: 공통 `Route`, 경로 정규화, 비교
- `java_source.py`: Java 구문과 컨트롤러 추출. Spring MVC와 Boot가 함께 사용
- `spring_mvc.py`, `spring_boot.py`, `fastapi.py`: 앱 등록과 전체 경로 계산
- `__init__.py`: 추출기 실행과 확인 결과 생성

### Task 1: 공통 경로 비교

**Files:**
- Modify: `PRJ/backend/app/route_verification/__init__.py`, `PRJ/backend/app/route_verification/model.py`, `PRJ/backend/tests/test_api_specs.py`(`routes.v0` 기대값), `PRJ/backend/tests/test_api_spec_schema.py`(`unsupported_framework` 기대값)
- Create: `PRJ/backend/tests/test_route_verification.py`

**Interfaces:**
- Consumes: `RouteCheck`, `normalize_path`
- Produces:
  - `@dataclass(frozen=True) Route(framework: Literal["spring_mvc", "spring_boot", "fastapi"], app: str, methods: frozenset[str] | None, path: str, file: str, start_line: int, end_line: int)`. `methods=None`은 제한 없음
  - `Extractor = Callable[[dict[str, str]], list[Route]]`; `EXTRACTORS: tuple[Extractor, ...]`. 이 작업에서는 빈 튜플
  - `match_route(method: str, path: str, cited_files: set[str], routes: list[Route]) -> RouteCheck`
  - `VERIFIER_VERSION = "routes.v1"`; 기존 `verify_routes` 시그니처 유지

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_route_verification.py`

```python
import pytest
from app import route_verification
from app.route_verification.model import Route, match_route

def found(**changes):
    return Route(**{"framework": "spring_boot", "app": "a", "methods": frozenset({"GET"}), "path": "/items/{itemId}", "file": "Api.java", "start_line": 3, "end_line": 5, **changes})

@pytest.mark.parametrize("method,path,cited,routes,reason", [
    ("GET", "/items/{id}", {"Api.java"}, [found()], None),
    ("POST", "/items/{id}", {"Api.java"}, [found(methods=None)], None),
    ("POST", "/items/{id}", {"Api.java"}, [found()], "not_found"),
    ("GET", "/items/{id}/", {"Api.java"}, [found()], "not_found"),
    ("GET", "/items/{id}", {"Other.java"}, [found()], "uncited_file"),
    ("GET", "/items/{id}", {"Api.java"}, [found(), found(app="b")], "ambiguous_app"),
    ("GET", "/items/{id}", {"Api.java"}, [found(), found(app="b", file="Other.java")], None),
])
def test_match(method, path, cited, routes, reason):
    result = match_route(method, path, cited, routes)
    assert (result["status"], result["reason"]) == ("unconfirmed" if reason else "confirmed", reason)
    if not reason:
        assert result["declarations"] == [{"path": "Api.java", "start_line": 3, "end_line": 5}]
        assert result["any_method"] is (routes[0].methods is None)
        assert result["config_prefix_excluded"] is True

def test_modify_uses_current_and_other_extractors_survive(monkeypatch):
    def broken(files):
        raise RecursionError("test")
    monkeypatch.setattr(route_verification, "EXTRACTORS", (broken, lambda files: [found()]))
    endpoint = {"id": "api-1", "action": "modify", "method": "POST", "path": "/new", "current": {"method": "GET", "path": "/items/{id}"},
                "evidence": [{"evidence_id": "code-1", "quote": "x"}]}
    context = {"evidence": [{"id": "code-1", "path": "Api.java"}]}
    value = {"endpoints": [endpoint, {**endpoint, "id": "api-2", "action": "create", "current": None, "evidence": []}]}
    result = route_verification.verify_routes(value, context, {})
    assert set(result) == {"api-1"} and result["api-1"]["status"] == "confirmed"
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_route_verification.py`
Expected: FAIL — `Route`와 `match_route`가 없음

- [ ] **Step 3: 구현한다**

- 메서드와 경로가 맞는 선언 → 인용한 파일의 선언 → 앱이 하나인지 순으로 확인한다. 실패한 첫 단계의 `reason`을 반환한다. 추출 결과가 하나도 없으면 `not_found`다.
- `config_prefix_excluded`는 `spring_boot`와 `fastapi`에서 `True`다. 추출기는 하나씩 예외 처리하고, 로그에는 추출기 이름과 예외 종류만 남긴다. 2단계 테스트의 기대값도 바꾼다. worker 버전은 `routes.v1`, `verify_routes`의 reason은 `not_found`다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_route_verification.py`
Expected: PASS. 이어서 `PYTEST tests/test_api_spec_schema.py tests/test_api_specs.py` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend
git commit -m "feat: match verified API routes" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 2: Spring MVC XML

**Files:**
- Modify: `PRJ/backend/pyproject.toml`, `PRJ/backend/uv.lock`, `PRJ/backend/app/route_verification/__init__.py`
- Create: `PRJ/backend/app/route_verification/java_source.py`, `PRJ/backend/app/route_verification/spring_mvc.py`, `PRJ/backend/tests/test_spring_mvc_routes.py`

**Interfaces:**
- Consumes: `Route`
- Produces:
  - `JavaMapping(methods: frozenset[str] | None, path: str, start_line: int, end_line: int, response: Literal["body", "json_view", "unknown"])`
  - `JavaController(module: str, package: str, file: str, mappings: tuple[JavaMapping, ...])`
  - `BootApp(module: str, package: str, scan_packages: tuple[str, ...], file: str)`
  - `JavaIndex(controllers: tuple[JavaController, ...], boot_apps: tuple[BootApp, ...], unsafe_boot_modules: frozenset[str])`. 모두 frozen dataclass
  - `read_java(files: dict[str, str]) -> JavaIndex`; `package_contains(base: str, package: str) -> bool`
  - `extract_spring_mvc(files: dict[str, str]) -> list[Route]`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_spring_mvc_routes.py`

```python
import pytest
from app.route_verification.spring_mvc import extract_spring_mvc

JAVA = "shop/src/main/java/com/a/ItemController.java"
WEB = "shop/src/main/webapp/WEB-INF/web.xml"
MVC = "shop/src/main/webapp/WEB-INF/app-servlet.xml"
IMPORTS = "package com.a;\nimport org.springframework.stereotype.Controller;\nimport org.springframework.web.bind.annotation.*;\nimport org.springframework.web.servlet.ModelAndView;\n"
CONTROLLER = IMPORTS + '@Controller @RequestMapping("/items") public class ItemController { @GetMapping("/{id}") @ResponseBody public String get() { return "x"; } }'

def web(pattern="/", config=""):
    return f'''<web-app><servlet><servlet-name>app</servlet-name><servlet-class>org.springframework.web.servlet.DispatcherServlet</servlet-class>{config}</servlet>
<servlet-mapping><servlet-name>app</servlet-name><url-pattern>{pattern}</url-pattern></servlet-mapping></web-app>'''

def mvc(body='<context:component-scan base-package="com.a"/><mvc:annotation-driven/>'):
    return f'''<beans xmlns="http://www.springframework.org/schema/beans" xmlns:context="http://www.springframework.org/schema/context" xmlns:mvc="http://www.springframework.org/schema/mvc">{body}</beans>'''

def routes(java=CONTROLLER, web_xml=None, mvc_xml=None, **extra):
    files = {JAVA: java, WEB: web_xml or web(), MVC: mvc_xml or mvc(), **extra}
    return [(r.methods, r.path) for r in extract_spring_mvc(files)]

GET = frozenset({"GET"})

@pytest.mark.parametrize("pattern,path", [("/", "/items/{id}"), ("/api/*", "/api/items/{id}")])
def test_servlet_prefix(pattern, path):
    assert routes(web_xml=web(pattern)) == [(GET, path)]

def test_extension_mapping_requires_declared_extension():
    assert routes(web_xml=web("*.do")) == []
    assert routes(CONTROLLER.replace("/{id}", "/get.do"), web("*.do")) == [(GET, "/items/get.do")]

def test_arrays_constants_fqcn_and_unrestricted_method():
    java = IMPORTS + '''@Controller @RequestMapping(path={"/a", C.BASE}) class C {
      static final String BASE = "/" + "b";
      @org.springframework.web.bind.annotation.RequestMapping(value={"/x", "/y"}) @ResponseBody String f() { return ""; } }'''
    assert set(routes(java)) == {(None, p) for p in ("/a/x", "/a/y", "/b/x", "/b/y")}

@pytest.mark.parametrize("java", [
    CONTROLLER.replace("@ResponseBody ", ""),
    CONTROLLER.replace("class ItemController", "class ItemController extends Base").replace('@RequestMapping("/items") ', ""),
    CONTROLLER.replace("@Controller", "@Controller @org.springframework.context.annotation.Profile(\"x\")"),
    CONTROLLER.replace("import org.springframework.web.bind.annotation.*;", "import example.*;"),
    CONTROLLER.replace('"/{id}"', "System.getenv(\"PATH\")"),
    CONTROLLER.replace('"/{id}"', '"/**"'),
    CONTROLLER.replace("package com.a;", "package com.ab;"),
    CONTROLLER.replace("@Controller", '@org.springframework.cloud.openfeign.FeignClient("x")'),
    CONTROLLER[:-1],
    "package com.a; // @GetMapping(\"/items/{id}\")\nclass C {}",
])
def test_uncertain_java_is_not_a_route(java):
    assert routes(java) == []

@pytest.mark.parametrize("web_xml,mvc_xml", [
    (web("/*"), mvc()),
    (web(config="<init-param><param-name>contextConfigLocation</param-name><param-value>classpath*:mvc*.xml</param-value></init-param>"), mvc()),
    (web(), mvc('<context:component-scan base-package="com.a"/>')),
    (web(), mvc('<import resource="missing.xml"/><context:component-scan base-package="com.a"/><mvc:annotation-driven/>')),
    (web(), mvc('<import resource="app-servlet.xml"/><context:component-scan base-package="com.a"/><mvc:annotation-driven/>')),
    (web(), mvc('<context:component-scan base-package="${base}"/><mvc:annotation-driven/>')),
    (web(), mvc('<context:component-scan base-package="com.a"><context:exclude-filter type="regex" expression=".*"/></context:component-scan><mvc:annotation-driven/>')),
    (web(), mvc('<context:component-scan base-package="com.a"/><mvc:annotation-driven><mvc:path-matching/></mvc:annotation-driven>')),
    (web(), mvc('<context:component-scan base-package="com.a"/><bean class="example.CustomRequestMappingHandlerMapping"/>')),
    (web(), mvc('<beans profile="dev"><context:component-scan base-package="com.a"/></beans><mvc:annotation-driven/>')),
    (web(), '<!DOCTYPE beans [<!ENTITY x "com.a">]>' + mvc()),
])
def test_uncertain_xml_is_not_a_route(web_xml, mvc_xml):
    assert routes(web_xml=web_xml, mvc_xml=mvc_xml) == []

def test_classpath_filters_and_standard_mapping_bean():
    config = "<init-param><param-name>contextConfigLocation</param-name><param-value>classpath:spring/mvc.xml</param-value></init-param>"
    body = '''<context:component-scan base-package="com.a" use-default-filters="false"><context:include-filter type="annotation" expression="org.springframework.stereotype.Controller"/></context:component-scan>
      <bean class="org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping"><property name="order" value="0"/></bean>'''
    assert routes(web_xml=web(config=config), mvc_xml=mvc(""), **{"shop/src/main/resources/spring/mvc.xml": mvc(body)}) == [(GET, "/items/{id}")]

JSON = '''<bean id="jsonView" class="org.springframework.web.servlet.view.json.MappingJackson2JsonView"/>
<bean class="org.springframework.web.servlet.view.BeanNameViewResolver"><property name="order" value="0"/></bean>'''
JSP = '<bean class="org.springframework.web.servlet.view.InternalResourceViewResolver"><property name="order" value="1"/></bean>'
BASE = '<context:component-scan base-package="com.a"/><mvc:annotation-driven/>'

def json_controller(body, result="ModelAndView"):
    return CONTROLLER.replace("@ResponseBody public String", f"public {result}").replace('return "x";', body)

@pytest.mark.parametrize("body,result", [
    ('return new ModelAndView("jsonView", "x", 1);', "ModelAndView"),
    ('return "jsonView";', "String"),
    ('ModelAndView mv = new ModelAndView("jsonView"); mv.addObject("x", 1); return mv;', "ModelAndView"),
])
def test_json_view(body, result):
    assert routes(json_controller(body, result), mvc_xml=mvc(BASE + JSON + JSP)) == [(GET, "/items/{id}")]

@pytest.mark.parametrize("body,views", [
    ('ModelAndView mv = new ModelAndView("jsonView"); mv.setViewName("page"); return mv;', JSON + JSP),
    ('ModelAndView mv = new ModelAndView("jsonView"); mv = other(); return mv;', JSON + JSP),
    ('ModelAndView mv = new ModelAndView("jsonView"); change(mv); return mv;', JSON + JSP),
    ('if (ok) return new ModelAndView("jsonView"); return new ModelAndView("page");', JSON + JSP),
    ('return new ModelAndView("jsonView");', JSON.replace("org.springframework.web.servlet.view.json.MappingJackson2JsonView", "example.JsonView") + JSP),
    ('return new ModelAndView("jsonView");', JSON + JSP.replace('value="1"', 'value="-1"')),
    ('return new ModelAndView("jsonView");', JSON + JSP.replace('<property name="order" value="1"/>', "")),
])
def test_uncertain_json_view(body, views):
    assert routes(json_controller(body), mvc_xml=mvc(BASE + views)) == []

def test_missing_files_and_other_modules():
    assert extract_spring_mvc({JAVA: CONTROLLER, WEB: web()}) == []
    assert extract_spring_mvc({JAVA.replace("shop/", "other/"): CONTROLLER, WEB: web(), MVC: mvc()}) == []
    assert extract_spring_mvc({JAVA.replace("src/main", "src/test"): CONTROLLER, WEB: web(), MVC: mvc()}) == []
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_spring_mvc_routes.py`
Expected: FAIL — `spring_mvc` 모듈이 없음

- [ ] **Step 3: 구현한다**

- 먼저 `(cd PRJ/backend && uv add 'tree-sitter==0.27.0' 'tree-sitter-java==0.23.5')`를 실행한다. `PYTEST --version`으로 Docker 이미지를 빌드한 뒤, 이미지 안에서 `Parser(Language(tree_sitter_java.language()))`로 정상 Java 코드를 파싱한다. Docker에서 실패하면 다른 파서로 바꾸지 말고 작업을 멈춰 사용자에게 알린다.
- 모듈은 `src/main/java/` 앞의 경로다(루트면 빈 문자열). 같은 모듈의 `src/main/webapp/WEB-INF/web.xml`만 앱 설정으로 쓴다. `app`은 `mvc:{module}:{servlet}`이다. 다른 폴더 구조와 다른 모듈의 컨트롤러는 확인하지 않는다.
- `read_java`는 `has_error`인 파일을 제외한다. 클래스와 메서드 경로를 합칠 때 사이의 `/`는 하나로 만들고, 메서드 경로 끝의 `/`는 유지한다. 클래스와 메서드의 HTTP 메서드는 합집합이다. 메서드 매핑이 없으면 경로를 만들지 않는다. 클래스에 `@RequestMapping`이 없고 `extends/implements`가 있으면 제외한다. 메서드 줄 범위에는 애노테이션도 포함한다. `response`에는 Java에서 확인한 반환 방식만 저장한다. XML의 `jsonView` 설정은 `spring_mvc.py`에서 확인한다.
- DispatcherServlet의 설정 파일과 그 안의 `<import>`만 따라간다. ContextLoaderListener의 설정은 합치지 않는다. 설정 위치는 쉼표·세미콜론·공백으로 나누고, `/WEB-INF/`, `classpath:`, 현재 파일 기준 상대 경로만 지원한다. 순환 import, profile, placeholder 등 해석할 수 없는 설정이 있으면 해당 servlet의 경로를 모두 제외한다.
- 표준 RequestMappingHandlerMapping bean에는 `order`와 `interceptors` 속성만 허용한다. 이 이름으로 끝나는 다른 클래스가 있거나 `annotation-driven`에 `path-matching` 자식이 있으면 제외한다. XML 태그는 이름과 namespace를 모두 확인한다. web.xml은 namespace가 없거나 Java EE/Jakarta EE인 경우를 지원한다. XML을 파싱하기 전에 대소문자 구분 없이 `<!ENTITY`가 있으면 거부한다.
- view resolver는 클래스 이름이 `ViewResolver`로 끝나는 bean과 `<mvc:view-resolvers>`로 찾는다. 후자가 있으면 `jsonView`는 확인하지 않는다. 같은 `order` 값이 있어도 확인하지 않는다.
- `EXTRACTORS`에 `extract_spring_mvc`를 추가한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_spring_mvc_routes.py`
Expected: 모든 테스트 PASS. 이어서 `PYTEST tests/test_route_verification.py` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend
git commit -m "feat: verify Spring MVC XML routes" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 3: Spring Boot

**Files:**
- Create: `PRJ/backend/app/route_verification/spring_boot.py`, `PRJ/backend/tests/test_spring_boot_routes.py`
- Modify: `PRJ/backend/app/route_verification/java_source.py`, `PRJ/backend/app/route_verification/__init__.py`

**Interfaces:**
- Consumes: `read_java`, `JavaIndex`, `package_contains`, `Route`
- Produces: `extract_spring_boot(files: dict[str, str]) -> list[Route]`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_spring_boot_routes.py`

```python
import pytest
from app.route_verification.spring_boot import extract_spring_boot

APP = "src/main/java/com/a/App.java"
API = "src/main/java/com/a/web/Api.java"
BOOT = "package com.a; import org.springframework.boot.autoconfigure.SpringBootApplication; @SpringBootApplication public class App {}"
CONTROLLER = '''package com.a.web; import org.springframework.web.bind.annotation.*;
@RestController @RequestMapping("/api") class Api { @PostMapping({"/items", "/products"}) String add() { return ""; } }'''

def paths(boot=BOOT, controller=CONTROLLER, **extra):
    return {(r.methods, r.path) for r in extract_spring_boot({APP: boot, API: controller, **extra})}

EXPECTED = {(frozenset({"POST"}), "/api/items"), (frozenset({"POST"}), "/api/products")}

def test_default_and_literal_scan():
    assert paths() == EXPECTED
    boot = BOOT.replace("package com.a;", "package com.start;").replace("@SpringBootApplication public", '@SpringBootApplication(scanBasePackages={"com.a"}) public')
    assert paths(boot) == EXPECTED

@pytest.mark.parametrize("boot,controller", [
    (BOOT.replace("package com.a;", "package com.other;"), CONTROLLER),
    (BOOT, CONTROLLER.replace("package com.a.web;", "package com.ab;")),
    (BOOT.replace("@SpringBootApplication public", "@SpringBootApplication(scanBasePackageClasses=App.class) public"), CONTROLLER),
    (BOOT.replace("@SpringBootApplication public", '@SpringBootApplication @org.springframework.context.annotation.ComponentScan("com.a") public'), CONTROLLER),
    (BOOT, CONTROLLER.replace("@RestController", "@org.springframework.stereotype.Controller")),
    (BOOT, CONTROLLER.replace("@RestController", "@org.springframework.boot.autoconfigure.condition.ConditionalOnProperty @RestController")),
    (BOOT[:-1], CONTROLLER),
])
def test_uncertain_boot_is_not_a_route(boot, controller):
    assert paths(boot, controller) == set()

@pytest.mark.parametrize("body", ['class W { void x(Object c) { c.addPathPrefix("/v1", null); } }', "class W extends RequestMappingHandlerMapping {}", "class W implements WebMvcRegistrations {}"])
def test_path_customization_disables_module(body):
    assert paths(**{"src/main/java/com/a/W.java": "package com.a; " + body}) == set()

def test_multiple_apps_missing_app_and_module_isolation():
    assert paths(**{"src/main/java/com/a/Other.java": BOOT.replace("class App", "class Other")}) == set()
    assert extract_spring_boot({API: CONTROLLER}) == []
    files = {f"{module}/{name}": text for module in ("one", "two") for name, text in ((APP, BOOT), (API, CONTROLLER))}
    result = extract_spring_boot(files)
    assert {r.app for r in result} == {"boot:one", "boot:two"} and len(result) == 4
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_spring_boot_routes.py`
Expected: FAIL — `spring_boot` 모듈이 없음

- [ ] **Step 3: 구현한다**

- 앱 이름은 `boot:{module}`이다. 같은 모듈에 Boot 앱이 정확히 하나 있을 때만 경로를 만든다. `response == "body"`인 매핑만 쓴다.
- `read_java`는 테스트를 제외한 Java 파일 원문에 `addPathPrefix`, `RequestMappingHandlerMapping`, `WebMvcRegistrations`, `ComponentScan`, `scanBasePackageClasses` 중 하나라도 있으면 해당 모듈을 `unsafe_boot_modules`에 넣는다. 주석에 있거나 구문 오류가 있는 파일이어도 안전을 위해 제외한다.
- 설정 파일의 context path와 servlet path는 읽지 않는다. `EXTRACTORS`의 Spring MVC 다음에 추가한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_spring_boot_routes.py`
Expected: PASS. 이어서 `PYTEST tests/test_spring_mvc_routes.py tests/test_route_verification.py` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend
git commit -m "feat: verify Spring Boot routes" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 4: FastAPI와 지원 범위 안내

**Files:**
- Create: `PRJ/backend/app/route_verification/fastapi.py`, `PRJ/backend/tests/test_fastapi_routes.py`
- Modify: `PRJ/backend/app/route_verification/__init__.py`, `PRJ/backend/tests/test_route_verification.py`, `PRJ/frontend/src/Sources.tsx`, `PRJ/frontend/tests/source-planning.spec.ts`, `PRJ/README.md`, `PRJ/docs/spec/README.md`, `PRJ/docs/contract-decisions.md`, `PRJ/rules/backend.md`, `PRJ/rules/frontend.md`, `PRJ/rules/infra.md`

**Interfaces:**
- Consumes: `Route`, 앞의 두 추출기
- Produces: `extract_fastapi(files: dict[str, str]) -> list[Route]`; 세 추출기가 모두 등록된 `EXTRACTORS`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_fastapi_routes.py`와 격리 테스트

```python
import pytest
from app.route_verification.fastapi import extract_fastapi

APP = '''from fastapi import FastAPI as F
from .routes import parent as api
PREFIX = "/" + "v1"
app = F()
app.include_router(api, prefix=PREFIX)
'''
ROUTES = '''import fastapi as fa
child = fa.APIRouter(prefix="/items")
@child.api_route("/{item_id:int}", methods=["GET", "POST"])
def item(item_id): pass
parent = fa.APIRouter(prefix="/shop")
parent.include_router(child, prefix="/nested")
'''

def values(files):
    return {(r.methods, r.path) for r in extract_fastapi(files)}

def test_nested_prefixes_aliases_and_direct_route():
    direct = APP + '@app.delete("/health")\nasync def health(): pass\n'
    assert values({"pkg/main.py": direct, "pkg/routes.py": ROUTES}) == {
        (frozenset({"GET", "POST"}), "/v1/shop/nested/items/{item_id}"), (frozenset({"DELETE"}), "/health")}

@pytest.mark.parametrize("statement,target", [("from shop.routes import parent", "parent"), ("import shop.routes as routes", "routes.parent")])
def test_absolute_import(statement, target):
    main = f"from fastapi import FastAPI\n{statement}\napp = FastAPI()\napp.include_router({target})\n"
    assert values({"src/shop/main.py": main, "src/shop/routes.py": ROUTES}) == {
        (frozenset({"GET", "POST"}), "/shop/nested/items/{item_id}")}

SIMPLE = 'from fastapi import FastAPI, APIRouter\napp = FastAPI()\nr = APIRouter()\n@r.get("/x")\ndef x(): pass\n'

@pytest.mark.parametrize("source", [
    SIMPLE,
    SIMPLE + "if enabled:\n    app.include_router(r)\n",
    SIMPLE + "for item in [r]:\n    app.include_router(item)\n",
    SIMPLE + "app.include_router(r, prefix=get_prefix())\n",
    SIMPLE + "app.include_router(r, **options)\n",
    SIMPLE + "r = APIRouter()\napp.include_router(r)\n",
    SIMPLE + 'r.prefix = "/changed"\napp.include_router(r)\n',
    SIMPLE + 'app.mount("/sub", r)\n',
    "def create_app():\n" + "".join("    " + line + "\n" for line in (SIMPLE + "app.include_router(r)").splitlines()) + "    return app\napp = create_app()\n",
    SIMPLE.replace('"/x"', '"/{rest:path}"') + "app.include_router(r)\n",
    SIMPLE.replace("from fastapi", "from example") + "app.include_router(r)\n",
    SIMPLE + "app.include_router(r",
    '# @app.get("/x")\ntext = \'@app.get("/x")\'',
])
def test_uncertain_fastapi_is_not_a_route(source):
    assert values({"main.py": source}) == set()

def test_include_order_matters():
    late = 'from fastapi import FastAPI, APIRouter\napp = FastAPI()\nr = APIRouter()\napp.include_router(r)\n@r.get("/late")\ndef late(): pass\n'
    assert values({"main.py": late}) == set()
    nested = 'from fastapi import FastAPI, APIRouter\napp = FastAPI()\na = APIRouter()\nb = APIRouter()\n@b.get("/x")\ndef x(): pass\napp.include_router(a)\na.include_router(b)\n'
    assert values({"main.py": nested}) == set()

def test_missing_ambiguous_cyclic_and_test_files():
    assert values({"pkg/main.py": APP}) == set()
    ambiguous = "from fastapi import FastAPI\nfrom shop.routes import parent\napp = FastAPI()\napp.include_router(parent)\n"
    assert values({"src/app/main.py": ambiguous, "shop/routes.py": ROUTES, "src/shop/routes.py": ROUTES}) == set()
    cycle = 'from fastapi import FastAPI, APIRouter\na = APIRouter()\nb = APIRouter()\na.include_router(b)\nb.include_router(a)\napp = FastAPI()\napp.include_router(a)\n'
    assert values({"main.py": cycle}) == set()
    assert values({"tests/main.py": SIMPLE + "app.include_router(r)\n"}) == set()

# test_route_verification.py
def test_real_extractors_are_registered_and_static(monkeypatch):
    import socket, subprocess
    def forbidden(*args, **kwargs):
        pytest.fail("network/process access")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    assert [e.__name__ for e in route_verification.EXTRACTORS] == ["extract_spring_mvc", "extract_spring_boot", "extract_fastapi"]
    endpoint = {"id": "api-1", "action": "reuse", "method": "GET", "path": "/x", "current": None, "evidence": [{"evidence_id": "e", "quote": "x"}]}
    files = {"main.py": 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/x")\ndef x(): pass\nraise RuntimeError("must not execute")\n'}
    result = route_verification.verify_routes({"endpoints": [endpoint]}, {"evidence": [{"id": "e", "path": "main.py"}]}, files)
    assert result["api-1"]["status"] == "confirmed"
```

`source-planning.spec.ts`의 저장소 등록 테스트에 다음 검증을 추가한다: `await expect(page.getByText("큰 저장소는 컨트롤러와 웹 설정 폴더를 입력해 주세요.")).toBeVisible();`

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_fastapi_routes.py tests/test_route_verification.py`
Expected: FAIL — `fastapi` 추출기가 없음

- [ ] **Step 3: 구현한다**

- 앱 이름은 `fastapi:{file}:{variable}`이다. 각 파일의 최상위 문장만 읽고, import·상수·앱·router 이름과 연결 순서를 기록한다. 이름에 값을 두 번 넣거나 속성을 바꾸면 그 이름은 쓰지 않는다. 조건문 안에서 값을 바꾼 경우도 포함한다. 테스트 파일은 제외한다.
- 같은 파일에서는 연결하기 전에 선언한 경로와 하위 router만 포함한다. 다른 파일의 router는 그 파일을 모두 읽은 상태로 보되, 파일끼리 순환 import하면 확인하지 않는다. router가 서로를 포함하는 순환도 제외한다.
- 상대 import는 현재 패키지를 기준으로 찾는다. 절대 import는 현재 파일의 모든 상위 폴더를 시작점으로 찾고, 일치하는 파일이 정확히 하나일 때만 쓴다. `module.py`와 `module/__init__.py`를 모두 찾는다. `from x import router as y`와 `import x.y as m` 뒤의 `m.router`를 지원한다.
- 경로는 `include prefix + router prefix + route path` 순으로 합친다. `:int`, `:str`, `:float`, `:uuid` 변환기는 제거하고, `:path`와 다른 변환기는 제외한다.
- 저장소 등록 화면의 분석 우선 경로 아래에 위 안내 문구를 추가한다. 문서에는 세 프레임워크의 지원 범위, "코드에서 확인됨"의 의미와 한계, 분석 파일 상한을 적는다. infra 문서에는 새 Python 의존성을 적는다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_fastapi_routes.py tests/test_route_verification.py`
Expected: 모든 테스트 PASS. 이어서 `BUILD`와 `E2E tests/source-planning.spec.ts tests/shared-api-spec.spec.ts` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/frontend PRJ/README.md PRJ/docs PRJ/rules
git commit -m "feat: verify FastAPI routes and document support" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

마지막으로 [단계별 완료 확인](README.md#단계별-완료-확인)을 실행한다. 2·3단계는 함께 배포하고, 실제 배포는 별도 승인을 받는다.
