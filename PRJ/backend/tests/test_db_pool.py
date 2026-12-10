import ast
import re
import time
from pathlib import Path
import pytest
from app import db

APP = Path(db.__file__).parent
SESSION_LOCK = re.compile(r"pg_(try_)?advisory_(lock|unlock)\(")


@pytest.fixture
def small_pool():
    db.close_pool()
    db.open_pool({"min_size": 0, "max_size": 1})
    try:
        yield db._pool
    finally:
        db.close_pool()


def backend_pid(c):
    return c.execute("SELECT pg_backend_pid() AS pid").fetchone()["pid"]


def test_session_is_always_a_direct_connection(small_pool):
    with db.session() as c:
        assert getattr(c, "_pool", None) is None
        pid = backend_pid(c)
    assert c.closed
    with db.session() as c:
        assert backend_pid(c) != pid
    assert small_pool.get_stats().get("requests_num", 0) == 0


def test_connect_borrows_from_the_open_pool_and_returns_it(small_pool):
    with db.connect() as c:
        assert c._pool is small_pool
        pid = backend_pid(c)
    assert not c.closed
    with db.connect() as c:
        assert backend_pid(c) == pid


def test_pooled_connect_commits_on_success_and_rolls_back_on_error(small_pool):
    name = "test_db_pool_marker"
    with pytest.raises(RuntimeError), db.connect() as c:
        c.execute("INSERT INTO studio_schema_migrations(name) VALUES (%s)", (name,))
        raise RuntimeError("boom")
    with db.connect() as c:
        assert c.pgconn.transaction_status == 0  # returned idle
        assert not c.execute("SELECT 1 FROM studio_schema_migrations WHERE name=%s", (name,)).fetchone()
        c.execute("INSERT INTO studio_schema_migrations(name) VALUES (%s)", (name,))
    with db.connect() as c:
        assert c.execute("DELETE FROM studio_schema_migrations WHERE name=%s RETURNING 1", (name,)).fetchone()


def test_nested_borrow_does_not_wait_for_an_exhausted_pool(small_pool):
    started = time.monotonic()
    with db.connect() as outer, db.connect() as inner:
        assert outer._pool is small_pool
        assert getattr(inner, "_pool", None) is None
        assert backend_pid(inner) != backend_pid(outer)
    assert inner.closed and not outer.closed
    assert time.monotonic() - started < db.POOL_WAIT


def test_connect_without_a_pool_is_direct():
    db.close_pool()
    with db.connect() as c:
        assert getattr(c, "_pool", None) is None
    assert c.closed


def session_state_uses():
    """(file, line, call) for every `with connect()/pooled() as x` whose body sets x.autocommit or takes a
    session advisory lock: such state would stay on a pooled connection for the next borrower."""
    found, leases = [], []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node, ast.With):
                continue
            for item in node.items:
                call = item.context_expr
                if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)):
                    continue
                body = [n for stmt in node.body for n in ast.walk(stmt)]
                name = item.optional_vars.id if isinstance(item.optional_vars, ast.Name) else None
                stateful = any(
                    (isinstance(n, ast.Attribute) and n.attr == "autocommit" and isinstance(n.value, ast.Name) and n.value.id == name)
                    or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                        and n.func.value.id == name and n.args and isinstance(n.args[0], ast.Constant)
                        and isinstance(n.args[0].value, str) and SESSION_LOCK.search(n.args[0].value))
                    for n in body
                )
                if stateful:
                    (leases if call.func.id == "session" else found).append((path.name, node.lineno, call.func.id))
    return found, leases


def test_autocommit_and_session_locks_only_use_direct_session_connections():
    found, leases = session_state_uses()
    assert found == []
    assert {name for name, _, _ in leases} >= {
        "worker.py", "main.py", "repositories.py", "role_reviews.py", "api_specs.py",
        "ui_build_worker.py", "attachments.py", "accounts.py",
    }
