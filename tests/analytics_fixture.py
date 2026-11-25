"""Synthetic fixture provider and stdio MCP runner for FR-3 and FR-4 tests."""

from __future__ import annotations

import asyncio
import sys
from contextlib import nullcontext
from pathlib import Path

from youtube_mcp.engagement import EngagementArgs, EngagementService
from youtube_mcp.playlists import PlaylistService
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.recommendations import RecommendArgs, RecommendationService
from youtube_mcp.schemas import (
    Account,
    Channel,
    LibraryEntry,
    QuotaEstimate,
    Subscription,
    ToolError,
    UserLibrary,
    Video,
)
from youtube_mcp.server import Tool, build_server, run_stdio

CH1 = Channel(id="UCaaaaaaaaaaaaaaaaaaaaaa", title="Science Lab", keywords=("physics", "optics"))
CH2 = Channel(id="UCbbbbbbbbbbbbbbbbbbbbbb", title="Code Craft", keywords=("python", "testing"))
CH3 = Channel(id="UCcccccccccccccccccccccc", title="History Hub", keywords=("ancient", "rome"))

LIKED_1 = Video(
    id="vidliked001", title="Quantum Optics Basics", channel_id=CH1.id, channel_title=CH1.title,
    duration_seconds=420, language="en", tags=("physics", "optics"), category="Science",
    published_at="2025-02-10T10:00:00Z",
)
LIKED_2 = Video(
    id="vidliked002", title="Python Typing Deep Dive", channel_id=CH2.id, channel_title=CH2.title,
    duration_seconds=900, language="en", tags=("python", "typing"), category="Education",
    published_at="2025-03-15T10:00:00Z",
)
PLAYLIST_1 = Video(
    id="vidplist001", title="Optics Lab Demo", channel_id=CH1.id, channel_title=CH1.title,
    duration_seconds=240, language="en", tags=("optics", "laser"), category="Science",
    published_at="2026-01-05T10:00:00Z",
)
CANDIDATE_1 = Video(
    id="vidcand0001", title="Advanced Optics Experiments", channel_id=CH1.id, channel_title=CH1.title,
    duration_seconds=480, language="en", tags=("optics", "physics"), category="Science",
    published_at="2026-02-01T10:00:00Z",
)
CANDIDATE_2 = Video(
    id="vidcand0002", title="Pytest Fixtures Guide", channel_id=CH2.id, channel_title=CH2.title,
    duration_seconds=700, language="en", tags=("python", "testing"), category="Education",
    published_at="2026-02-12T10:00:00Z",
)
CANDIDATE_LONG_ES = Video(
    id="vidcand0003", title="Historia de la Ciencia", channel_id=CH3.id, channel_title=CH3.title,
    duration_seconds=3000, language="es", tags=("history", "science"), category="History",
    published_at="2026-02-15T10:00:00Z",
)
CANDIDATE_PRIVATE = Video(
    id="vidpriv0001", title="Hidden Video", channel_id=CH1.id, channel_title=CH1.title,
    duration_seconds=300, language="en", private=True,
)


class FakeAnalyticsProvider:
    def __init__(self, authenticated: bool = True, library: UserLibrary | None = None):
        self.authenticated = authenticated
        self.calls: list[str] = []
        self._library = library if library is not None else UserLibrary(
            likes=(
                LibraryEntry(video=LIKED_1, added_at=None),
                LibraryEntry(video=LIKED_2, added_at="2025-04-01T00:00:00Z"),
            ),
            playlist_items=(
                LibraryEntry(video=PLAYLIST_1, added_at="2026-01-10T00:00:00Z"),
                LibraryEntry(video=LIKED_1, added_at="2026-01-12T00:00:00Z"),
            ),
            subscriptions=(
                Subscription(channel=CH1, subscribed_at="2025-01-20T00:00:00Z"),
                Subscription(channel=CH2, subscribed_at="2026-01-25T00:00:00Z"),
            ),
        )
        self._catalog = {
            v.id: v
            for v in (LIKED_1, LIKED_2, PLAYLIST_1, CANDIDATE_1, CANDIDATE_2, CANDIDATE_LONG_ES, CANDIDATE_PRIVATE)
        }

    def account(self) -> Account:
        self.calls.append("account")
        return Account(id="acct-1" if self.authenticated else "", channel_id=CH1.id, can_write=False)

    def library(self) -> UserLibrary:
        self.calls.append("library")
        return self._library

    def search_videos(self, query: str, limit: int) -> list[str]:
        self.calls.append(f"search_videos:{query}")
        return [LIKED_1.id, CANDIDATE_1.id, CANDIDATE_2.id, CANDIDATE_LONG_ES.id, CANDIDATE_PRIVATE.id][:limit]

    def search_channels(self, query: str, limit: int) -> list[str]:
        return [CH1.id, CH2.id][:limit]

    def videos(self, ids: list[str]) -> list[Video]:
        self.calls.append("videos")
        return [self._catalog[vid] for vid in ids if vid in self._catalog]

    def channel(self, reference: str) -> Channel | None:
        return CH1 if reference == CH1.id else None

    def uploads(self, channel: Channel, limit: int) -> list[Video]:
        self.calls.append(f"uploads:{channel.id}")
        return [CANDIDATE_1, CANDIDATE_2][:limit]

    def category_names(self, region: str) -> dict[str, str]:
        return {"28": "Science", "27": "Education"}

    def create_playlist(self, title: str, visibility: str) -> str:
        raise AssertionError("Analytics tests must never create playlists")

    def insert_item(self, playlist_id: str, video_id: str) -> None:
        raise AssertionError("Analytics tests must never insert items")


class FakeQuota:
    def __init__(self, remaining: int = 10000):
        self.remaining = remaining

    def check(self, estimate: QuotaEstimate) -> None:
        if estimate.units > self.remaining:
            raise ToolError("QUOTA_EXCEEDED", "Quota budget exceeded.", "Wait until daily reset.")

    def reserve(self, estimate: QuotaEstimate):
        self.check(estimate)
        return nullcontext()

    def status(self) -> dict:
        return {"remaining": self.remaining}


def main() -> None:
    db_path = Path(sys.argv[1])
    provider = FakeAnalyticsProvider(authenticated=True)
    quota = FakeQuota()
    playlists = PlaylistService(provider, ProposalStore(db_path), quota)
    rec_service = RecommendationService(provider, quota)
    eng_service = EngagementService(provider, quota)
    features = [
        Tool("recommend_videos", "Recommend videos from your library.", RecommendArgs, rec_service.recommend),
        Tool("analyze_engagement", "Analyze likes, playlists, and subscriptions.", EngagementArgs, eng_service.analyze),
    ]
    server = build_server(playlists, Path(__file__).resolve().parents[1] / "skills", features=features)
    asyncio.run(run_stdio(server))


if __name__ == "__main__":
    main()
