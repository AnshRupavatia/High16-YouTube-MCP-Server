"""Metadata-based video/channel similarity and shared scoring helper (FR-1, FR-2, TBD-2)."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from urllib.parse import ParseResult, parse_qs, urlparse

from pydantic import Field, StringConstraints

from .categories import category_label, category_names
from .provider import MAX_UPLOAD_READS
from .quota import READ_ATTEMPTS
from .schemas import (
    MAX_CANDIDATES,
    Channel,
    Model,
    Quota,
    QuotaEstimate,
    ToolError,
    Video,
    YouTubeProvider,
)

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
_HANDLE_RE = re.compile(r"^@[A-Za-z0-9._-]{3,30}$")
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
        "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "with",
    }
)
_YOUTUBE_HOSTS = frozenset(
    {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "www.youtube-nocookie.com"}
)
_SHORT_HOSTS = frozenset({"youtu.be", "www.youtu.be"})

RawReference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
MaxResults = Annotated[int, Field(ge=1, le=MAX_CANDIDATES, strict=True)]


class ScoringWeights(Model):
    """Configurable objective-metadata weights for video similarity (TBD-2)."""

    text_tfidf: Annotated[float, Field(ge=0.0, le=1.0)] = 0.55
    category: Annotated[float, Field(ge=0.0, le=1.0)] = 0.15
    language: Annotated[float, Field(ge=0.0, le=1.0)] = 0.10
    duration: Annotated[float, Field(ge=0.0, le=1.0)] = 0.12
    same_channel: Annotated[float, Field(ge=0.0, le=1.0)] = 0.08


class ChannelScoringWeights(Model):
    """Configurable weights for channel similarity scoring (FR-2.4)."""

    text_tfidf: Annotated[float, Field(ge=0.0, le=1.0)] = 0.65
    category: Annotated[float, Field(ge=0.0, le=1.0)] = 0.20
    duration: Annotated[float, Field(ge=0.0, le=1.0)] = 0.15


class GetVideoDetailsArgs(Model):
    video: RawReference


class SimilarVideosArgs(Model):
    video: RawReference
    max_results: MaxResults = 10
    weights: ScoringWeights | None = None


class SimilarChannelsArgs(Model):
    channel: RawReference
    max_results: MaxResults = 10
    weights: ChannelScoringWeights | None = None


@dataclass(frozen=True)
class ChannelProfile:
    channel: Channel
    uploads: tuple[Video, ...]
    tokens: tuple[str, ...]
    category_counts: dict[str, int]
    avg_duration_seconds: float | None
    upload_frequency_per_30d: float | None
    low_confidence: bool


def _parse_url(value: str) -> ParseResult | None:
    try:
        return urlparse(value)
    except ValueError:
        return None


def normalize_video_id(value: str) -> str:
    """Validate and normalize a YouTube video ID or watch/short/shorts/embed URL."""
    raw = value.strip()
    if _VIDEO_ID_RE.fullmatch(raw):
        return raw

    parsed = _parse_url(raw)
    if parsed and parsed.scheme in {"http", "https"} and parsed.netloc:
        host = parsed.netloc.lower()
        parts = [part for part in parsed.path.split("/") if part]
        candidate: str | None = None
        if host in _SHORT_HOSTS and len(parts) == 1:
            candidate = parts[0]
        elif host in _YOUTUBE_HOSTS:
            if parsed.path == "/watch":
                candidate = parse_qs(parsed.query).get("v", [None])[0]
            elif len(parts) == 2 and parts[0] in {"shorts", "embed", "live", "v"}:
                candidate = parts[1]
        if candidate and _VIDEO_ID_RE.fullmatch(candidate):
            return candidate

    raise ToolError(
        "INVALID_ID",
        "The video identifier or URL is invalid.",
        "Provide an 11-character YouTube video ID or a standard watch, youtu.be, shorts, or embed URL.",
    )


def normalize_channel_reference(value: str) -> str:
    """Validate and normalize a YouTube channel ID, @handle, or channel URL."""
    raw = value.strip()
    if _CHANNEL_ID_RE.fullmatch(raw) or _HANDLE_RE.fullmatch(raw):
        return raw

    parsed = _parse_url(raw)
    if parsed and parsed.scheme in {"http", "https"} and parsed.netloc.lower() in _YOUTUBE_HOSTS:
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) == 2 and parts[0] == "channel" and _CHANNEL_ID_RE.fullmatch(parts[1]):
            return parts[1]
        if len(parts) == 1 and _HANDLE_RE.fullmatch(parts[0]):
            return parts[0]

    raise ToolError(
        "INVALID_ID",
        "The channel identifier, handle, or URL is invalid.",
        "Provide a UC... channel ID, @handle, /channel/ID URL, or /@handle URL.",
    )


def tokenize(text: str) -> list[str]:
    """Tokenize untrusted metadata text into lowercase alphanumeric terms without stopwords."""
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS]


def video_tokens(video: Video) -> list[str]:
    """Extract metadata tokens from a video's title, tags, and description (FR-1.7)."""
    parts = [video.title]
    if video.tags:
        parts.append(" ".join(video.tags))
    if video.description:
        parts.append(video.description)
    return tokenize(" ".join(parts))


