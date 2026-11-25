"""Synthetic fixture provider and stdio MCP runner for FR-1 and FR-2 tests."""

from __future__ import annotations

import asyncio
import sys
from contextlib import nullcontext
from pathlib import Path

from youtube_mcp.playlists import PlaylistService
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.schemas import (
    Account,
    Channel,
    QuotaEstimate,
    ToolError,
    UserLibrary,
    Video,
)
from youtube_mcp.server import Tool, build_server, run_stdio
from youtube_mcp.similarity import (
    GetVideoDetailsArgs,
    SimilarChannelsArgs,
    SimilarityService,
    SimilarVideosArgs,
)

CH_SOURCE = Channel(
    id="UCaaaaaaaaaaaaaaaaaaaaaa",
    title="Optics Academy",
    handle="@opticsacademy",
    description="Wave optics, photonics, and laser physics lectures.",
    keywords=("optics", "photonics", "laser"),
)
CH_PEER = Channel(
    id="UCbbbbbbbbbbbbbbbbbbbbbb",
    title="Photonics Lab",
    handle="@photonicslab",
    description="Laser physics, interferometry, and optical engineering.",
    keywords=("optics", "laser", "interferometry"),
)
CH_OTHER = Channel(
    id="UCcccccccccccccccccccccc",
    title="Baking Corner",
    handle="@bakingcorner",
    description="Sourdough bread and pastry recipes.",
    keywords=("baking", "sourdough", "pastry"),
)
CH_SPARSE = Channel(
    id="UCdddddddddddddddddddddd",
    title="New Optics Notes",
    handle="@newoptics",
    description="Fresh notes on optics.",
    keywords=("optics",),
)

SRC_VIDEO = Video(
    id="vidsrc00001",
    title="Introduction to Laser Interferometry",
    channel_id=CH_SOURCE.id,
    channel_title=CH_SOURCE.title,
    duration_seconds=600,
    language="en",
    description="Michelson interferometer principles and laser coherence.",
    tags=("optics", "laser", "interferometry"),
    category="Science",
    published_at="2026-01-10T10:00:00Z",
)
SRC_NO_TAGS = Video(
    id="vidnotag001",
    title="Wave Optics Diffraction",
    channel_id=CH_SOURCE.id,
    channel_title=CH_SOURCE.title,
    duration_seconds=540,
    language="en",
    description="Single slit diffraction and interference patterns in laser physics.",
    tags=(),
    category="Science",
    published_at="2026-01-15T10:00:00Z",
)
UPLOAD_SIMILAR = Video(
    id="vidup000001",
    title="Fabry Perot Interferometer Cavity",
    channel_id=CH_SOURCE.id,
    channel_title=CH_SOURCE.title,
    duration_seconds=620,
    language="en",
    description="Optical cavity resonance and laser interferometry modes.",
    tags=("optics", "laser"),
    category="Science",
    published_at="2026-01-20T10:00:00Z",
)
SEARCH_SIMILAR = Video(
    id="vidsrch0001",
    title="Laser Coherence and Interferometry Lab",
    channel_id=CH_PEER.id,
    channel_title=CH_PEER.title,
    duration_seconds=590,
    language="en",
    description="Hands-on laser interferometry setup and optics alignment.",
    tags=("optics", "interferometry"),
    category="Science",
    published_at="2026-02-01T10:00:00Z",
)
SEARCH_UNRELATED = Video(
    id="vidsrch0002",
    title="Sourdough Starter Fermentation",
    channel_id=CH_OTHER.id,
    channel_title=CH_OTHER.title,
    duration_seconds=1800,
    language="es",
    description="Wild yeast baking guide.",
    tags=("baking", "sourdough"),
    category="Howto",
    published_at="2026-02-05T10:00:00Z",
)
PRIVATE_VIDEO = Video(
    id="vidpriv0001",
    title="Private Optics Draft",
    channel_id=CH_SOURCE.id,
    channel_title=CH_SOURCE.title,
    duration_seconds=300,
    language="en",
    private=True,
)
UNAVAILABLE_VIDEO = Video(
    id="vidunavail1",
    title="Deleted Video",
    channel_id=CH_SOURCE.id,
    channel_title=CH_SOURCE.title,
    duration_seconds=300,
    language="en",
    available=False,
)
PEER_UPLOAD_2 = Video(
    id="vidpeer0002",
    title="Photonics Waveguide Basics",
    channel_id=CH_PEER.id,
    channel_title=CH_PEER.title,
    duration_seconds=550,
    language="en",
    tags=("photonics", "optics"),
    category="Science",
    published_at="2026-02-10T10:00:00Z",
)
PEER_UPLOAD_3 = Video(
    id="vidpeer0003",
    title="Optical Fiber Dispersion",
    channel_id=CH_PEER.id,
    channel_title=CH_PEER.title,
    duration_seconds=640,
    language="en",
    tags=("optics", "laser"),
    category="Science",
    published_at="2026-02-20T10:00:00Z",
)


