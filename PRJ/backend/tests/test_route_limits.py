import subprocess
import sys

import pytest

ROUTE_ANALYSIS_TIMEOUT_SECONDS = 30

PYTHON_CONSTANTS = 'from fastapi import FastAPI\napp = FastAPI()\nA0 = ""\n' + "".join(
    f"A{i} = A{i - 1} + A{i - 1}\n" for i in range(1, 40)) + '@app.get(A39 + "/x")\ndef x(): pass\n'
ROUTERS = "from fastapi import FastAPI, APIRouter\nr0 = APIRouter()\n" + "".join(
    f"r{i} = APIRouter()\nr{i}.include_router(r{i - 1})\nr{i}.include_router(r{i - 1})\n" for i in range(1, 40)
) + "app = FastAPI()\napp.include_router(r39)\n"
MOUNTS = {f"m{i}.py": f"from m{i + 1} import z\n" + 'x.mount("/x", z)\n' * 380 for i in range(350)}
MOUNTS["m350.py"] = "from fastapi import FastAPI\nz = FastAPI()\n"
NESTED = "".join(" " * i + f"def f{i}():\n" for i in range(90)) + " " * 90 + "return [" + "0," * 16000 + "]\n"
LOOKUPS = "from operator import methodcaller\nx = " + "methodcaller(" * 80 + "[" + "0," * 18000 + "]" + ")" * 80 + "\n"
OK = {"main.py": 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/ok")\ndef ok(): pass\n'}
NESTED, LOOKUPS = ({f"m{i}.py": text for i in range(60)} | OK for text in (NESTED, LOOKUPS))
JAVA = ("package com.a; import org.springframework.web.bind.annotation.*; @RestController class C {"
        'static final String A0 = "";' + "".join(f"static final String A{i} = A{i - 1} + A{i - 1};" for i in range(1, 40))
        + "@GetMapping(A39) String x() { return A0; } }")
BEANS = '<beans xmlns="http://www.springframework.org/schema/beans">%s</beans>'
XML = {f"src/main/webapp/WEB-INF/c{i}.xml": BEANS % (f'<import resource="c{i - 1}.xml"/>' * 2 if i else "") for i in range(40)}
XML["src/main/webapp/WEB-INF/app-servlet.xml"] = BEANS % '<import resource="c39.xml"/>'
XML["src/main/webapp/WEB-INF/web.xml"] = """<web-app><servlet><servlet-name>app</servlet-name>
<servlet-class>org.springframework.web.servlet.DispatcherServlet</servlet-class></servlet></web-app>"""


@pytest.mark.parametrize("files", [
    {"main.py": PYTHON_CONSTANTS}, {"main.py": ROUTERS}, MOUNTS, {"src/main/java/com/a/C.java": JAVA}, XML,
], ids=["python-constants", "fastapi-includes", "fastapi-mounts", "java-constants", "spring-imports"])
def test_untrusted_code_has_bounded_work(files):
    code = f"""from app.route_verification import verify_routes
endpoint = dict(id="api-1", action="reuse", method="GET", path="/missing", evidence=[])
assert verify_routes(dict(endpoints=[endpoint]), dict(evidence=[]), {files!r})["api-1"]["status"] == "unconfirmed"
"""
    subprocess.run([sys.executable, "-"], input=code, text=True, check=True, timeout=ROUTE_ANALYSIS_TIMEOUT_SECONDS)


@pytest.mark.parametrize("files", [NESTED, LOOKUPS], ids=["functions", "lookups"])
def test_nested_code_does_not_repeat_work(files):
    assert sum(map(len, files.values())) < 2_400_000
    code = f"""from app.route_verification.fastapi import extract_fastapi
assert [r.path for r in extract_fastapi({files!r})] == ["/ok"]
"""
    subprocess.run([sys.executable, "-"], input=code, text=True, check=True, timeout=ROUTE_ANALYSIS_TIMEOUT_SECONDS)
