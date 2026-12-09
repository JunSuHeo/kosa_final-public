from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from .config import settings

_pool: ConnectionPool | None = None


def database_url():
    return settings().database_url.replace("postgresql+psycopg://", "postgresql://")


def connect():
    return psycopg.connect(database_url(), row_factory=dict_row)


def open_pool():
    """API process only. A new connection to the remote pooler costs several round trips (TLS, login)."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool(database_url(), min_size=2, max_size=8, kwargs={"row_factory": dict_row},
                               check=ConnectionPool.check_connection, open=True)


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def pooled():
    """A borrowed connection for one short request transaction (commit on success, rollback on error).
    Not for autocommit, session settings or session advisory locks: those would leak to the next borrower."""
    return _pool.connection() if _pool is not None else connect()


def initialize(database_url=None):
    with psycopg.connect(database_url, row_factory=dict_row) if database_url else connect() as c:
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