class FakeSimilarityProvider:
    def __init__(self, extra_videos: list[Video] | None = None):
        self.calls: list[str] = []
        self._channels = {
            CH_SOURCE.id: CH_SOURCE,
            CH_PEER.id: CH_PEER,
            CH_OTHER.id: CH_OTHER,
            CH_SPARSE.id: CH_SPARSE,
        }
        self._handles = {ch.handle: ch for ch in self._channels.values() if ch.handle}
        catalog_list = [
            SRC_VIDEO,
            SRC_NO_TAGS,
            UPLOAD_SIMILAR,
            SEARCH_SIMILAR,
            SEARCH_UNRELATED,
            PRIVATE_VIDEO,
            UNAVAILABLE_VIDEO,
            PEER_UPLOAD_2,
            PEER_UPLOAD_3,
            *(extra_videos or []),
        ]
        self._videos = {v.id: v for v in catalog_list}
        self._uploads = {
            CH_SOURCE.id: [SRC_VIDEO, SRC_NO_TAGS, UPLOAD_SIMILAR],
            CH_PEER.id: [SEARCH_SIMILAR, PEER_UPLOAD_2, PEER_UPLOAD_3],
            CH_OTHER.id: [SEARCH_UNRELATED],
            CH_SPARSE.id: [],
        }

    def account(self) -> Account:
        self.calls.append("account")
        return Account(id="acct-1", channel_id=CH_SOURCE.id, can_write=False)

    def search_videos(self, query: str, limit: int) -> list[str]:
        self.calls.append(f"search_videos:{query}")
        return [SRC_VIDEO.id, SEARCH_SIMILAR.id, SEARCH_UNRELATED.id, PRIVATE_VIDEO.id][:limit]

    def search_channels(self, query: str, limit: int) -> list[str]:
        self.calls.append(f"search_channels:{query}")
        return [CH_SOURCE.id, CH_PEER.id, CH_OTHER.id][:limit]

    def videos(self, ids: list[str]) -> list[Video]:
        self.calls.append(f"videos:{len(ids)}")
        return [self._videos[vid] for vid in ids if vid in self._videos]

    def channel(self, reference: str) -> Channel | None:
        self.calls.append(f"channel:{reference}")
        if reference in self._channels:
            return self._channels[reference]
        return self._handles.get(reference)

    def uploads(self, channel: Channel, limit: int) -> list[Video]:
        self.calls.append(f"uploads:{channel.id}")
        return list(self._uploads.get(channel.id, []))[:limit]

    def library(self) -> UserLibrary:
        return UserLibrary()

    def category_names(self, region: str) -> dict[str, str]:
        return {"28": "Science", "26": "Howto"}

    def create_playlist(self, title: str, visibility: str) -> str:
        raise AssertionError("Similarity tests must never write playlists")

    def insert_item(self, playlist_id: str, video_id: str) -> None:
        raise AssertionError("Similarity tests must never insert playlist items")


class FakeQuota:
    def __init__(self, remaining: int = 10000):
        self.remaining = remaining

    def check(self, estimate: QuotaEstimate) -> None:
        if estimate.units > self.remaining:
            raise ToolError("QUOTA_BUDGET_EXCEEDED", "Quota budget exceeded.", "Wait until daily reset.")

    def reserve(self, estimate: QuotaEstimate):
        self.check(estimate)
        return nullcontext()

    def status(self) -> dict:
        return {"remaining": self.remaining}


def main() -> None:
    db_path = Path(sys.argv[1])
    provider = FakeSimilarityProvider()
    quota = FakeQuota()
    playlists = PlaylistService(provider, quota, ProposalStore(db_path))
    sim_service = SimilarityService(provider, quota)
    features = [
        Tool("get_video_details", "Fetch video metadata.", GetVideoDetailsArgs, sim_service.get_video_details),
        Tool("find_similar_videos", "Find similar YouTube videos.", SimilarVideosArgs, sim_service.find_similar_videos),
        Tool("find_similar_channels", "Find similar YouTube channels.", SimilarChannelsArgs, sim_service.find_similar_channels),
    ]
    server = build_server(playlists, Path(__file__).resolve().parents[1] / "skills", features=features)
    asyncio.run(run_stdio(server))


if __name__ == "__main__":
    main()
