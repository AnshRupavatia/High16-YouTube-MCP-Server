"""User engagement analysis across likes, subscriptions, and playlists (FR-4)."""

from __future__ import annotations

from collections import Counter
from contextlib import nullcontext
from statistics import mean, median
from typing import Annotated, Literal

from pydantic import StringConstraints, model_validator

from .categories import category_label, category_names
from .provider import LIBRARY_READS, MAX_UPLOAD_READS
from .quota import READ_ATTEMPTS
from .schemas import (
    LibraryEntry,
    Model,
    Quota,
    QuotaEstimate,
    Subscription,
    ToolError,
    UserLibrary,
    Video,
    YouTubeProvider,
)

PeriodStr = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2]|Q[1-4])$")]

DURATION_BUCKETS: tuple[tuple[str, int, int | None], ...] = (
    ("<5m", 0, 300),
    ("5-10m", 300, 600),
    ("10-20m", 600, 1200),
    ("20-40m", 1200, 2400),
    (">40m", 2400, None),
)


class EngagementArgs(Model):
    granularity: Literal["month", "quarter"] = "month"
    period_a: PeriodStr | None = None
    period_b: PeriodStr | None = None

    @model_validator(mode="after")
    def validate_periods(self):
        if (self.period_a is None) != (self.period_b is None):
            raise ValueError("Provide both period_a and period_b when comparing periods.")
        return self


def _to_period(iso_ts: str | None, granularity: Literal["month", "quarter"]) -> str | None:
    if not iso_ts or len(iso_ts) < 7:
        return None
    year = iso_ts[:4]
    month_str = iso_ts[5:7]
    if not (year.isdigit() and month_str.isdigit()):
        return None
    month = int(month_str)
    if not 1 <= month <= 12:
        return None
    if granularity == "month":
        return f"{year}-{month:02d}"
    quarter = (month - 1) // 3 + 1
    return f"{year}-Q{quarter}"


def _entry_date(entry: LibraryEntry, is_like: bool) -> tuple[str | None, str]:
    if entry.added_at:
        return entry.added_at, "playlist_added_at"
    if is_like and entry.video.published_at:
        return entry.video.published_at, "video_publish_date_proxy"
    return None, "unavailable"


def _ranked_shares(counts: Counter[str], denominator: int, limit: int = 10) -> list[dict]:
    if denominator <= 0:
        return []
    return [
        {"name": name, "count": count, "share": round(count / denominator, 4)}
        for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    ]


def _ranked_categories(counts: Counter[str], denominator: int, names: dict[str, str]) -> list[dict]:
    """Rank categories by ID, with the readable name alongside, as channels are (FR-4.1)."""
    return [
        {"category_id": row["name"], "name": category_label(names, row["name"]),
         "count": row["count"], "share": row["share"]}
        for row in _ranked_shares(counts, denominator)
    ]


def _ranked_channels(videos: list[Video], subscriptions: tuple[Subscription, ...] = ()) -> list[dict]:
    names = {video.channel_id: video.channel_title for video in videos if video.channel_title}
    names.update({sub.channel.id: sub.channel.title for sub in subscriptions if sub.channel.title})
    counts = Counter(video.channel_id for video in videos)
    counts.update(sub.channel.id for sub in subscriptions)
    return [
        {"channel_id": row["name"], "name": names.get(row["name"], row["name"]),
         "count": row["count"], "share": row["share"]}
        for row in _ranked_shares(counts, sum(counts.values()))
    ]


def _duration_stats(videos: list[Video]) -> dict:
    buckets = {label: 0 for label, _, _ in DURATION_BUCKETS}
    durations = [v.duration_seconds for v in videos if v.duration_seconds >= 0]
    for sec in durations:
        for label, low, high in DURATION_BUCKETS:
            if sec >= low and (high is None or sec < high):
                buckets[label] += 1
                break
    return {
        "buckets": buckets,
        "mean_seconds": round(mean(durations), 2) if durations else None,
        "median_seconds": round(median(durations), 2) if durations else None,
        "count": len(durations),
    }


