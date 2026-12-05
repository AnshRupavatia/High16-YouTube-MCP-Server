"""Bounded, quota-accounted YouTube Data API v3 adapter."""

import json
import re
import shlex
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from ssl import TLSVersion, create_default_context
from time import sleep
from typing import Any

import httpx
from pydantic import TypeAdapter

from .playlist_selection import parse_duration
from .quota import READ_ATTEMPTS, QuotaLedger
from .schemas import (
    Account,
    Channel,
    LibraryEntry,
    QuotaEstimate,
    Subscription,
    ToolError,
    UserLibrary,
    Video,
    Visibility,
)
from .storage import ApiCache, Resource

API_ROOT = "https://www.googleapis.com/youtube/v3"
PAGE_SIZE = 50
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
OPAQUE_ID = re.compile(r"[A-Za-z0-9_-]{1,150}")
LANGUAGE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
VIDEO_PARTS = "snippet,contentDetails,status"
CHANNEL_PARTS = "snippet,contentDetails,brandingSettings"
MAX_VIDEO_IDS = 500
LIBRARY_PAGES = 2
LIBRARY_PLAYLISTS = 5
LIBRARY_READS = (2 * LIBRARY_PAGES + 1 + 2 * LIBRARY_PLAYLISTS * LIBRARY_PAGES) * READ_ATTEMPTS
MAX_UPLOAD_READS = 3 * READ_ATTEMPTS
TRANSIENT_STATUS = {500, 502, 503, 504}
SEARCH_RESULTS = TypeAdapter(list[str])
VIDEO_RESULTS = TypeAdapter(list[Video])
CHANNEL_RESULT = TypeAdapter(Channel | None)
LIBRARY_RESULT = TypeAdapter(UserLibrary)
CATEGORY_RESULTS = TypeAdapter(dict[str, str])


@dataclass(frozen=True)
class AuthorizedSession:
    account: Account
    access_token: str = field(repr=False)


def _error(code: str, message: str, hint: str) -> ToolError:
    return ToolError(code, message, hint)


def _unreadable(write: bool) -> ToolError:
    if write:
        return _error("NETWORK_ERROR", "YouTube returned an unreadable write result.", "Reconcile the remote state.")
    return _error("UPSTREAM_ERROR", "YouTube returned an unreadable response.", "Try again later.")


def _status_error(status: int, reasons: set[str], resource: str, write: bool) -> ToolError:
    if reasons & {"quotaExceeded", "dailyLimitExceeded", "dailyLimitExceededUnreg"}:
        return _error("QUOTA_EXCEEDED", "YouTube quota is exhausted.", "Wait for the daily reset.")
    if status == 429 or reasons & {"rateLimitExceeded", "userRateLimitExceeded"}:
        return _error("RATE_LIMITED", "YouTube rate limited the request.", "Wait before trying again.")
    if "youtubeSignupRequired" in reasons:
        return _error("NO_YOUTUBE_CHANNEL", "This account has no YouTube channel.", "Create a channel first.")
    if status == 401 or reasons & {"authError", "invalidCredentials", "insufficientPermissions"}:
        return _error("REAUTH_REQUIRED", "YouTube authorization is required.", "Run login with the required scope.")
    if status == 408:
        return _error("UPSTREAM_TIMEOUT", "YouTube timed out.", "Check the remote state before retrying a write.")
    if status >= 500:
        if write:
            return _error("NETWORK_ERROR", "YouTube did not confirm the write.", "Reconcile the remote state.")
        return _error("UPSTREAM_ERROR", "YouTube is temporarily unavailable.", "Try again later.")
    if "videoNotFound" in reasons or (resource == "videos" and status == 404):
        return _error("VIDEO_UNAVAILABLE", "The video is unavailable.", "Choose an accessible video.")
    if "playlistNotFound" in reasons or (resource == "playlistItems" and status == 404):
        return _error("PLAYLIST_NOT_FOUND", "The playlist was not found.", "Choose an accessible playlist.")
    if resource == "playlistItems" and write and reasons & {"videoNotAllowed", "videoNotEmbeddable"}:
        return _error("ITEM_FORBIDDEN", "YouTube refused this playlist item.", "Choose another video.")
    return _error("UPSTREAM_ERROR", "YouTube rejected the request.", "Check access and the request parameters.")


