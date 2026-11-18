"""Test setup.

By default every test uses its own SQLite file. To run the whole suite against PostgreSQL instead, set
REPLAYD_TEST_DATABASE_URL to a database you don't mind the tests writing to, for example:

    $env:REPLAYD_TEST_DATABASE_URL = "postgresql://user:pass@localhost:5432/replayd_test"
    python -m pytest

Each test database path is then mapped to its own empty Postgres schema, dropped after the run.
"""

import hashlib
import os

import pytest

from app import db as db_module
from app import security

PG_URL = os.getenv("REPLAYD_TEST_DATABASE_URL", "")
_schemas: set[str] = set()


@pytest.fixture(autouse=True)
def _ignore_personal_settings(monkeypatch):
    # backend/.env may point at a real database (e.g. Neon) or name a real admin. Tests must never touch
    # those: each test supplies its own database, and nothing else comes from the environment.
    from app import config

    for name in ("DATABASE_URL", "ADMIN_USERNAME", "ADMIN_PASSWORD", "LASTFM_API_KEY", "LASTFM_SHARED_SECRET"):
        monkeypatch.setattr(config, name, "")


@pytest.fixture(autouse=True)
def _fast_password_hashing(monkeypatch):
    # 600,000 rounds is right for real passwords but makes a test suite that signs up hundreds of users
    # slow. Fewer rounds here; the upgrade-on-login path is tested separately.
    monkeypatch.setattr(security, "PBKDF2_ITERATIONS", 1_000)


@pytest.fixture(autouse=True)
def _postgres_instead_of_sqlite(monkeypatch):
    if not PG_URL:
        yield
        return
    original = db_module.open_database

    def open_on_postgres(target):
        if db_module.is_postgres_url(target):
            return original(target)
        # The same SQLite path always maps to the same schema, so the app and the admin command line
        # tool (which open the "same file") share data, just as they would with SQLite.
        schema = "t_" + hashlib.sha1(str(target).encode()).hexdigest()[:16]
        _schemas.add(schema)
        return db_module.PostgresDatabase(PG_URL, schema=schema, max_size=4)

    monkeypatch.setattr(db_module, "open_database", open_on_postgres)
    import app.main
    import app.manage

    monkeypatch.setattr(app.main, "open_database", open_on_postgres)
    monkeypatch.setattr(app.manage, "open_database", open_on_postgres)
    yield


def pytest_sessionfinish(session, exitstatus):
    if PG_URL and _schemas:
        import psycopg

        with psycopg.connect(PG_URL, autocommit=True) as conn:
            for schema in _schemas:
                conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
