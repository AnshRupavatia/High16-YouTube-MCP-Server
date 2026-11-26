"""Synthetic provider with a call recorder and per-method fault injection."""

from youtube_mcp.schemas import (
    Account,
    Channel,
    ToolError,
    UserLibrary,
    Video,
    Visibility,
)

FIXTURE_CHANNEL = Channel(id="UC" + "a" * 22, title="Fixture Channel", handle="@fixture")
FIXTURE_VIDEO = Video(
    id="00000000001", title="Fixture Video", channel_id=FIXTURE_CHANNEL.id,
    channel_title=FIXTURE_CHANNEL.title, duration_seconds=300, language="en",
)


class FixtureYouTubeProvider:
    def __init__(
        self,
        *,
        account: Account | None = Account("fixture", FIXTURE_CHANNEL.id, False),
        videos: tuple[Video, ...] = (FIXTURE_VIDEO,),
        channels: tuple[Channel, ...] = (FIXTURE_CHANNEL,),
        library: UserLibrary = UserLibrary(),
    ):
        self.identity = account
        self.video_data = {video.id: video for video in videos}
        self.channel_data = {channel.id: channel for channel in channels}
        self.library_data = library
        self.calls: list[tuple] = []
        self.errors: dict[str, ToolError] = {}
        self.playlists: dict[str, list[str]] = {}

    def _record(self, method: str, *arguments) -> None:
        self.calls.append((method, *arguments))
        if error := self.errors.get(method):
            raise ToolError(error.code, str(error), error.recovery_hint)

    def account(self) -> Account:
        if self.identity is None:
            raise ToolError("REAUTH_REQUIRED", "Login is required.", "Run the login command.")
        return self.identity

    def search_videos(self, query: str, limit: int) -> list[str]:
        self._record("search_videos", query, limit)
        return list(self.video_data)[:limit]

    def search_channels(self, query: str, limit: int) -> list[str]:
        self._record("search_channels", query, limit)
        return list(self.channel_data)[:limit]

    def videos(self, ids: list[str]) -> list[Video]:
        self._record("videos", tuple(ids))
        return [self.video_data[video_id] for video_id in ids if video_id in self.video_data]

    def channel(self, reference: str) -> Channel | None:
        self._record("channel", reference)
        return self.channel_data.get(reference) or next(
            (channel for channel in self.channel_data.values() if channel.handle == reference), None,
        )

    def uploads(self, channel: Channel, limit: int) -> list[Video]:
        self._record("uploads", channel.id, limit)
        return [video for video in self.video_data.values() if video.channel_id == channel.id][:limit]

    def library(self) -> UserLibrary:
        self.account()
        self._record("library")
        return self.library_data

    def category_names(self, region: str) -> dict[str, str]:
        self._record("category_names", region)
        return {"27": "Education"}

    def _require_write_account(self) -> None:
        account = self.account()
        if not account.channel_id:
            raise ToolError("NO_YOUTUBE_CHANNEL", "A channel is required.", "Create a YouTube channel.")
        if not account.can_write:
            raise ToolError("REAUTH_REQUIRED", "Write consent is required.", "Authorize playlist writes.")

    def create_playlist(self, title: str, visibility: Visibility) -> str:
        self._require_write_account()
        self._record("create_playlist", title, visibility)
        playlist_id = f"PLfixture{len(self.playlists) + 1}"
        self.playlists[playlist_id] = []
        return playlist_id

    def insert_item(self, playlist_id: str, video_id: str) -> None:
        self._require_write_account()
        self._record("insert_item", playlist_id, video_id)
        self.playlists[playlist_id].append(video_id)
