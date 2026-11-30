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

def test_egov_style_filters_keep_controllers():
    body = '''<context:component-scan base-package="com.a">
      <context:include-filter type="annotation" expression="org.springframework.stereotype.Controller"/>
      <context:exclude-filter type="annotation" expression="org.springframework.stereotype.Service"/>
      <context:exclude-filter type="annotation" expression="org.springframework.stereotype.Repository"/>
    </context:component-scan><mvc:annotation-driven/>'''
    assert routes(mvc_xml=mvc(body)) == [(GET, "/items/{id}")]