def _dedupe_videos(entries: tuple[LibraryEntry, ...]) -> list[Video]:
    by_id: dict[str, Video] = {}
    for entry in entries:
        by_id.setdefault(entry.video.id, entry.video)
    return list(by_id.values())


def _summarize_period(
    library: UserLibrary,
    period: str,
    granularity: Literal["month", "quarter"],
    names: dict[str, str],
) -> dict:
    videos: dict[str, Video] = {}

    for entry in library.likes:
        ts, _ = _entry_date(entry, is_like=True)
        if _to_period(ts, granularity) == period:
            videos.setdefault(entry.video.id, entry.video)

    for entry in library.playlist_items:
        ts, _ = _entry_date(entry, is_like=False)
        if _to_period(ts, granularity) == period:
            videos.setdefault(entry.video.id, entry.video)

    subscriptions = tuple(
        sub for sub in library.subscriptions if _to_period(sub.subscribed_at, granularity) == period
    )
    unique_videos = list(videos.values())
    category_counts = Counter(video.category for video in unique_videos if video.category)

    return {
        "period": period,
        "video_count": len(unique_videos),
        "subscription_count": len(subscriptions),
        "top_channels": _ranked_channels(unique_videos, subscriptions),
        "top_categories": _ranked_categories(category_counts, sum(category_counts.values()), names),
        "duration": _duration_stats(unique_videos),
    }


def _source_breakdown(videos: list[Video], names: dict[str, str]) -> dict:
    categories = Counter(v.category for v in videos if v.category)
    return {
        "video_count": len(videos),
        "top_channels": _ranked_channels(videos),
        "top_categories": _ranked_categories(categories, len(videos), names),
        "duration": _duration_stats(videos),
    }


