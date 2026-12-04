"""Personal video recommendations based on the user's YouTube library (FR-3)."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from contextlib import nullcontext
from statistics import median
from typing import Annotated

from pydantic import Field

from .categories import category_label, category_names
from .provider import LIBRARY_READS, MAX_UPLOAD_READS
from .quota import READ_ATTEMPTS
from .schemas import (
    MAX_CANDIDATES,
    Language,
    Model,
    Quota,
    QuotaEstimate,
    Seconds,
    Text,
    ToolError,
    UserLibrary,
    Video,
    YouTubeProvider,
)

_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
        "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "with",
    }
)
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


class RecommendArgs(Model):
    topic: Text | None = None
    max_seconds: Seconds | None = None
    language: Language | None = None
    count: Annotated[int, Field(ge=1, le=MAX_CANDIDATES, strict=True)] = 10


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS]


def _video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def build_user_profile(library: UserLibrary) -> dict:
    """Build an interest profile from liked videos, playlist items, and subscriptions."""
    term_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    channel_counts: Counter[str] = Counter()
    durations: list[int] = []
    seen_video_ids: set[str] = set()

    for entry in (*library.likes, *library.playlist_items):
        video = entry.video
        seen_video_ids.add(video.id)
        tokens = _tokenize(f"{video.title} {' '.join(video.tags)} {video.description}")
        term_counts.update(tokens)
        if video.category:
            category_counts[video.category] += 1
        channel_counts[video.channel_id] += 1
        if video.duration_seconds > 0:
            durations.append(video.duration_seconds)

    subscribed_channel_ids: set[str] = set()
    for sub in library.subscriptions:
        subscribed_channel_ids.add(sub.channel.id)
        channel_counts[sub.channel.id] += 1
        tokens = _tokenize(f"{sub.channel.title} {' '.join(sub.channel.keywords)}")
        term_counts.update(tokens)

    total_terms = sum(term_counts.values()) or 1
    term_weights = {term: count / total_terms for term, count in term_counts.most_common(50)}
    total_signals = len(library.likes) + len(library.playlist_items) + len(library.subscriptions)

    return {
        "term_weights": term_weights,
        "top_terms": [term for term, _ in term_counts.most_common(5)],
        "category_counts": dict(category_counts),
        "channel_counts": dict(channel_counts),
        "subscribed_channel_ids": subscribed_channel_ids,
        "typical_duration_seconds": int(median(durations)) if durations else None,
        "seen_video_ids": seen_video_ids,
        "sparse_profile": total_signals < 3,
    }


def default_profile_scorer(video: Video, profile: dict, topic: str | None = None) -> tuple[float, list[str]]:
    """Score a candidate video using cosine similarity on profile terms plus metadata weights."""
    reasons: list[str] = []
    term_weights: dict[str, float] = profile["term_weights"]
    video_tokens = _tokenize(f"{video.title} {' '.join(video.tags)} {video.description}")
    video_tf = Counter(video_tokens)

    # L2-normalized cosine similarity between profile term weights and candidate term vector
    dot = sum(term_weights.get(tok, 0.0) * count for tok, count in video_tf.items())
    prof_norm = math.sqrt(sum(w * w for w in term_weights.values()))
    vid_norm = math.sqrt(sum(c * c for c in video_tf.values()))
    cosine_score = (dot / (prof_norm * vid_norm)) if (prof_norm > 0 and vid_norm > 0) else 0.0

    topic_score = 0.0
    video_token_set = set(video_tokens)
    if topic:
        topic_tokens = set(_tokenize(topic))
        topic_overlap = len(video_token_set & topic_tokens) / max(len(topic_tokens), 1)
        topic_score = 0.35 * topic_overlap
        if topic_overlap > 0:
            reasons.append(f"matches topic '{topic}'")

    if cosine_score > 0 and not reasons:
        matched = [t for t in profile["top_terms"] if t in video_token_set][:3]
        if matched:
            reasons.append(f"matches interest terms: {', '.join(matched)}")

    category_score = 0.0
    if video.category and video.category in profile["category_counts"]:
        category_score = 0.2
        label = category_label(profile.get("category_names", {}), video.category)
        reasons.append(f"preferred category ({label})")

    channel_score = 0.0
    if video.channel_id in profile["channel_counts"]:
        channel_score = 0.15
        reasons.append(f"from followed/liked channel ({video.channel_title})")

    duration_score = 0.0
    typical = profile["typical_duration_seconds"]
    if typical and video.duration_seconds > 0:
        diff_ratio = abs(video.duration_seconds - typical) / max(typical, 1)
        duration_score = 0.1 * math.exp(-diff_ratio)

    total = round(min(1.0, 0.45 * cosine_score + topic_score + category_score + channel_score + duration_score), 4)
    if not reasons:
        reasons.append("topic-based candidate")
    return total, reasons


class RecommendationService:
    """Service for FR-3 personalized video recommendations."""

    SUBSCRIPTION_SAMPLE_LIMIT = 3

    def __init__(
        self,
        provider: YouTubeProvider,
        quota: Quota | None = None,
        scorer: Callable[[Video, dict, str | None], tuple[float, list[str]]] = default_profile_scorer,
    ):
        self.provider = provider
        self.quota = quota
        self.scorer = scorer

    def recommend(self, args: RecommendArgs) -> dict:
        estimate = QuotaEstimate(
            searches=READ_ATTEMPTS,
            reads=LIBRARY_READS + 2 * READ_ATTEMPTS + self.SUBSCRIPTION_SAMPLE_LIMIT * MAX_UPLOAD_READS,
        )
        with self.quota.reserve(estimate) if self.quota is not None else nullcontext():
            return self._recommend(args)

    def _recommend(self, args: RecommendArgs) -> dict:
        account = self.provider.account()
        if not account.id:
            raise ToolError(
                "REAUTH_REQUIRED",
                "YouTube authorization is required before reading your library.",
                "Run `youtube-mcp login` to authorize read-only access.",
            )

        library = self.provider.library()
        profile = build_user_profile(library)
        names = category_names(self.provider)
        profile["category_names"] = names
        preferred = sorted(profile["category_counts"])
        preferred_names = [category_label(names, category) for category in preferred]

        if profile["sparse_profile"] and not args.topic:
            return {
                "recommendations": [],
                "profile_summary": {
                    "top_terms": profile["top_terms"],
                    "preferred_categories": preferred,
                    "preferred_category_names": preferred_names,
                    "typical_duration_seconds": profile["typical_duration_seconds"],
                    "sparse_profile": True,
                    "truncated": library.truncated,
                },
                "notice": (
                    "Your library has too few likes, subscriptions, or playlist items "
                    "to build a reliable profile. Provide a `topic` for fallback recommendations."
                ),
            }

        queries: list[str] = []
        if args.topic:
            queries.append(args.topic)
        elif profile["top_terms"]:
            queries.append(" ".join(profile["top_terms"][:3]))

        candidate_ids: list[str] = []
        for query in queries:
            candidate_ids.extend(self.provider.search_videos(query, limit=min(MAX_CANDIDATES, args.count * 3)))

        fetched: dict[str, Video] = {}
        if candidate_ids:
            unique_ids = list(dict.fromkeys(candidate_ids))[:MAX_CANDIDATES]
            for video in self.provider.videos(unique_ids):
                fetched[video.id] = video

        if not profile["sparse_profile"]:
            for sub in library.subscriptions[:self.SUBSCRIPTION_SAMPLE_LIMIT]:
                for video in self.provider.uploads(sub.channel, limit=5):
                    fetched.setdefault(video.id, video)

        eligible: list[tuple[float, Video, list[str]]] = []
        for video in fetched.values():
            if video.id in profile["seen_video_ids"]:
                continue
            if not video.available or video.private or video.live:
                continue
            if args.max_seconds is not None and video.duration_seconds > args.max_seconds:
                continue
            if args.language is not None and (video.language or "").lower() != args.language.lower():
                continue
            score, reasons = self.scorer(video, profile, args.topic)
            eligible.append((score, video, reasons))

        eligible.sort(key=lambda item: (-item[0], item[1].id))
        selected = eligible[: args.count]

        notices: list[str] = []
        if profile["sparse_profile"]:
            notices.append("Sparse user library; fell back to topic-based recommendations.")
        if library.truncated:
            notices.append("Library was truncated to sampling limits.")

        return {
            "recommendations": [
                {
                    "video_id": video.id,
                    "title": video.title,
                    "channel_id": video.channel_id,
                    "channel_title": video.channel_title,
                    "duration_seconds": video.duration_seconds,
                    "language": video.language,
                    "category": video.category,
                    "category_name": category_label(names, video.category),
                    "url": _video_url(video.id),
                    "score": score,
                    "reasons": reasons,
                }
                for score, video, reasons in selected
            ],
            "profile_summary": {
                "top_terms": profile["top_terms"],
                "preferred_categories": preferred,
                "preferred_category_names": preferred_names,
                "typical_duration_seconds": profile["typical_duration_seconds"],
                "sparse_profile": profile["sparse_profile"],
                "truncated": library.truncated,
            },
            "notice": " ".join(notices) if notices else None,
        }
