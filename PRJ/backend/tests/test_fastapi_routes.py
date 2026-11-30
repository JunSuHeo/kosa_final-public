from pathlib import Path

import pytest
from app.main import app as studio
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


def test_mounted_apps_are_not_roots():
    sub = 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/x")\ndef x(): pass\n'
    main = "from fastapi import FastAPI\nfrom sub import app as child\nroot = FastAPI()\n"
    assert values({"main.py": main + 'root.mount("/v1", child)\n', "sub.py": sub}) == set()
    inside = "def setup(root):\n    from sub import app as child\n    root.mount('/v1', app=child)\n"
    assert values({"main.py": inside, "sub.py": sub}) == set()


MOUNT_APPS = """from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
app = FastAPI()
sub = FastAPI()
@sub.get("/items")
def items(): pass
@app.get("/health")
def health(): pass
"""


@pytest.mark.parametrize("mount", [
    'alias = sub\napp.mount("/v1", alias)\n',
    'alias, other = sub, None\napp.mount("/v1", app=alias)\n',
    'app.mount("/v1", (alias := sub))\n',
    'apps = {}\napps["v1"] = sub\napp.mount("/v1", apps["v1"])\n',
    'apps = []\napps.append(sub)\napp.mount("/v1", apps[0])\n',
    'for prefix, child in [("/v1", sub)]:\n    app.mount(prefix, child)\n',
    'def attach(parent, child):\n    parent.mount("/v1", child)\nattach(app, sub)\n',
    # The parameter hides the module-level app of the same name.
    'def attach(parent, app):\n    parent.mount("/v1", app)\nattach(app, sub)\n',
    'def attach(parent, StaticFiles):\n    parent.mount("/v1", StaticFiles())\nattach(app, lambda: sub)\n',
    'def child():\n    return sub\napp.mount("/v1", child())\n',
    'app.mount(*["/v1", sub])\n',
    'app.mount(**{"path": "/v1", "app": sub})\n',
    'FastAPI.mount(app, "/v1", sub)\n',
    'attach = app.mount\nattach("/v1", sub)\n',
    'getattr(app, "mount")("/v1", sub)\n',
    'getattr(app, "mo" + "unt")("/v1", sub)\n',
    'NAME = "mo" + "unt"\ngetattr(app, NAME)("/v1", sub)\n',
    'getattr(app, "".join(["mo", "unt"]))("/v1", sub)\n',
    'getattr(FastAPI, "".join(["mo", "unt"]))(app, "/v1", sub)\n',
    'def attach(parent, child):\n    getattr(parent, "mo" + "unt")("/v1", child)\nattach(app, sub)\n',
    'def attach(target, name, child):\n    getattr(target, name)("/v1", child)\nattach(app, "".join(["mo", "unt"]), sub)\n',
    'def attach(target, name, child):\n    getattr(target, name)(path="/v1", app=child)\nattach(app, "mount", sub)\n',
    'def attach(target, name, *args):\n    getattr(target, name)(*args)\nattach(app, "mount", "/v1", sub)\n',
    'def attach(target, child, name="mount"):\n    method = getattr(target, name)\n    method("/v1", child)\nattach(app, sub)\n',
    'def attach(*args, child):\n    getattr(*args)("/v1", child)\nattach(app, "mount", child=sub)\n',
    # The parameter hides the module-level constant of the same name.
    'name = "get"\ndef attach(target, name, child):\n    getattr(target, name)("/v1", child)\nattach(app, "mount", sub)\n',
    'from operator import methodcaller\nmethodcaller("mount", "/v1", sub)(app)\n',
    'from operator import attrgetter\nattrgetter("router.mount")(app)("/v1", sub)\n',
    'app.__getattribute__("mount")("/v1", sub)\n',
    'vars(FastAPI)["mount"](app, "/v1", sub)\n',
    'app.mount("/v1", sub.router)\n',
    'app.mount("/v1", globals()["sub"])\n',
    'from functools import partial\npartial(app.mount, "/v1")(sub)\n',
    'from starlette.routing import Mount as M\napp.router.routes.append(M("/v1", sub))\n',
    'from starlette.routing import Mount\napp.router.routes.append(Mount("/v1", routes=sub.routes))\n',
])
def test_unidentified_mount_never_confirms_the_mounted_app(mount):
    assert (frozenset({"GET"}), "/items") not in values({"main.py": MOUNT_APPS + mount})


@pytest.mark.parametrize("main", [
    'from sub import alias as child\nfrom fastapi import FastAPI\nroot = FastAPI()\nroot.mount("/v1", child)\n',
    'from sub import *\nroot = FastAPI()\nroot.mount("/v1", sub)\n',
    'from sub import sub\nroot.mount("/v1", sub\n',
], ids=["imported-alias", "star-import", "syntax-error"])
def test_unidentified_mount_in_another_file(main):
    assert values({"main.py": main, "sub.py": MOUNT_APPS + "alias = sub\n"}) == {(frozenset({"GET"}), "/health")}