def _reasons(response: httpx.Response) -> set[str]:
    try:
        errors = response.json()["error"]["errors"]
        return {entry["reason"] for entry in errors if isinstance(entry.get("reason"), str)}
    except (ValueError, KeyError, TypeError, AttributeError):
        return set()


def _video(item: dict) -> Video:
    snippet = item["snippet"]
    status = item.get("status", {})
    raw_duration = item["contentDetails"].get("duration")
    language = snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage")
    if not isinstance(language, str) or len(language) > 35 or not LANGUAGE.fullmatch(language):
        language = None
    return Video(
        id=item["id"], title=snippet["title"], channel_id=snippet["channelId"],
        channel_title=snippet.get("channelTitle", ""), description=snippet.get("description", ""),
        duration_seconds=parse_duration(raw_duration) if raw_duration is not None else 0,
        tags=tuple(snippet.get("tags") or ()), language=language,
        category=snippet.get("categoryId"), published_at=snippet.get("publishedAt"),
        private=status.get("privacyStatus") == "private",
        available=status.get("uploadStatus", "processed") == "processed",
        live=snippet.get("liveBroadcastContent") in {"live", "upcoming"},
    )


def _channel(item: dict) -> Channel:
    snippet = item["snippet"]
    custom_url = snippet.get("customUrl", "")
    keywords = item.get("brandingSettings", {}).get("channel", {}).get("keywords", "")
    try:
        topics = tuple(shlex.split(keywords))
    except ValueError:
        topics = tuple(keywords.split())
    return Channel(
        id=item["id"], title=snippet["title"], description=snippet.get("description", ""),
        handle=custom_url if custom_url.startswith("@") else None, keywords=topics,
        uploads_id=item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads"),
    )


def _normalized(normalize: Callable[..., Any], *args):
    try:
        return normalize(*args)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise _unreadable(False) from None


