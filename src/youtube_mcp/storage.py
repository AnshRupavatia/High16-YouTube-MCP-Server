"""SQLite storage shared by the cache and quota ledger."""

import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from time import time
from typing import Literal

Resource = Literal["metadata", "search", "library"]
CACHE_TTL = {"metadata": 86400, "search": 3600, "library": 900}


class Storage:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS api_cache (
                    account TEXT NOT NULL,
                    resource TEXT NOT NULL,
                    key TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    PRIMARY KEY (account, resource, key)
                );
                CREATE INDEX IF NOT EXISTS api_cache_expiry ON api_cache(expires_at);
                CREATE TABLE IF NOT EXISTS quota_attempts (
                    day TEXT NOT NULL, method TEXT NOT NULL,
                    course_units INTEGER NOT NULL, search_calls INTEGER NOT NULL,
                    general_units INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS quota_attempts_day ON quota_attempts(day);
                CREATE TABLE IF NOT EXISTS quota_reservations (
                    id TEXT PRIMARY KEY, day TEXT NOT NULL,
                    course_units INTEGER NOT NULL, search_calls INTEGER NOT NULL,
                    general_units INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS quota_reservations_day ON quota_reservations(day);
            """)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db


class ApiCache:
    def __init__(self, storage: Storage, *, clock: Callable[[], float] = time):
        self.storage = storage
        self.clock = clock

    def get(self, account: str, resource: Resource, key: str):
        with self.storage.transaction() as db:
            row = db.execute(
                "SELECT payload, expires_at FROM api_cache WHERE account=? AND resource=? AND key=?",
                (account, resource, key),
            ).fetchone()
            if row is None:
                return None
            if row[1] > self.clock():
                return json.loads(row[0])
            db.execute(
                "DELETE FROM api_cache WHERE account=? AND resource=? AND key=?",
                (account, resource, key),
            )
        return None

    def put(self, account: str, resource: Resource, key: str, value) -> None:
        payload = json.dumps(value)
        with self.storage.transaction() as db:
            now = self.clock()
            db.execute("DELETE FROM api_cache WHERE expires_at <= ?", (now,))
            db.execute(
                """INSERT INTO api_cache VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(account, resource, key) DO UPDATE SET
                   payload=excluded.payload, expires_at=excluded.expires_at""",
                (account, resource, key, payload, now + CACHE_TTL[resource]),
            )

    def purge_account(self, account: str) -> None:
        with self.storage.transaction() as db:
            db.execute("DELETE FROM api_cache WHERE account=?", (account,))

    def purge_account_state(self, account: str) -> None:
        """Remove cached data and saved proposals together, retaining project quota history."""
        with self.storage.transaction() as db:
            db.execute("DELETE FROM api_cache WHERE account=?", (account,))
            db.execute(
                "DELETE FROM playlist_proposals WHERE json_extract(snapshot, '$.account_id') = ?",
                (account,),
            )
