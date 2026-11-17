"""SQLite access. In the Client-Server design all services share one database,
and a request that touches several services runs in a single transaction."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        conn = self._open()
        try:
            conn.execute("PRAGMA journal_mode=WAL")
        finally:
            conn.close()

    def _open(self) -> sqlite3.Connection:
        # isolation_level=None: transactions are started explicitly below.
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @contextmanager
    def _transaction(self, begin: str) -> Iterator[sqlite3.Connection]:
        conn = self._open()
        try:
            conn.execute(begin)
            yield conn
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def connect(self):
        """Read-write transaction. BEGIN IMMEDIATE takes the write lock up front, so
        concurrent requests wait their turn (busy_timeout) instead of failing with
        'database is locked' when a read transaction later tries to write."""
        return self._transaction("BEGIN IMMEDIATE")

    def read(self):
        """Read-only transaction: a consistent snapshot that doesn't block writers."""
        return self._transaction("BEGIN")

    def executescript(self, sql: str) -> None:
        conn = self._open()
        try:
            conn.executescript(sql)
        finally:
            conn.close()