@pytest.mark.parametrize("helper,main", [
    ("", 'import sub as m\nroot.mount("/v1", m.sub)\nroot.mount("/x", unknown)\n'),
    ("from sub import sub as child\n", 'from helper import child\nroot.mount("/v1", pick(child))\n'),
    ("from sub import *\nalias = sub\n", 'from helper import alias\nroot.mount("/v1", alias)\n'),
    ("", 'from importlib import import_module\nroot.mount("/v1", getattr(import_module("sub"), "sub"))\n'),
    ("", 'from loader import load\nroot.mount("/v1", load("sub:sub"))\n'),
])
def test_app_reachable_from_another_file_is_not_confirmed(helper, main):
    files = {"sub.py": MOUNT_APPS, "helper.py": helper, "main.py": main}
    assert values(files) == {(frozenset({"GET"}), "/health")}


@pytest.mark.parametrize("mount", [
    'app.mount("/v1", sub)\n',
    'from starlette.routing import Mount\napp.router.routes.append(Mount("/v1", app=sub))\n',
    'def setup(target):\n    target.mount("/v1", sub, name="v1")\nsetup(app)\n',
])
def test_identified_mount_hides_only_the_mounted_app(mount):
    assert values({"main.py": MOUNT_APPS + mount}) == {(frozenset({"GET"}), "/health")}


@pytest.mark.parametrize("mount", [
    'files = StaticFiles(directory="static")\napp.mount("/static", files)\n',
    'def setup(target, directory):\n    target.mount("/static", StaticFiles(directory=directory), name="static")\nsetup(app, "x")\n',
    'import requests\nsession = requests.Session()\nsession.mount("https://", requests.adapters.HTTPAdapter())\n',
])
def test_unrelated_mount_keeps_every_app(mount):
    assert values({"main.py": MOUNT_APPS + mount}) == {(frozenset({"GET"}), "/health"), (frozenset({"GET"}), "/items")}


@pytest.mark.parametrize("other", [
    'LABEL = "mount"\nNAMES = {"mount", "Mount"}\n',
    'kind = {"mount": 1}["mount"]\nprint(kind, "mount")\n',
    'def read(item, key):\n    return getattr(item, key), getattr(item, "name", None)\n',
    'root.mount("/metrics", make_asgi_app())\n',
    'volume.mount = "/data"\n',
])
def test_unrelated_code_in_another_file_keeps_every_app(other):
    expected = {(frozenset({"GET"}), "/health"), (frozenset({"GET"}), "/items")}
    assert values({"main.py": MOUNT_APPS, "other.py": other}) == expected


def test_unknown_mount_keeps_the_app_that_is_never_passed_on():
    assert values({"main.py": MOUNT_APPS + 'app.mount("/metrics", make_asgi_app())\n'}) == {
        (frozenset({"GET"}), "/health"), (frozenset({"GET"}), "/items")}


def test_studio_source_matches_its_real_routes():
    root = Path(__file__).parents[1]
    files = {str(path.relative_to(root)): path.read_text() for path in (root / "app").rglob("*.py")}
    assert "app/route_verification/fastapi.py" in files
    real = {(method.upper(), path) for path, item in studio.openapi()["paths"].items() for method in item}
    assert ("GET", "/health") in real and len(real) >= 50
    assert {(method, path) for methods, path in values(files) for method in methods} == real


OTHER_APP = 'other = FastAPI()\n@other.get("/other")\ndef read_other(): pass\n'


@pytest.mark.parametrize("call", ['attach(app, "mount", sub)', 'attach(target=app, name="mount", child=sub)'])
def test_dynamic_mount_helper_hides_only_the_mounted_app(call):
    helper = 'def attach(target, name, child):\n    getattr(target, name)("/v1", child)\n'
    assert values({"main.py": MOUNT_APPS + OTHER_APP + helper + call + "\n"}) == {
        (frozenset({"GET"}), "/health"), (frozenset({"GET"}), "/other")}


@pytest.mark.parametrize("helper", [
    "def attach(target, child):\n    saved = target\n    child.mount('/v1', saved)\nattach(sub, app)\n",
    "def attach(target, child):\n    return target\napp.mount('/v1', attach(sub, app))\n",
    "def attach(target):\n    target.get('/x')\n    return lambda: target\napp.mount('/v1', attach(sub)())\n",
    "def attach(target, name):\n    return getattr(target, name)()\napp.mount('/v1', attach(sub, 'build_middleware_stack'))\n",
    "@keep\ndef attach(target):\n    target.get('/x')\nattach(sub)\napp.mount('/v1', kept[0])\n",
    "def attach(target, other):\n    target.get('/x')\nattach(*[], sub, sub)\napp.mount('/v1', unknown)\n",
    "def attach(target):\n    target.get('/x')\ndef run(attach):\n    attach(sub)\nrun(kept.append)\napp.mount('/v1', kept[0])\n",
])
def test_helper_that_may_keep_the_app_is_not_trusted(helper):
    assert (frozenset({"GET"}), "/items") not in values({"main.py": MOUNT_APPS + helper})


@pytest.mark.parametrize("other", [
    "def read(item, key):\n    return getattr(item, key)\n",
    "def log(logger, level):\n    getattr(logger, level)('saved %s', 1)\n",
    "def call(item, key):\n    return getattr(item, key)(1)\n",
    "def call(item, key):\n    return getattr(item, key)('/x', timeout=3)\n",
])
def test_ordinary_dynamic_access_keeps_an_app_used_as_a_value(other):
    expected = {(frozenset({"GET"}), "/health"), (frozenset({"GET"}), "/items")}
    main = MOUNT_APPS + "import uvicorn\nuvicorn.run(app)\nuvicorn.run(sub)\n"
    assert values({"main.py": main, "other.py": other}) == expected
