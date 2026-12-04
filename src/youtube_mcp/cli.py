"""Local OAuth commands and the stdio server entry point."""

import argparse
import asyncio
import json
import logging
import os
import re
import sqlite3
import sys
from contextlib import ExitStack, closing, contextmanager
from dataclasses import replace
from pathlib import Path

from platformdirs import user_data_path

from .approval import verify_write_approval
from .auth import AuthService, DesktopClient, GoogleOAuth, KeyringStore
from .engagement import EngagementArgs, EngagementService
from .playlists import PlaylistService
from .proposal_store import ProposalStore
from .provider import YouTubeDataProvider
from .quota import DEFAULT_DAILY, DEFAULT_RESERVE, READ_ATTEMPTS, QuotaLedger
from .recommendations import RecommendArgs, RecommendationService
from .schemas import ToolError
from .server import Tool, build_server, build_tools, run_stdio, tool_dispatcher
from .similarity import (
    GetVideoDetailsArgs,
    SimilarChannelsArgs,
    SimilarityService,
    SimilarVideosArgs,
    make_recommendation_scorer,
)
from .storage import ApiCache, Storage
from .web import DEFAULT_PORT, serve_web


def _config() -> DesktopClient:
    path = os.environ.get("YOUTUBE_MCP_OAUTH_CLIENT_FILE")
    if path:
        return DesktopClient.from_file(Path(path).expanduser())
    raise ToolError(
        "OAUTH_CONFIG_REQUIRED", "The Google Desktop OAuth client file is missing.",
        "Set YOUTUBE_MCP_OAUTH_CLIENT_FILE to the file path outside the repository.",
    )


def _quota_setting(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    if not value:
        return default
    if not re.fullmatch(r"[0-9]{1,9}", value):
        raise _quota_config_error()
    return int(value)


def _quota_config_error() -> ToolError:
    return ToolError(
        "QUOTA_CONFIG_INVALID", "The local quota settings are invalid.",
        "Set YOUTUBE_MCP_DAILY_BUDGET and YOUTUBE_MCP_QUOTA_RESERVE to whole numbers. "
        "The reserve cannot exceed the budget.",
    )


def _quota_ledger(storage: Storage) -> QuotaLedger:
    """Apply local budget settings without changing Google's project limits."""
    budget = _quota_setting("YOUTUBE_MCP_DAILY_BUDGET", DEFAULT_DAILY.course_units)
    reserve = _quota_setting("YOUTUBE_MCP_QUOTA_RESERVE", DEFAULT_RESERVE)
    if reserve > budget:
        raise _quota_config_error()
    return QuotaLedger(storage, daily=replace(DEFAULT_DAILY, course_units=budget), course_reserve=reserve)


def _state_path() -> Path:
    directory = user_data_path("high16-youtube-mcp", appauthor=False)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory / "state.sqlite"


@contextmanager
def _auth_lock(path: Path):
    # Separate from application state so login and logout can update quota and cache.
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN EXCLUSIVE")
        yield


def read_tools(provider, quota) -> list[Tool]:
    similarity = SimilarityService(provider, quota)
    recommendations = RecommendationService(provider, quota, scorer=make_recommendation_scorer())
    engagement = EngagementService(provider, quota)
    return [
        Tool("get_video_details", "Read video metadata.", GetVideoDetailsArgs, similarity.get_video_details),
        Tool("find_similar_videos", "Rank related videos.", SimilarVideosArgs, similarity.find_similar_videos),
        Tool("find_similar_channels", "Rank related channels.", SimilarChannelsArgs, similarity.find_similar_channels),
        Tool("recommend_videos", "Recommend from your library.", RecommendArgs, recommendations.recommend),
        Tool("analyze_engagement", "Analyze your YouTube library.", EngagementArgs, engagement.analyze),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage YouTube MCP, its local browser interface and authentication.")
    parser.add_argument("command", choices=("login", "logout", "status", "run", "web", "authorize-write", "live-check"))
    parser.add_argument("proposal_id", nargs="?")
    parser.add_argument("--skills-dir", type=Path, default=Path("skills"))
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Loopback port for the browser interface.")
    args = parser.parse_args(argv)
    if args.command == "web" and not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    if args.command == "authorize-write":
        if not args.proposal_id or not re.fullmatch(r"[a-f0-9]{32}", args.proposal_id):
            parser.error("authorize-write requires a valid proposal ID")
    elif args.proposal_id is not None:
        parser.error("Only authorize-write accepts a proposal ID")
    try:
        with ExitStack() as stack:
            storage = Storage(_state_path())
            # Logout must remain available when the quota settings are invalid.
            quota = QuotaLedger(storage) if args.command == "logout" else _quota_ledger(storage)
            proposals = ProposalStore(storage.path)
            cache = ApiCache(storage)
            oauth = GoogleOAuth()
            stack.callback(oauth.close)
            auth = AuthService(
                KeyringStore(), _config, oauth, purge=cache.purge_account_state,
                lock=lambda: _auth_lock(storage.path.with_name("auth-lock.sqlite")),
            )
            if args.command == "status":
                result = {"auth": auth.status(), "quota": quota.status()}
            elif args.command == "logout":
                result = auth.logout()
            else:
                provider = YouTubeDataProvider(auth.session, quota=quota, cache=cache)
                stack.callback(provider.close)
                if args.command in {"login", "authorize-write"}:
                    if not sys.stdin.isatty() or not sys.stdout.isatty():
                        raise ToolError(
                            "INTERACTIVE_LOGIN_REQUIRED", "Login requires an interactive terminal.",
                            "Run the OAuth command from your local terminal.",
                        )
                    if args.command == "login":
                        result = auth.login(provider.authorized_channel_id)
                    else:
                        reviewed = proposals.get(args.proposal_id)
                        result = auth.authorize_write(
                            lambda account: verify_write_approval(proposals, reviewed, account),
                            provider.authorized_channel_id,
                        )
                elif args.command == "live-check":
                    session = auth.session()
                    channel = provider.authorized_channel_id(session)
                    if not channel:
                        raise ToolError(
                            "NO_YOUTUBE_CHANNEL", "The current grant has no YouTube channel.",
                            "Check the test account's channel in YouTube.",
                        )
                    if channel != session.account.channel_id:
                        raise ToolError(
                            "ACCOUNT_CHANGED", "The YouTube channel differs from the saved login.",
                            "Sign in again with the intended channel.",
                        )
                    result = {
                        "live_check": "passed", "channel_verified": True,
                        "max_youtube_attempts": READ_ATTEMPTS,
                    }
                else:
                    logging.basicConfig(level=logging.WARNING)
                    logging.getLogger("youtube_mcp.server").setLevel(logging.INFO)
                    playlists = PlaylistService(provider, quota, proposals)
                    features = read_tools(provider, quota)
                    if args.command == "web":
                        dispatch = tool_dispatcher(build_tools(playlists, features, auth.status), quota.attempt_units)
                        serve_web(dispatch, storage.path, args.port)
                    else:
                        server = build_server(
                            playlists, args.skills_dir, features=features, auth_status=auth.status,
                            call_quota_units=quota.attempt_units,
                        )
                        asyncio.run(run_stdio(server))
                    return 0
            print(json.dumps(result))
            return 0
    except ToolError as error:
        print(json.dumps({"error": error.as_dict()}), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error):
        print("Local state could not be accessed.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