class YouTubeDataProvider:
    def __init__(
        self,
        get_session: Callable[[], AuthorizedSession],
        *,
        quota: QuotaLedger,
        cache: ApiCache,
        transport: httpx.BaseTransport | None = None,
        wait: Callable[[float], None] = sleep,
    ):
        self.get_session = get_session
        self.quota = quota
        self.cache = cache
        self._bound_write: ContextVar[AuthorizedSession | None] = ContextVar("bound_write", default=None)
        self.wait = wait
        context = create_default_context()
        context.minimum_version = TLSVersion.TLSv1_2
        self.client = httpx.Client(
            transport=transport, verify=context, timeout=10,
            follow_redirects=False, trust_env=False,
        )

    def close(self) -> None:
        self.client.close()

    def _session(self) -> AuthorizedSession:
        session = self.get_session()
        if not session.access_token:
            raise _error("REAUTH_REQUIRED", "YouTube authorization is required.", "Run the login command.")
        return session

    def account(self) -> Account:
        return self._session().account

    def authorized_channel_id(self, session: AuthorizedSession) -> str | None:
        """Resolve the channel represented by a freshly authorized token."""
        with self.quota.operation(QuotaEstimate(reads=READ_ATTEMPTS)):
            items, more = self._items(session, "channels", {"part": "id", "mine": "true"}, limit=2)
        if not items:
            return None
        if len(items) != 1 or more:
            raise _error(
                "CHANNEL_AMBIGUOUS", "Google returned multiple authorized YouTube channels.",
                "Sign in with credentials for a single YouTube channel.",
            )
        channel_id = items[0].get("id")
        if not isinstance(channel_id, str) or not CHANNEL_ID.fullmatch(channel_id):
            raise _unreadable(False)
        return channel_id

    def _cached(
        self, session: AuthorizedSession, resource: Resource, key_parts: tuple,
        codec: TypeAdapter, estimate: QuotaEstimate, fetch: Callable[[], Any],
    ):
        account = session.account
        key = json.dumps((account.channel_id, *key_parts), separators=(",", ":"))
        cached = self.cache.get(account.id, resource, key)
        if cached is not None:
            return codec.validate_python(cached["value"])
        with self.quota.operation(estimate):
            value = fetch()
        self.cache.put(account.id, resource, key, {"value": codec.dump_python(value, mode="json")})
        return value

    def _request(self, session: AuthorizedSession, resource: str, params: dict, *, body: dict | None = None) -> dict:
        write = body is not None
        attempts = 1 if write else READ_ATTEMPTS
        method = f"{resource}.{'insert' if write else 'list'}"
        for attempt in range(attempts):
            self.quota.debit(method)
            try:
                response = self.client.request(
                    "POST" if write else "GET", f"{API_ROOT}/{resource}", params=params,
                    json=body, headers={"Authorization": f"Bearer {session.access_token}"},
                )
            except httpx.TimeoutException:
                error = _error(
                    "UPSTREAM_TIMEOUT", "The YouTube request timed out.", "Check the remote state before retrying.",
                )
                retryable = True
            except httpx.TransportError:
                error = _error("NETWORK_ERROR", "The YouTube request failed in transit.", "Check the connection.")
                retryable = True
            else:
                if response.is_success:
                    try:
                        data = response.json()
                        if isinstance(data, dict):
                            return data
                    except ValueError:
                        pass
                    raise _unreadable(write)
                error = _status_error(response.status_code, _reasons(response), resource, write)
                retryable = response.status_code in TRANSIENT_STATUS and error.code == "UPSTREAM_ERROR"
            if not retryable or attempt + 1 == attempts:
                raise error
            self.wait(0.25 * 2**attempt)
        raise AssertionError("At least one request attempt is required.")

    def _items(
        self, session: AuthorizedSession, resource: str, params: dict, *,
        limit: int, pages: int = 1,
    ) -> tuple[list[dict], bool]:
        items: list[dict] = []
        token = None
        seen_tokens = set()
        for _ in range(pages):
            query = {**params, "maxResults": min(PAGE_SIZE, limit - len(items))}
            if token:
                query["pageToken"] = token
            data = self._request(session, resource, query)
            page = data.get("items", [])
            token = data.get("nextPageToken")
            if not isinstance(page, list) or any(not isinstance(item, dict) for item in page):
                raise _unreadable(False)
            if token is not None and not isinstance(token, str):
                raise _unreadable(False)
            items.extend(page)
            if len(items) >= limit or not token or token in seen_tokens:
                break
            seen_tokens.add(token)
        return items[:limit], len(items) > limit or bool(token)

    def _search(self, query: str, limit: int, kind: str) -> list[str]:
        if not query.strip() or not 1 <= limit <= PAGE_SIZE:
            raise _error("INVALID_INPUT", "Search requires a query and a limit from 1 to 50.", "Adjust the search.")
        session = self._session()
        return self._cached(
            session, "search", (kind, query, limit), SEARCH_RESULTS, QuotaEstimate(searches=READ_ATTEMPTS),
            lambda: self._search_ids(session, query, limit, kind),
        )

    def _search_ids(self, session: AuthorizedSession, query: str, limit: int, kind: str) -> list[str]:
        items, _ = self._items(
            session, "search", {"part": "snippet", "q": query, "type": kind}, limit=limit,
        )
        key = f"{kind}Id"
        pattern = VIDEO_ID if kind == "video" else CHANNEL_ID
        ids = _normalized(lambda: [item["id"].get(key) for item in items])
        return list(dict.fromkeys(value for value in ids if isinstance(value, str) and pattern.fullmatch(value)))

    def search_videos(self, query: str, limit: int) -> list[str]:
        return self._search(query, limit, "video")

    def search_channels(self, query: str, limit: int) -> list[str]:
        return self._search(query, limit, "channel")

    def _videos(self, session: AuthorizedSession, ids: list[str]) -> list[Video]:
        found = {}
        for start in range(0, len(ids), PAGE_SIZE):
            batch = ids[start:start + PAGE_SIZE]
            data = self._request(session, "videos", {"part": VIDEO_PARTS, "id": ",".join(batch)})
            videos = _normalized(lambda: [_video(item) for item in data["items"]])
            found.update((video.id, video) for video in videos if video.id in batch)
        return [found[video_id] for video_id in ids if video_id in found]

    def videos(self, ids: list[str]) -> list[Video]:
        if len(ids) > MAX_VIDEO_IDS or any(not VIDEO_ID.fullmatch(video_id) for video_id in ids):
            raise _error("INVALID_ID", "The video ID list is invalid.", "Use up to 500 valid YouTube video IDs.")
        if not ids:
            return []
        session = self._session()
        unique = list(dict.fromkeys(ids))
        batches = (len(unique) + PAGE_SIZE - 1) // PAGE_SIZE
        return self._cached(
            session, "metadata", ("videos", *unique), VIDEO_RESULTS, QuotaEstimate(reads=batches * READ_ATTEMPTS),
            lambda: self._videos(session, unique),
        )

    @staticmethod
    def _channel_filter(reference: str) -> dict[str, str]:
        if CHANNEL_ID.fullmatch(reference):
            return {"id": reference}
        if reference.startswith("@") and 2 <= len(reference) <= 100 and not any(
            char.isspace() or char in "/?#@" for char in reference[1:]
        ):
            return {"forHandle": reference}
        raise _error("INVALID_ID", "The channel reference is invalid.", "Use a channel ID or @handle.")

    def _channel(self, session: AuthorizedSession, channel_filter: dict[str, str]) -> Channel | None:
        items, _ = self._items(session, "channels", {"part": CHANNEL_PARTS, **channel_filter}, limit=1)
        return _normalized(_channel, items[0]) if items else None

    def channel(self, reference: str) -> Channel | None:
        channel_filter = self._channel_filter(reference)
        session = self._session()
        return self._cached(
            session, "metadata", ("channel", reference), CHANNEL_RESULT, QuotaEstimate(reads=READ_ATTEMPTS),
            lambda: self._channel(session, channel_filter),
        )

    def _playlist_entries(
        self, session: AuthorizedSession, playlist_id: str, limit: int, pages: int,
    ) -> tuple[list[tuple[str, str | None]], bool]:
        if not OPAQUE_ID.fullmatch(playlist_id):
            raise _error("INVALID_ID", "The playlist ID is invalid.", "Use a valid YouTube playlist ID.")
        items, truncated = self._items(
            session, "playlistItems", {"part": "contentDetails,snippet", "playlistId": playlist_id},
            limit=limit, pages=pages,
        )
        entries = _normalized(lambda: [
            (item["contentDetails"].get("videoId"), item.get("snippet", {}).get("publishedAt")) for item in items
        ])
        return [
            (video_id, added) for video_id, added in entries
            if isinstance(video_id, str) and VIDEO_ID.fullmatch(video_id)
        ], truncated

    def uploads(self, channel: Channel, limit: int) -> list[Video]:
        if not 1 <= limit <= PAGE_SIZE:
            raise _error("INVALID_INPUT", "Upload limits must be from 1 to 50.", "Adjust the upload limit.")
        session = self._session()
        requests = 2 if channel.uploads_id else 3
        return self._cached(
            session, "metadata", ("uploads", channel.id, channel.uploads_id, limit), VIDEO_RESULTS,
            QuotaEstimate(reads=requests * READ_ATTEMPTS), lambda: self._uploads(session, channel, limit),
        )

    def _uploads(self, session: AuthorizedSession, channel: Channel, limit: int) -> list[Video]:
        source = channel if channel.uploads_id else self._channel(session, {"id": channel.id})
        if source is None or not source.uploads_id:
            return []
        try:
            entries, _ = self._playlist_entries(session, source.uploads_id, limit, 1)
        except ToolError as error:
            if error.code == "PLAYLIST_NOT_FOUND":
                return []
            raise
        return self._videos(session, list(dict.fromkeys(video_id for video_id, _ in entries)))

    def library(self) -> UserLibrary:
        session = self._session()
        # Likes, subscriptions, one owned-playlist page, and item/detail pages per playlist.
        return self._cached(
            session, "library", ("library",), LIBRARY_RESULT, QuotaEstimate(reads=LIBRARY_READS),
            lambda: self._library(session),
        )

    def _library(self, session: AuthorizedSession) -> UserLibrary:
        limit = PAGE_SIZE * LIBRARY_PAGES
        likes, likes_more = self._items(
            session, "videos", {"part": VIDEO_PARTS, "myRating": "like"}, limit=limit, pages=LIBRARY_PAGES,
        )
        subscriptions, subscriptions_more = self._items(
            session, "subscriptions", {"part": "snippet", "mine": "true"}, limit=limit, pages=LIBRARY_PAGES,
        )
        playlists, playlists_more = self._items(
            session, "playlists", {"part": "id", "mine": "true"}, limit=LIBRARY_PLAYLISTS,
        )
        entries = []
        for playlist in playlists:
            playlist_id = _normalized(lambda: playlist["id"])
            page, more = self._playlist_entries(session, playlist_id, limit, LIBRARY_PAGES)
            entries.extend(page)
            playlists_more |= more
        videos = {video.id: video for video in self._videos(session, list(dict.fromkeys(v for v, _ in entries)))}
        return _normalized(
            lambda: UserLibrary(
                likes=tuple(LibraryEntry(video=_video(item)) for item in likes),
                subscriptions=tuple(_subscription(item) for item in subscriptions),
                playlist_items=tuple(
                    LibraryEntry(video=videos[video_id], added_at=added)
                    for video_id, added in entries if video_id in videos
                ),
                truncated=likes_more or subscriptions_more or playlists_more,
            )
        )

    def category_names(self, region: str) -> dict[str, str]:
        if not re.fullmatch(r"[A-Za-z]{2}", region):
            raise _error("INVALID_INPUT", "A two-letter region code is required.", "Use a region such as US.")
        session = self._session()
        region = region.upper()
        return self._cached(
            session, "metadata", ("categories", region), CATEGORY_RESULTS, QuotaEstimate(reads=READ_ATTEMPTS),
            lambda: self._category_names(session, region),
        )

    def _category_names(self, session: AuthorizedSession, region: str) -> dict[str, str]:
        data = self._request(session, "videoCategories", {"part": "snippet", "regionCode": region})
        return _normalized(lambda: {item["id"]: item["snippet"]["title"] for item in data["items"]})

    def _write_session(self) -> AuthorizedSession:
        session = self._bound_write.get() or self._session()
        if not session.account.channel_id:
            raise _error("NO_YOUTUBE_CHANNEL", "This account has no YouTube channel.", "Create a channel first.")
        if not session.account.can_write:
            raise _error("REAUTH_REQUIRED", "Playlist write authorization is required.", "Grant explicit write access.")
        return session

    @contextmanager
    def bind_write_account(self, expected: Account) -> Iterator[None]:
        """Use a single verified session for the complete confirmed write."""
        session = self._write_session()
        if (session.account.id, session.account.channel_id) != (expected.id, expected.channel_id):
            raise _error("ACCOUNT_CHANGED", "The account or channel changed.", "Generate a new preview.")
        token = self._bound_write.set(session)
        try:
            yield
        finally:
            self._bound_write.reset(token)

    def create_playlist(self, title: str, visibility: Visibility) -> str:
        data = self._request(
            self._write_session(), "playlists", {"part": "id,snippet,status"},
            body={"snippet": {"title": title}, "status": {"privacyStatus": visibility}},
        )
        return _write_id(data)

    def insert_item(self, playlist_id: str, video_id: str) -> None:
        if not OPAQUE_ID.fullmatch(playlist_id) or not VIDEO_ID.fullmatch(video_id):
            raise _error("INVALID_ID", "The playlist or video ID is invalid.", "Use valid YouTube IDs.")
        data = self._request(
            self._write_session(), "playlistItems", {"part": "id,snippet"},
            body={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
        )
        _write_id(data)


def _subscription(item: dict) -> Subscription:
    snippet = item["snippet"]
    return Subscription(
        channel=Channel(
            id=snippet["resourceId"]["channelId"], title=snippet["title"], description=snippet.get("description", ""),
        ),
        subscribed_at=snippet.get("publishedAt"),
    )


def _write_id(data: dict) -> str:
    value = data.get("id")
    if not isinstance(value, str) or not OPAQUE_ID.fullmatch(value):
        raise _unreadable(True)
    return value
