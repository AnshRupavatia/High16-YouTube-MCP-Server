"""Per-attempt accounting and preflight reservations for one Cloud project."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from sqlite3 import Connection
from time import time
from uuid import uuid4
from zoneinfo import ZoneInfo

from .schemas import QuotaEstimate, ToolError
from .storage import Storage

READ_ATTEMPTS = 2


@dataclass(frozen=True)
class QuotaCost:
    course_units: int = 0
    search_calls: int = 0
    general_units: int = 0

    def values(self) -> tuple[int, int, int]:
        return self.course_units, self.search_calls, self.general_units

    def fits(self, capacity: "QuotaCost") -> bool:
        return all(cost <= limit for cost, limit in zip(self.values(), capacity.values()))

    def __add__(self, other: "QuotaCost") -> "QuotaCost":
        return QuotaCost(*(a + b for a, b in zip(self.values(), other.values())))

    def __sub__(self, other: "QuotaCost") -> "QuotaCost":
        return QuotaCost(*(a - b for a, b in zip(self.values(), other.values())))


DEFAULT_DAILY = QuotaCost(10000, 100, 10000)
DEFAULT_RESERVE = 500
READ_COST = QuotaCost(1, 0, 1)
INSERT_COST = QuotaCost(50, 0, 50)
METHOD_COST = {
    "search.list": QuotaCost(100, 1, 0),
    "videos.list": READ_COST,
    "channels.list": READ_COST,
    "playlists.list": READ_COST,
    "playlistItems.list": READ_COST,
    "subscriptions.list": READ_COST,
    "videoCategories.list": READ_COST,
    "playlists.insert": INSERT_COST,
    "playlistItems.insert": INSERT_COST,
}


def _cost(estimate: QuotaEstimate) -> QuotaCost:
    if min(estimate.searches, estimate.reads, estimate.inserts) < 0:
        raise ValueError("Quota estimates must be nonnegative.")
    return QuotaCost(estimate.units, estimate.searches, estimate.reads + 50 * estimate.inserts)


def _over_budget() -> ToolError:
    return ToolError(
        "QUOTA_BUDGET_EXCEEDED",
        "This call or workflow exceeds its available quota.",
        "Reduce the request or retry after the midnight Pacific reset.",
    )


def _youtube_exhausted() -> ToolError:
    return ToolError(
        "QUOTA_EXCEEDED",
        "YouTube reported that today's API quota is used up, so no further calls are made.",
        "Retry after the midnight Pacific reset. Cached results remain available.",
    )


class QuotaLedger:
    def __init__(
        self,
        storage: Storage,
        *,
        daily: QuotaCost = DEFAULT_DAILY,
        course_reserve: int = DEFAULT_RESERVE,
        clock: Callable[[], float] = time,
    ):
        if not QuotaCost().fits(daily) or not 0 <= course_reserve <= daily.course_units:
            raise ValueError("Quota limits and reserve must be nonnegative and reserve must fit.")
        self.storage = storage
        self.daily = daily
        self.course_reserve = course_reserve
        self.capacity = daily - QuotaCost(course_reserve)
        self.clock = clock
        self.pacific = ZoneInfo("America/Los_Angeles")
        self._active: ContextVar[str | None] = ContextVar("quota_reservation", default=None)
        self._attempt_units: ContextVar[int] = ContextVar("quota_attempt_units", default=0)

    def attempt_units(self) -> int:
        """Return attempted course units in the current request context."""
        return self._attempt_units.get()

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self.clock(), self.pacific)

    @staticmethod
    def _totals(db: Connection, day: str) -> tuple[QuotaCost, QuotaCost]:
        sums = """COALESCE(SUM(course_units), 0), COALESCE(SUM(search_calls), 0),
                  COALESCE(SUM(general_units), 0)"""
        used = db.execute(f"SELECT {sums} FROM quota_attempts WHERE day=?", (day,)).fetchone()
        held = db.execute(f"SELECT {sums} FROM quota_reservations WHERE day=?", (day,)).fetchone()
        return QuotaCost(*used), QuotaCost(*held)

    @staticmethod
    def _exhausted(db: Connection, day: str) -> bool:
        return db.execute("SELECT 1 FROM quota_exhausted WHERE day=?", (day,)).fetchone() is not None

    def mark_exhausted(self) -> None:
        """Stop further YouTube calls until the Pacific reset after quotaExceeded (FR-7.4)."""
        with self.storage.transaction() as db:
            day = self._now().date().isoformat()
            db.execute("DELETE FROM quota_exhausted WHERE day < ?", (day,))
            db.execute("INSERT OR IGNORE INTO quota_exhausted VALUES (?, ?)", (day, self.clock()))

    def _available(self, db: Connection, day: str) -> QuotaCost:
        used, held = self._totals(db, day)
        return self.capacity - used - held

    def check(self, estimate: QuotaEstimate) -> None:
        with self.storage.transaction() as db:
            day = self._now().date().isoformat()
            if self._exhausted(db, day):
                raise _youtube_exhausted()
            if not _cost(estimate).fits(self._available(db, day)):
                raise _over_budget()

    @contextmanager
    def reserve(self, estimate: QuotaEstimate) -> Iterator[None]:
        with self.reserve_if(estimate):
            yield

    def operation(self, estimate: QuotaEstimate):
        """Use the caller's reservation or reserve the bounded standalone call."""
        return self.reserve(estimate) if self._active.get() is None else nullcontext()

    @contextmanager
    def reserve_if(
        self,
        estimate: QuotaEstimate,
        claim: Callable[[Connection], bool] | None = None,
    ) -> Iterator[bool]:
        """Commit a claim and its quota reservation in the same SQLite transaction."""
        if self._active.get() is not None:
            raise RuntimeError("Quota workflow reservations cannot be nested.")
        cost = _cost(estimate)
        reservation = uuid4().hex
        with self.storage.transaction() as db:
            day = self._now().date().isoformat()
            if self._exhausted(db, day):
                raise _youtube_exhausted()
            if not cost.fits(self._available(db, day)):
                raise _over_budget()
            claimed = claim is None or claim(db)
            if claimed:
                db.execute("DELETE FROM quota_reservations WHERE day < ?", (day,))
                db.execute("INSERT INTO quota_reservations VALUES (?, ?, ?, ?, ?)", (reservation, day, *cost.values()))
        if not claimed:
            yield False
            return
        token = self._active.set(reservation)
        try:
            yield True
        finally:
            self._active.reset(token)
            with self.storage.transaction() as db:
                db.execute("DELETE FROM quota_reservations WHERE id=?", (reservation,))

    def debit(self, method: str) -> None:
        """Record each outbound attempt before transport, even if it later fails."""
        cost = METHOD_COST[method]
        with self.storage.transaction() as db:
            day = self._now().date().isoformat()
            if self._exhausted(db, day):
                raise _youtube_exhausted()
            reservation = self._active.get()
            if reservation is None:
                if not cost.fits(self._available(db, day)):
                    raise _over_budget()
            else:
                row = db.execute(
                    """SELECT course_units, search_calls, general_units FROM quota_reservations
                       WHERE id=? AND day=?""",
                    (reservation, day),
                ).fetchone()
                if row is None or not cost.fits(QuotaCost(*row)):
                    raise _over_budget()
                remaining = QuotaCost(*row) - cost
                db.execute(
                    """UPDATE quota_reservations SET course_units=?, search_calls=?, general_units=?
                       WHERE id=?""",
                    (*remaining.values(), reservation),
                )
            db.execute(
                """INSERT INTO quota_attempts (day, method, course_units, search_calls, general_units, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (day, method, *cost.values(), self.clock()),
            )
        self._attempt_units.set(self._attempt_units.get() + cost.course_units)

    def status(self) -> dict:
        with self.storage.transaction() as db:
            today = self._now().date()
            used, held = self._totals(db, today.isoformat())
            exhausted = self._exhausted(db, today.isoformat())
        reset = datetime.combine(today + timedelta(days=1), datetime.min.time(), self.pacific)
        remaining = self.capacity - used - held
        return {
            "usage_scope": "tracked_by_this_server",
            "youtube_quota_exhausted": exhausted,
            "resets_at": reset.isoformat(),
            "course_reserve": self.course_reserve,
            "limits": asdict(self.daily),
            "used": asdict(used),
            "reserved": asdict(held),
            "remaining": {name: max(0, value) for name, value in asdict(remaining).items()},
        }
