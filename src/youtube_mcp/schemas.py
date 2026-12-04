"""Shared contract for feature services and the YouTube adapter."""

from dataclasses import dataclass
from typing import Annotated, ContextManager, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

VideoId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{11}$")]
ChannelId = Annotated[str, StringConstraints(pattern=r"^UC[A-Za-z0-9_-]{22}$")]
Language = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})*$", max_length=35)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Visibility = Literal["private", "unlisted", "public"]
Seconds = Annotated[int, Field(gt=0, le=10800, strict=True)]
Count = Annotated[int, Field(ge=1, le=20, strict=True)]
MAX_CANDIDATES = 50


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Video(Model):
    id: VideoId
    title: str
    channel_id: ChannelId
    channel_title: str
    duration_seconds: Annotated[int, Field(ge=0)]
    language: Language | None = None
    description: str = ""
    tags: tuple[str, ...] = ()
    category: str | None = None
    published_at: str | None = None
    available: bool = True
    private: bool = False
    live: bool = False


class Channel(Model):
    id: ChannelId
    title: str
    handle: str | None = None
    description: str = ""
    keywords: tuple[str, ...] = ()
    uploads_id: str | None = None


class LibraryEntry(Model):
    video: Video
    added_at: str | None = None


class Subscription(Model):
    channel: Channel
    subscribed_at: str | None = None


class UserLibrary(Model):
    likes: tuple[LibraryEntry, ...] = ()
    playlist_items: tuple[LibraryEntry, ...] = ()
    subscriptions: tuple[Subscription, ...] = ()
    truncated: bool = False


class PlaylistConstraints(Model):
    topic: Text
    max_seconds: Seconds
    target_seconds: Seconds | None = None
    min_seconds: Seconds | None = None
    language: Language | None = None
    count: Count | None = None
    title: Text | None = None
    visibility: Visibility = "private"
    seed_video_ids: Annotated[tuple[VideoId, ...], Field(max_length=20)] = ()

    @model_validator(mode="after")
    def validate_bounds(self):
        if self.min_seconds is not None and self.min_seconds > self.max_seconds:
            raise ValueError("Minimum duration must not exceed maximum duration")
        return self


class PlaylistProposal(Model):
    id: str
    account_id: str
    channel_id: ChannelId | None
    expires_at: int
    constraints: PlaylistConstraints
    videos: tuple[Video, ...]
    failures: tuple[str, ...]
    # Saved with the proposal so approval covers them and replays need no API call.
    category_names: dict[str, str] = Field(default_factory=dict)


class QuotaEstimate(Model):
    searches: int = 0
    reads: int = 0
    inserts: int = 0

    @property
    def units(self) -> int:
        return 100 * self.searches + self.reads + 50 * self.inserts


class ToolError(Exception):
    def __init__(self, code: str, message: str, recovery_hint: str):
        super().__init__(message)
        self.code = code
        self.recovery_hint = recovery_hint

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": str(self), "recovery_hint": self.recovery_hint}


@dataclass(frozen=True)
class Account:
    id: str
    channel_id: str | None
    can_write: bool


class YouTubeProvider(Protocol):
    def account(self) -> Account:
        """Return the locally established identity without a YouTube Data API call."""
        ...
    def search_videos(self, query: str, limit: int) -> list[str]: ...
    def search_channels(self, query: str, limit: int) -> list[str]: ...
    def videos(self, ids: list[str]) -> list[Video]: ...
    def channel(self, reference: str) -> Channel | None: ...
    def uploads(self, channel: Channel, limit: int) -> list[Video]: ...
    def library(self) -> UserLibrary: ...
    def category_names(self, region: str) -> dict[str, str]: ...
    def create_playlist(self, title: str, visibility: Visibility) -> str: ...
    def insert_item(self, playlist_id: str, video_id: str) -> None: ...


class Quota(Protocol):
    def check(self, estimate: QuotaEstimate) -> None: ...
    def reserve(self, estimate: QuotaEstimate) -> ContextManager[None]: ...
    def status(self) -> dict: ...
