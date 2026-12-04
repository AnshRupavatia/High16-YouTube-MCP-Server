"""Launch the complete offline MCP demo with synthetic YouTube data."""

import argparse
import asyncio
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
from youtube_mcp.server import build_server, build_tools, run_stdio, tool_dispatcher
from youtube_mcp.web import DEFAULT_PORT, serve_web


def fixture_services(db_path: Path):
    provider = FixtureYouTubeProvider(
        account=Account("fixture", CH_SOURCE.id, True),
        videos=(SRC_VIDEO, SEARCH_SIMILAR, UPLOAD_SIMILAR),
        channels=(CH_SOURCE, CH_PEER),
        library=UserLibrary(likes=(LibraryEntry(video=SRC_VIDEO),), subscriptions=(Subscription(channel=CH_PEER),)),
    )
    quota = FixtureQuota()
    service = PlaylistService(provider, quota, ProposalStore(db_path))
    return service, read_tools(provider, quota)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    if args.web and not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    service, features = fixture_services(args.database)
    if args.web:
        dispatch = tool_dispatcher(build_tools(service, features), lambda: None)
        try:
            serve_web(dispatch, args.database, args.port, demo=True)
        except KeyboardInterrupt:
            pass
        return
    skills = Path(__file__).resolve().parents[1] / "skills"
    asyncio.run(run_stdio(build_server(service, skills, features=features)))


if __name__ == "__main__":
    main()
