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
