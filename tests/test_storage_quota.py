"""FR-7 and TQ-6 fixture tests for persistence and preflight."""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import pytest

from youtube_mcp.quota import QuotaCost, QuotaLedger
from youtube_mcp.schemas import QuotaEstimate, ToolError
from youtube_mcp.storage import CACHE_TTL, ApiCache, Storage


@pytest.mark.parametrize("resource", CACHE_TTL)
def test_cache_scope_expiry_and_purge(tmp_path, resource):
    now = 0
    storage = Storage(tmp_path / "state.sqlite")
    cache = ApiCache(storage, clock=lambda: now)
    cache.put("alice", resource, "same-key", {"result": 1})
    cache.put("bob", resource, "same-key", {"result": 2})
    assert cache.get("alice", resource, "same-key") == {"result": 1}
    assert cache.get("bob", resource, "same-key") == {"result": 2}
    cache.purge_account("alice")
    assert cache.get("alice", resource, "same-key") is None
    now = CACHE_TTL[resource] - 1
    assert cache.get("bob", resource, "same-key") == {"result": 2}
    now += 1
    assert cache.get("bob", resource, "same-key") is None
    with closing(sqlite3.connect(storage.path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        assert db.execute("SELECT count(*) FROM api_cache").fetchone() == (0,)


def test_reservation_prevents_competing_budget_and_records_failed_attempt(tmp_path):
    storage = Storage(tmp_path / "state.sqlite")
    limits = QuotaCost(153, 1, 53)
    quota = QuotaLedger(storage, daily=limits, course_reserve=1)
    competitor = QuotaLedger(storage, daily=limits, course_reserve=1)
    calls = []
    with pytest.raises(OSError, match="fixture timeout"):
        with quota.reserve(QuotaEstimate(searches=1, reads=2, inserts=1)):
            with pytest.raises(ToolError, match="exceeds"):
                with competitor.reserve(QuotaEstimate(reads=1)):
                    calls.append("unexpected")
            quota.debit("search.list")
            quota.debit("videos.list")
            quota.debit("videos.list")
            calls.append("fixture transport")
            raise OSError("fixture timeout")
    assert calls == ["fixture transport"]
    assert quota.status()["used"] == {
        "course_units": 102, "search_calls": 1, "general_units": 2,
    }
    assert competitor.status()["reserved"]["course_units"] == 0
    competitor.check(QuotaEstimate(inserts=1))
    with pytest.raises(ToolError) as exc:
        competitor.check(QuotaEstimate(searches=1))
    assert exc.value.code == "QUOTA_BUDGET_EXCEEDED"


@pytest.mark.parametrize(
    ("before", "reset"),
    [
        ("2026-03-09T06:59:59+00:00", "2026-03-09T00:00:00-07:00"),
        ("2026-11-02T07:59:59+00:00", "2026-11-02T00:00:00-08:00"),
    ],
)
def test_pacific_reset_invalidates_previous_reservation(tmp_path, before, reset):
    now = datetime.fromisoformat(before).timestamp()
    quota = QuotaLedger(Storage(tmp_path / "state.sqlite"), clock=lambda: now)
    with quota.reserve(QuotaEstimate(reads=2)):
        quota.debit("videos.list")
        assert quota.status()["resets_at"] == reset
        now += 1
        assert datetime.fromtimestamp(now, timezone.utc) == datetime.fromisoformat(reset)
        with pytest.raises(ToolError):
            quota.debit("videos.list")
        assert quota.status()["used"]["course_units"] == 0
    quota.debit("videos.list")
    assert quota.status()["used"]["course_units"] == 1


@pytest.mark.parametrize("limits", [QuotaCost(10000, 0, 10000), QuotaCost(10000, 100, 0)])
def test_google_buckets_enforced_independently_of_course_budget(tmp_path, limits):
    quota = QuotaLedger(Storage(tmp_path / "state.sqlite"), daily=limits)
    with pytest.raises(ToolError):
        quota.check(QuotaEstimate(searches=1, reads=1))


def test_reservation_failure_rolls_back_claim(tmp_path):
    storage = Storage(tmp_path / "state.sqlite")
    quota = QuotaLedger(storage)
    with storage.transaction() as db:
        db.execute("CREATE TABLE fixture_claim (claimed INTEGER NOT NULL)")
        db.execute("INSERT INTO fixture_claim VALUES (0)")
        db.execute("""
            CREATE TRIGGER fail_reserve BEFORE INSERT ON quota_reservations
            BEGIN SELECT RAISE(ABORT, 'synthetic reservation failure'); END
        """)

    def claim(db):
        return db.execute("UPDATE fixture_claim SET claimed=1").rowcount == 1

    with pytest.raises(sqlite3.IntegrityError, match="synthetic reservation failure"):
        with quota.reserve_if(QuotaEstimate(inserts=1), claim):
            pytest.fail("Unexpected reservation")
    with storage.transaction() as db:
        assert db.execute("SELECT claimed FROM fixture_claim").fetchone() == (0,)


def test_quota_log_records_a_timestamp_per_call(tmp_path):
    """FR-7.1 and Appendix B.2: each logged call has its method, cost and time (#21)."""
    now = 1_790_000_000.5
    quota = QuotaLedger(Storage(tmp_path / "state.sqlite"), clock=lambda: now)
    quota.debit("search.list")
    now += 2
    quota.debit("playlists.insert")
    with closing(sqlite3.connect(quota.storage.path)) as db:
        rows = db.execute(
            "SELECT method, course_units, created_at FROM quota_attempts ORDER BY created_at"
        ).fetchall()
    assert rows == [("search.list", 100, 1_790_000_000.5), ("playlists.insert", 50, 1_790_000_002.5)]


def test_existing_quota_log_is_migrated(tmp_path):
    path = tmp_path / "old.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE quota_attempts (
            day TEXT NOT NULL, method TEXT NOT NULL, course_units INTEGER NOT NULL,
            search_calls INTEGER NOT NULL, general_units INTEGER NOT NULL)""")
        db.execute("INSERT INTO quota_attempts VALUES ('2026-12-01', 'videos.list', 1, 0, 1)")
    quota = QuotaLedger(Storage(path), clock=lambda: 1.0)
    Storage(path)  # A second open must not try to add the column again.
    quota.debit("videos.list")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT method, created_at FROM quota_attempts ORDER BY rowid").fetchall() == [
            ("videos.list", None), ("videos.list", 1.0),
        ]