class EngagementService:
    """Service for FR-4 engagement and trend analysis."""

    SUBSCRIPTION_UPLOAD_SAMPLE_LIMIT = 5
    SUBSCRIPTION_CHANNEL_SAMPLE_LIMIT = 10

    def __init__(self, provider: YouTubeProvider, quota: Quota | None = None):
        self.provider = provider
        self.quota = quota

    def analyze(self, args: EngagementArgs) -> dict:
        estimate = QuotaEstimate(
            reads=LIBRARY_READS + READ_ATTEMPTS + self.SUBSCRIPTION_CHANNEL_SAMPLE_LIMIT * MAX_UPLOAD_READS,
        )
        with self.quota.reserve(estimate) if self.quota is not None else nullcontext():
            return self._analyze(args)

    def _analyze(self, args: EngagementArgs) -> dict:
        account = self.provider.account()
        if not account.id:
            raise ToolError(
                "REAUTH_REQUIRED",
                "YouTube authorization is required before reading your library.",
                "Run `youtube-mcp login` to authorize read-only access.",
            )

        library = self.provider.library()
        names = category_names(self.provider)
        liked_videos = _dedupe_videos(library.likes)
        playlist_videos = _dedupe_videos(library.playlist_items)
        unique_videos = _dedupe_videos((*library.likes, *library.playlist_items))

        sampled_sub_uploads: list[Video] = []
        for sub in library.subscriptions[: self.SUBSCRIPTION_CHANNEL_SAMPLE_LIMIT]:
            sampled_sub_uploads.extend(
                self.provider.uploads(sub.channel, limit=self.SUBSCRIPTION_UPLOAD_SAMPLE_LIMIT)
            )

        category_counts = Counter(video.category for video in unique_videos if video.category)

        likes_trend: Counter[str] = Counter()
        like_date_sources: set[str] = set()
        for entry in library.likes:
            ts, source = _entry_date(entry, is_like=True)
            like_date_sources.add(source)
            bucket = _to_period(ts, args.granularity)
            if bucket:
                likes_trend[bucket] += 1

        playlist_trend: Counter[str] = Counter()
        for entry in library.playlist_items:
            ts, _ = _entry_date(entry, is_like=False)
            bucket = _to_period(ts, args.granularity)
            if bucket:
                playlist_trend[bucket] += 1

        subscription_trend: Counter[str] = Counter()
        for sub in library.subscriptions:
            bucket = _to_period(sub.subscribed_at, args.granularity)
            if bucket:
                subscription_trend[bucket] += 1

        comparison = None
        insufficient_data = len(unique_videos) == 0 and len(library.subscriptions) == 0
        message = None

        if args.period_a and args.period_b:
            gran_a: Literal["month", "quarter"] = "quarter" if "Q" in args.period_a else "month"
            gran_b: Literal["month", "quarter"] = "quarter" if "Q" in args.period_b else "month"
            sum_a = _summarize_period(library, args.period_a, gran_a, names)
            sum_b = _summarize_period(library, args.period_b, gran_b, names)
            ch_a = {item["channel_id"]: item["name"] for item in sum_a["top_channels"]}
            ch_b = {item["channel_id"]: item["name"] for item in sum_b["top_channels"]}
            cat_a = {item["name"]: item["count"] for item in sum_a["top_categories"]}
            cat_b = {item["name"]: item["count"] for item in sum_b["top_categories"]}
            all_cats = sorted(set(cat_a) | set(cat_b))
            mean_a = sum_a["duration"]["mean_seconds"]
            mean_b = sum_b["duration"]["mean_seconds"]
            comparison = {
                "period_a": sum_a,
                "period_b": sum_b,
                "new_top_channels": sorted(ch_b[cid] for cid in ch_b.keys() - ch_a.keys()),
                "dropped_top_channels": sorted(ch_a[cid] for cid in ch_a.keys() - ch_b.keys()),
                "category_shifts": {c: cat_b.get(c, 0) - cat_a.get(c, 0) for c in all_cats},
                "mean_duration_delta_seconds": (
                    round(mean_b - mean_a, 2) if mean_a is not None and mean_b is not None else None
                ),
            }
            a_has_activity = bool(sum_a["video_count"] or sum_a["subscription_count"])
            b_has_activity = bool(sum_b["video_count"] or sum_b["subscription_count"])
            if not a_has_activity and not b_has_activity:
                insufficient_data = True
                message = "No library activity found in either requested period."
            elif not a_has_activity or not b_has_activity:
                empty_p = args.period_a if not a_has_activity else args.period_b
                message = f"No dated library activity found in period {empty_p}. The comparison may be partial."
        elif insufficient_data:
            message = "Your library has no liked videos, playlist items, or subscriptions to analyze."

        sub_cat_counts = Counter(v.category for v in sampled_sub_uploads if v.category)
        return {
            "denominators": {
                "likes": len(library.likes),
                "playlist_items": len(library.playlist_items),
                "unique_videos": len(unique_videos),
                "subscriptions": len(library.subscriptions),
                "subscription_uploads_sampled": len(sampled_sub_uploads),
            },
            "sources": {
                "likes": _source_breakdown(liked_videos, names),
                "playlist_items": _source_breakdown(playlist_videos, names),
                "subscriptions": {
                    "subscribed_channel_count": len(library.subscriptions),
                    "sampled_uploads_count": len(sampled_sub_uploads),
                    "top_categories": _ranked_categories(sub_cat_counts, len(sampled_sub_uploads), names),
                    "duration": _duration_stats(sampled_sub_uploads),
                },
            },
            "top_channels": _ranked_channels(unique_videos, library.subscriptions),
            "top_categories": _ranked_categories(category_counts, len(unique_videos), names),
            "duration_preferences": _duration_stats(unique_videos),
            "trends": {
                "granularity": args.granularity,
                "likes": dict(sorted(likes_trend.items())),
                "playlist_items": dict(sorted(playlist_trend.items())),
                "subscriptions": dict(sorted(subscription_trend.items())),
            },
            "comparison": comparison,
            "insufficient_data": insufficient_data,
            "message": message,
            "provenance": {
                "watch_history_available": False,
                "likes_date_source": sorted(like_date_sources) or ["unavailable"],
                "subscriptions_date_source": "snippet.publishedAt (subscribed_at)",
                "playlist_items_date_source": "snippet.publishedAt (added_at)",
                "subscription_upload_sampling": (
                    f"up to {self.SUBSCRIPTION_UPLOAD_SAMPLE_LIMIT} recent uploads "
                    f"for up to {self.SUBSCRIPTION_CHANNEL_SAMPLE_LIMIT} subscriptions"
                ),
                "truncated": library.truncated,
            },
        }
