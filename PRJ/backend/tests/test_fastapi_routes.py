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


def test_mounted_apps_are_not_roots():
    sub = 'from fastapi import FastAPI\napp = FastAPI()\n@app.get("/x")\ndef x(): pass\n'
    main = "from fastapi import FastAPI\nfrom sub import app as child\nroot = FastAPI()\n"
    assert values({"main.py": main + 'root.mount("/v1", child)\n', "sub.py": sub}) == set()
    inside = "def setup(root):\n    from sub import app as child\n    root.mount('/v1', app=child)\n"
    assert values({"main.py": inside, "sub.py": sub}) == set()
