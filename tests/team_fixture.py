"""Launch the complete offline MCP demo with synthetic YouTube data."""

import asyncio
import sys
from pathlib import Path

from fixture_provider import FixtureYouTubeProvider
from playlist_fixture import FixtureQuota
from similarity_fixture import (
    CH_PEER,
    CH_SOURCE,
    SEARCH_SIMILAR,
    SRC_VIDEO,
    UPLOAD_SIMILAR,
)

from youtube_mcp.cli import read_tools
from youtube_mcp.playlists import PlaylistService
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.schemas import Account, LibraryEntry, Subscription, UserLibrary
from youtube_mcp.server import build_server, run_stdio


def main() -> None:
    provider = FixtureYouTubeProvider(
        account=Account("fixture", CH_SOURCE.id, True),
        videos=(SRC_VIDEO, SEARCH_SIMILAR, UPLOAD_SIMILAR),
        channels=(CH_SOURCE, CH_PEER),
        library=UserLibrary(likes=(LibraryEntry(video=SRC_VIDEO),), subscriptions=(Subscription(channel=CH_PEER),)),
    )
    quota = FixtureQuota()
    service = PlaylistService(provider, quota, ProposalStore(Path(sys.argv[1])))
    skills = Path(__file__).resolve().parents[1] / "skills"
    asyncio.run(run_stdio(build_server(service, skills, features=read_tools(provider, quota))))


if __name__ == "__main__":
    main()
