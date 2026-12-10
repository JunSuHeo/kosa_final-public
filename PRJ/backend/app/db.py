import logging
import threading
from contextlib import contextmanager
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolClosed, PoolTimeout
from .config import settings

log = logging.getLogger(__name__)
_pool: ConnectionPool | None = None
_borrowed = threading.local()
# Sizes per process against the shared Session pooler limit (rules/infra.md "DB 연결 예산").
API_POOL = {"min_size": 1, "max_size": 4}
WORKER_POOL = {"min_size": 0, "max_size": 3}
UI_BUILDER_POOL = {"min_size": 0, "max_size": 1}
POOL_MAX_IDLE = 60  # seconds an idle connection above min_size stays open
POOL_WAIT = 10  # seconds a top-level borrow waits before falling back to a direct connection


def database_url():
    return settings().database_url.replace("postgresql+psycopg://", "postgresql://")


def session():
    """Always a new direct connection, closed on exit. Use it for autocommit, session settings and session
    advisory locks (pg_advisory_lock/pg_try_advisory_lock), which must not leak to another borrower."""
    return psycopg.connect(database_url(), row_factory=dict_row)


def connect():
    """One transaction: commit on success, rollback on error, like `with psycopg.connect() as c`.
    Borrowed from this process's pool when one is open, otherwise a direct connection."""
    pool = _pool
    return _borrow(pool) if pool is not None else session()


@contextmanager
def _borrow(pool):
    # A nested borrow in the same thread never waits: holders waiting on each other would exhaust the pool.
    depth = getattr(_borrowed, "depth", 0)
    try:
        conn = pool.getconn(timeout=0 if depth else POOL_WAIT)
    except PoolClosed:  # closed by shutdown after connect() saw it open
        conn = None
    except PoolTimeout:
        conn = None
        if not depth:
            log.warning("db_pool_exhausted: using a direct connection")
    if conn is None:
        with session() as c:
            yield c
        return
    _borrowed.depth = depth + 1
    try:
        with conn:
            yield conn
    finally:
        _borrowed.depth = depth
        pool.putconn(conn)


def open_pool(sizes):
    """A new connection to the remote pooler costs several round trips (TLS, login); reuse them per process."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool(database_url(), **sizes, max_idle=POOL_MAX_IDLE, kwargs={"row_factory": dict_row},
                               check=ConnectionPool.check_connection, open=True)


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def initialize(database_url=None):
    with psycopg.connect(database_url, row_factory=dict_row) if database_url else session() as c:
        c.execute("SELECT pg_advisory_xact_lock(247315)")
        c.execute('CREATE TABLE IF NOT EXISTS studio_schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())')
        for migration in sorted((Path(__file__).parent.parent / "migrations").glob("*.sql")):
            if not c.execute('SELECT 1 FROM studio_schema_migrations WHERE name=%s', (migration.name,)).fetchone():
                c.execute(migration.read_text())
                c.execute('INSERT INTO studio_schema_migrations(name) VALUES (%s)', (migration.name,))
        from .accounts import seed_policy
        seed_policy(c)


if __name__ == '__main__':
    initialize()
