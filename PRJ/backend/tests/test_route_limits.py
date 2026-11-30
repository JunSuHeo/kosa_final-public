import subprocess
import sys

import pytest

PYTHON_CONSTANTS = 'from fastapi import FastAPI\napp = FastAPI()\nA0 = ""\n' + "".join(
    f"A{i} = A{i - 1} + A{i - 1}\n" for i in range(1, 40)) + '@app.get(A39 + "/x")\ndef x(): pass\n'
ROUTERS = "from fastapi import FastAPI, APIRouter\nr0 = APIRouter()\n" + "".join(
    f"r{i} = APIRouter()\nr{i}.include_router(r{i - 1})\nr{i}.include_router(r{i - 1})\n" for i in range(1, 40)
) + "app = FastAPI()\napp.include_router(r39)\n"
JAVA = ("package com.a; import org.springframework.web.bind.annotation.*; @RestController class C {"
        'static final String A0 = "";' + "".join(f"static final String A{i} = A{i - 1} + A{i - 1};" for i in range(1, 40))
        + "@GetMapping(A39) String x() { return A0; } }")
BEANS = '<beans xmlns="http://www.springframework.org/schema/beans">%s</beans>'
XML = {f"src/main/webapp/WEB-INF/c{i}.xml": BEANS % (f'<import resource="c{i - 1}.xml"/>' * 2 if i else "") for i in range(40)}
XML["src/main/webapp/WEB-INF/app-servlet.xml"] = BEANS % '<import resource="c39.xml"/>'
XML["src/main/webapp/WEB-INF/web.xml"] = """<web-app><servlet><servlet-name>app</servlet-name>
<servlet-class>org.springframework.web.servlet.DispatcherServlet</servlet-class></servlet></web-app>"""


@pytest.mark.parametrize("files", [
    {"main.py": PYTHON_CONSTANTS}, {"main.py": ROUTERS}, {"src/main/java/com/a/C.java": JAVA}, XML,
], ids=["python-constants", "fastapi-includes", "java-constants", "spring-imports"])
def test_untrusted_code_has_bounded_work(files):
    code = f"""from app.route_verification import verify_routes
endpoint = dict(id="api-1", action="reuse", method="GET", path="/missing", evidence=[])
assert verify_routes(dict(endpoints=[endpoint]), dict(evidence=[]), {files!r})["api-1"]["status"] == "unconfirmed"
"""
    subprocess.run([sys.executable, "-c", code], check=True, timeout=10)