def compute_tfidf_vectors(docs: list[list[str]]) -> list[dict[str, float]]:
    """Compute L2-normalized TF-IDF vectors for a list of tokenized documents."""
    total_docs = len(docs)
    if total_docs == 0:
        return []

    doc_freq: Counter[str] = Counter()
    for doc in docs:
        doc_freq.update(set(doc))

    idf = {term: math.log((total_docs + 1) / (df + 1)) + 1.0 for term, df in doc_freq.items()}
    vectors: list[dict[str, float]] = []
    for doc in docs:
        if not doc:
            vectors.append({})
            continue
        counts = Counter(doc)
        length = len(doc)
        raw_vec = {term: (count / length) * idf[term] for term, count in counts.items()}
        norm = math.sqrt(sum(val * val for val in raw_vec.values()))
        vectors.append({term: val / norm for term, val in raw_vec.items()} if norm > 0 else {})
    return vectors


def cosine_similarity(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    """Compute cosine similarity between two L2-normalized sparse term vectors."""
    if not vec_a or not vec_b:
        return 0.0
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    return max(0.0, min(1.0, sum(val * vec_b[term] for term, val in vec_a.items() if term in vec_b)))


def duration_proximity(reference_seconds: int | float | None, candidate_seconds: int | float | None) -> float:
    """Compute smooth duration proximity in [0, 1] without relying on engagement metrics."""
    if not reference_seconds or not candidate_seconds or reference_seconds <= 0 or candidate_seconds <= 0:
        return 0.0
    return math.exp(-abs(candidate_seconds - reference_seconds) / max(float(reference_seconds), 1.0))


def _weighted_total(components: dict[str, float], weights: dict[str, float]) -> float:
    weight_sum = sum(weights.values())
    if weight_sum <= 0:
        return 0.0
    return sum(components[key] * weights[key] for key in weights) / weight_sum


def score_video_candidates(
    source: Video,
    candidates: list[Video],
    weights: ScoringWeights | None = None,
) -> list[tuple[Video, dict[str, float]]]:
    """Score and rank candidate videos against a source video using objective metadata only."""
    cfg = weights or ScoringWeights()
    unique: list[Video] = []
    seen: set[str] = {source.id}
    for cand in candidates:
        if cand.id in seen or not cand.available or cand.private:
            continue
        seen.add(cand.id)
        unique.append(cand)

    if not unique:
        return []

    docs = [video_tokens(source), *(video_tokens(cand) for cand in unique)]
    vectors = compute_tfidf_vectors(docs)
    source_vec = vectors[0]
    weight_map = {
        "text_tfidf": cfg.text_tfidf,
        "category": cfg.category,
        "language": cfg.language,
        "duration": cfg.duration,
        "same_channel": cfg.same_channel,
    }

    scored: list[tuple[Video, dict[str, float]]] = []
    for cand, cand_vec in zip(unique, vectors[1:]):
        components = {
            "text_tfidf": cosine_similarity(source_vec, cand_vec),
            "category": 1.0 if (source.category and cand.category and source.category.lower() == cand.category.lower()) else 0.0,
            "language": 1.0 if (source.language and cand.language and source.language.lower() == cand.language.lower()) else 0.0,
            "duration": duration_proximity(source.duration_seconds, cand.duration_seconds),
            "same_channel": 1.0 if cand.channel_id == source.channel_id else 0.0,
        }
        total = _weighted_total(components, weight_map)
        breakdown = {key: round(val, 4) for key, val in components.items()}
        breakdown["total"] = round(total, 4)
        scored.append((cand, breakdown))

    scored.sort(key=lambda item: (-item[1]["total"], item[0].id))
    return scored


def make_recommendation_scorer(
    weights: ScoringWeights | None = None,
) -> Callable[[Video, dict, str | None], tuple[float, list[str]]]:
    """Create a scorer compatible with RecommendationService using shared similarity logic."""
    cfg = weights or ScoringWeights()

    def score(video: Video, profile: dict, topic: str | None = None) -> tuple[float, list[str]]:
        reasons: list[str] = []
        term_weights: dict[str, float] = profile.get("term_weights", {})
        tokens = video_tokens(video)
        token_set = set(tokens)

        prof_norm = math.sqrt(sum(w * w for w in term_weights.values()))
        prof_vec = {t: w / prof_norm for t, w in term_weights.items()} if prof_norm > 0 else {}
        cand_vec = compute_tfidf_vectors([tokens])[0] if tokens else {}
        text_score = cosine_similarity(prof_vec, cand_vec)

        topic_score = 0.0
        if topic:
            topic_tokens = set(tokenize(topic))
            overlap = len(token_set & topic_tokens) / max(len(topic_tokens), 1)
            topic_score = 0.35 * overlap
            if overlap > 0:
                reasons.append(f"matches topic '{topic}'")

        if text_score > 0 and not reasons:
            matched = [t for t in profile.get("top_terms", []) if t in token_set][:3]
            if matched:
                reasons.append(f"matches interest terms: {', '.join(matched)}")

        category_match = 1.0 if (video.category and video.category in profile.get("category_counts", {})) else 0.0
        if category_match:
            label = category_label(profile.get("category_names", {}), video.category)
            reasons.append(f"preferred category ({label})")

        channel_match = 1.0 if video.channel_id in profile.get("channel_counts", {}) else 0.0
        if channel_match:
            reasons.append(f"from followed/liked channel ({video.channel_title})")

        dur_score = duration_proximity(profile.get("typical_duration_seconds"), video.duration_seconds)
        base = _weighted_total(
            {
                "text_tfidf": text_score,
                "category": category_match,
                "language": 0.0,
                "duration": dur_score,
                "same_channel": channel_match,
            },
            {
                "text_tfidf": cfg.text_tfidf,
                "category": cfg.category,
                "language": 0.0,
                "duration": cfg.duration,
                "same_channel": cfg.same_channel,
            },
        )
        total = round(min(1.0, base + topic_score), 4)
        if not reasons:
            reasons.append("metadata candidate")
        return total, reasons

    return score


def build_channel_profile(channel: Channel, uploads: list[Video]) -> ChannelProfile:
    """Build a channel feature vector from channel metadata and recent uploads (FR-2.2)."""
    text_parts = [channel.title, channel.description, " ".join(channel.keywords)]
    category_counts: Counter[str] = Counter()
    durations: list[int] = []
    dates: list[datetime] = []

    for video in uploads:
        text_parts.append(video.title)
        if video.tags:
            text_parts.append(" ".join(video.tags))
        if video.category:
            category_counts[video.category] += 1
        if video.duration_seconds > 0:
            durations.append(video.duration_seconds)
        if video.published_at:
            try:
                dates.append(datetime.fromisoformat(video.published_at.replace("Z", "+00:00")))
            except ValueError:
                pass

    avg_duration = (sum(durations) / len(durations)) if durations else None
    upload_freq: float | None = None
    if len(dates) >= 2:
        span_days = max((max(dates) - min(dates)).total_seconds() / 86400.0, 1.0)
        upload_freq = round((len(dates) / span_days) * 30.0, 2)
    elif len(dates) == 1:
        upload_freq = 1.0

    return ChannelProfile(
        channel=channel,
        uploads=tuple(uploads),
        tokens=tuple(tokenize(" ".join(text_parts))),
        category_counts=dict(category_counts),
        avg_duration_seconds=round(avg_duration, 1) if avg_duration is not None else None,
        upload_frequency_per_30d=upload_freq,
        low_confidence=len(uploads) < 3,
    )


def score_channel_candidates(
    source: ChannelProfile,
    candidates: list[ChannelProfile],
    weights: ChannelScoringWeights | None = None,
) -> list[tuple[ChannelProfile, dict[str, float], list[str]]]:
    """Score candidate channels against a source channel profile using weighted cosine similarity."""
    cfg = weights or ChannelScoringWeights()
    unique: list[ChannelProfile] = []
    seen: set[str] = {source.channel.id}
    for cand in candidates:
        if cand.channel.id in seen:
            continue
        seen.add(cand.channel.id)
        unique.append(cand)

    if not unique:
        return []

    docs = [list(source.tokens), *(list(cand.tokens) for cand in unique)]
    vectors = compute_tfidf_vectors(docs)
    source_vec = vectors[0]
    source_terms = set(source.tokens)
    source_cats = set(source.category_counts)
    weight_map = {
        "text_tfidf": cfg.text_tfidf,
        "category": cfg.category,
        "duration": cfg.duration,
    }

    scored: list[tuple[ChannelProfile, dict[str, float], list[str]]] = []
    for cand, cand_vec in zip(unique, vectors[1:]):
        cand_cats = set(cand.category_counts)
        cat_score = (len(source_cats & cand_cats) / len(source_cats | cand_cats)) if (source_cats and cand_cats) else 0.0
        dur_score = duration_proximity(source.avg_duration_seconds, cand.avg_duration_seconds)
        components = {
            "text_tfidf": cosine_similarity(source_vec, cand_vec),
            "category": cat_score,
            "duration": dur_score,
        }
        total = _weighted_total(components, weight_map)
        breakdown = {key: round(val, 4) for key, val in components.items()}
        breakdown["total"] = round(total, 4)

        shared = sorted(
            source_terms & set(cand.tokens),
            key=lambda term: (-(source_vec.get(term, 0.0) + cand_vec.get(term, 0.0)), term),
        )[:5]
        scored.append((cand, breakdown, shared))

    scored.sort(key=lambda item: (-item[1]["total"], item[0].channel.id))
    return scored


def _video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def _channel_url(channel: Channel) -> str:
    if channel.handle:
        handle = channel.handle if channel.handle.startswith("@") else f"@{channel.handle}"
        return f"https://www.youtube.com/{handle}"
    return f"https://www.youtube.com/channel/{channel.id}"


def _build_video_query(source: Video) -> str:
    terms = tokenize(f"{source.title} {' '.join(source.tags)}")
    if not source.tags and source.description:
        terms.extend(tokenize(source.description))
    deduped = list(dict.fromkeys(terms))[:6]
    return " ".join(deduped) if deduped else source.title[:60]


def _build_channel_query(profile: ChannelProfile) -> str:
    terms = tokenize(" ".join(profile.channel.keywords))
    if not terms:
        terms = list(profile.tokens)
    deduped = list(dict.fromkeys(terms))[:5]
    return " ".join(deduped) if deduped else profile.channel.title[:60]


class SimilarityService:
    """Service implementing FR-1 similar videos, FR-2 similar channels, and get_video_details."""

    UPLOAD_SAMPLE_LIMIT = 15

    def __init__(self, provider: YouTubeProvider, quota: Quota | None = None):
        self.provider = provider
        self.quota = quota

    def _reserve(self, estimate: QuotaEstimate):
        return self.quota.reserve(estimate) if self.quota is not None else nullcontext()

    def _fetch_available_video(self, video_id: str) -> Video:
        found = self.provider.videos([video_id])
        if not found:
            raise ToolError("VIDEO_UNAVAILABLE", "The requested video was not found.", "Check the video ID or URL.")
        video = found[0]
        if not video.available or video.private:
            raise ToolError(
                "VIDEO_UNAVAILABLE",
                "The requested video is private, deleted, or unavailable.",
                "Try a public, available video ID or URL.",
            )
        return video

    def get_video_details(self, args: GetVideoDetailsArgs) -> dict:
        """Fetch normalized metadata for a single video (FR-1.1, FR-1.2, FR-1.6, NFR-9)."""
        video_id = normalize_video_id(args.video)
        with self._reserve(QuotaEstimate(reads=2 * READ_ATTEMPTS)):
            video = self._fetch_available_video(video_id)
            names = category_names(self.provider)
        return {
            "video_id": video.id,
            "channel_id": video.channel_id,
            "duration_seconds": video.duration_seconds,
            "language": video.language,
            "category": video.category,
            "category_name": category_label(names, video.category),
            "published_at": video.published_at,
            "url": _video_url(video.id),
            "youtube_metadata": {
                "title": video.title,
                "channel_title": video.channel_title,
                "description": video.description,
                "tags": list(video.tags),
            },
            "metadata_only_notice": "Metadata summary only; YouTube Data API v3 provides no video transcripts.",
        }

    def find_similar_videos(self, args: SimilarVideosArgs) -> dict:
        """Find and rank similar videos from keyword searches and source channel uploads (FR-1)."""
        video_id = normalize_video_id(args.video)
        estimate = QuotaEstimate(searches=READ_ATTEMPTS, reads=4 * READ_ATTEMPTS + MAX_UPLOAD_READS)
        with self._reserve(estimate):
            return self._similar_videos(args, video_id)

    def _similar_videos(self, args: SimilarVideosArgs, video_id: str) -> dict:
        source = self._fetch_available_video(video_id)

        query = _build_video_query(source)
        search_ids = self.provider.search_videos(query, limit=MAX_CANDIDATES)
        candidates_by_id: dict[str, Video] = {}
        unique_search_ids = [vid for vid in dict.fromkeys(search_ids) if vid != source.id][:MAX_CANDIDATES]
        if unique_search_ids:
            for item in self.provider.videos(unique_search_ids):
                candidates_by_id[item.id] = item

        source_channel = self.provider.channel(source.channel_id)
        if source_channel is not None:
            for upload in self.provider.uploads(source_channel, limit=self.UPLOAD_SAMPLE_LIMIT):
                if upload.id != source.id:
                    candidates_by_id.setdefault(upload.id, upload)

        ranked = score_video_candidates(source, list(candidates_by_id.values()), weights=args.weights)
        selected = ranked[: args.max_results]
        names = category_names(self.provider)
        return {
            "source_video_id": source.id,
            "used_tags_fallback": len(source.tags) == 0,
            "results": [
                {
                    "video_id": item.id,
                    "channel_id": item.channel_id,
                    "duration_seconds": item.duration_seconds,
                    "language": item.language,
                    "category": item.category,
                    "category_name": category_label(names, item.category),
                    "url": _video_url(item.id),
                    "score": breakdown["total"],
                    "score_breakdown": breakdown,
                    "youtube_metadata": {
                        "title": item.title,
                        "channel_title": item.channel_title,
                    },
                }
                for item, breakdown in selected
            ],
        }

    def find_similar_channels(self, args: SimilarChannelsArgs) -> dict:
        """Find and rank similar channels from topic search and similar-video channels (FR-2)."""
        ref = normalize_channel_reference(args.channel)
        channel_reads = READ_ATTEMPTS + MAX_UPLOAD_READS
        reads = (1 + MAX_CANDIDATES) * channel_reads + READ_ATTEMPTS
        with self._reserve(QuotaEstimate(searches=2 * READ_ATTEMPTS, reads=reads)):
            return self._similar_channels(args, ref)

    def _similar_channels(self, args: SimilarChannelsArgs, ref: str) -> dict:
        source_channel = self.provider.channel(ref)
        if source_channel is None:
            raise ToolError(
                "CHANNEL_NOT_FOUND",
                "The requested YouTube channel could not be found.",
                "Verify the channel ID, @handle, or channel URL.",
            )

        source_uploads = self.provider.uploads(source_channel, limit=self.UPLOAD_SAMPLE_LIMIT)
        source_profile = build_channel_profile(source_channel, source_uploads)
        topic_query = _build_channel_query(source_profile)

        topic_ids = self.provider.search_channels(topic_query, limit=MAX_CANDIDATES)
        video_ids = self.provider.search_videos(topic_query, limit=20)
        videos = self.provider.videos(list(dict.fromkeys(video_ids))[:20]) if video_ids else []
        video_channel_ids = [video.channel_id for video in videos if video.available and not video.private]
        # Keep video-derived channels in the bounded candidate pool even when topic search fills its page.
        unique_ids = dict.fromkeys([*video_channel_ids, *topic_ids])
        candidate_ids = [cid for cid in unique_ids if cid != source_channel.id][:MAX_CANDIDATES]

        candidate_profiles: list[ChannelProfile] = []
        for cid in candidate_ids:
            cand = self.provider.channel(cid)
            if cand is None or cand.id == source_channel.id:
                continue
            cand_uploads = self.provider.uploads(cand, limit=10)
            candidate_profiles.append(build_channel_profile(cand, cand_uploads))

        ranked = score_channel_candidates(source_profile, candidate_profiles, weights=args.weights)
        selected = ranked[: args.max_results]
        return {
            "source_channel_id": source_channel.id,
            "low_confidence": source_profile.low_confidence,
            "results": [
                {
                    "channel_id": profile.channel.id,
                    "handle": profile.channel.handle,
                    "url": _channel_url(profile.channel),
                    "score": breakdown["total"],
                    "score_breakdown": breakdown,
                    "shared_topics": shared_topics,
                    "low_confidence": profile.low_confidence,
                    "avg_duration_seconds": profile.avg_duration_seconds,
                    "upload_frequency_per_30d": profile.upload_frequency_per_30d,
                    "youtube_metadata": {
                        "title": profile.channel.title,
                    },
                }
                for profile, breakdown, shared_topics in selected
            ],
        }
