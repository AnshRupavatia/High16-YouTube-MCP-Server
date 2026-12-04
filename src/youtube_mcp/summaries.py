"""One-line, human-readable summaries of tool results (IR-1, FR-4 narrative summary).

Summaries reach the AI client as plain text, outside the delimited ``youtube_metadata``
fields. To keep untrusted YouTube text in its delimited place (NFR-9), a summary is built
only from counts, scores, durations, identifiers, dates, YouTube's fixed category list and
server-written messages; it never includes titles, descriptions, tags or channel names.
"""

from collections.abc import Callable

WRITE_STATES = {
    "writing": "Creation is in progress or was interrupted. Check YouTube before retrying.",
    "reconcile": "A remote write has an unknown outcome. Check YouTube before retrying.",
    "stopped": "Creation stopped. Review the recorded item outcomes.",
}


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "unknown length"
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes} min"
    if minutes:
        return f"{minutes} min {secs} s" if secs else f"{minutes} min"
    return f"{secs} s"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


def _join(*parts: str | None) -> str:
    return " ".join(part for part in parts if part)


def _video_details(data: dict) -> str:
    language = data.get("language") or "not set"
    category = data.get("category_name") or data.get("category") or "unknown"
    return (
        f"Video {data['video_id']}: {duration(data.get('duration_seconds'))}, language {language}, "
        f"category {category}. Metadata only; YouTube provides no transcript."
    )


def _similar_videos(data: dict) -> str:
    results = data["results"]
    fallback = "The source has no tags, so title and description were used." if data.get("used_tags_fallback") else None
    if not results:
        return _join(f"No similar videos were found for {data['source_video_id']}.", fallback)
    return _join(
        f"Found {_plural(len(results), 'similar video')} for {data['source_video_id']}; "
        f"top score {results[0]['score']:.2f}, scores explained in score_breakdown.",
        fallback,
    )


def _similar_channels(data: dict) -> str:
    results = data["results"]
    low = "The source channel has few uploads, so treat these scores as low confidence." \
        if data.get("low_confidence") else None
    if not results:
        return _join(f"No similar channels were found for {data['source_channel_id']}.", low)
    return _join(
        f"Found {_plural(len(results), 'similar channel')} for {data['source_channel_id']}; "
        f"top score {results[0]['score']:.2f}.",
        low,
    )


def _recommendations(data: dict) -> str:
    rows = data["recommendations"]
    notice = data.get("notice")
    if not rows:
        return notice or "No recommendations matched the filters."
    return _join(
        f"{_plural(len(rows), 'recommendation')}, each with its reasons; top score {rows[0]['score']:.2f}.",
        notice,
    )


def _engagement(data: dict) -> str:
    counts = data["denominators"]
    if data.get("insufficient_data"):
        return data.get("message") or "There is not enough library data to analyze."
    parts = [
        f"Analyzed {_plural(counts['unique_videos'], 'video')} from likes and playlists "
        f"and {_plural(counts['subscriptions'], 'subscription')}."
    ]
    categories = data.get("top_categories") or []
    if categories:
        top = categories[0]
        parts.append(f"Top category: {top['name']} ({top['share']:.0%} of videos).")
    prefs = data.get("duration_preferences") or {}
    buckets = prefs.get("buckets") or {}
    if prefs.get("count"):
        common = max(buckets, key=lambda label: buckets[label])
        parts.append(f"Most videos are {common}; median {duration(prefs.get('median_seconds'))}.")
    comparison = data.get("comparison")
    if comparison:
        a, b = comparison["period_a"], comparison["period_b"]
        delta = comparison.get("mean_duration_delta_seconds")
        change = "" if delta is None else (
            f", mean length {'up' if delta >= 0 else 'down'} {duration(abs(delta))}"
        )
        parts.append(
            f"{a['period']} vs {b['period']}: {len(comparison['new_top_channels'])} new and "
            f"{len(comparison['dropped_top_channels'])} dropped top channels{change}."
        )
    if data.get("message"):
        parts.append(data["message"])
    parts.append("No watch history is available from YouTube; see provenance for each source.")
    return " ".join(parts)


def _quota(data: dict) -> str:
    remaining = data["remaining"]["course_units"]
    limit = data["limits"]["course_units"]
    if data.get("youtube_quota_exhausted"):
        return f"YouTube reported today's quota is used up; no calls until the reset at {data['resets_at']}."
    return f"{remaining} of {limit} quota units remain today; the budget resets at {data['resets_at']}."


def _auth(data: dict) -> str:
    if data.get("stored_credentials") is False:
        return "Not signed in. Run youtube-mcp login."
    if "stored_credentials" not in data:
        return "Playlist write access is granted." if data.get("can_write") else "Read-only access."
    if not data.get("has_channel"):
        return "Signed in, but the account has no YouTube channel, so playlists cannot be created."
    access = "read and playlist write access" if data.get("can_write") else "read-only access"
    return f"Signed in with {access}."


def _proposal(data: dict) -> str:
    if data["failed_constraints"]:
        failed = ", ".join(data["failed_constraints"])
        return (
            f"The preview does not satisfy: {failed}. It shows the closest result; "
            "change the constraints for a new preview."
        )
    unverified = len(data.get("unverified_language_video_ids") or [])
    note = f"{_plural(unverified, 'candidate')} had no language metadata." if unverified else None
    return _join(
        f"Preview of {_plural(len(data['videos']), 'video')} totaling {duration(data['total_seconds'])}, "
        f"{data['visibility']}. Writing it would use {data['insertion_units']} quota units. "
        "Review it before approving in your terminal.",
        note,
    )


def _creation(data: dict) -> str:
    if data.get("state") in WRITE_STATES:
        return WRITE_STATES[data["state"]]
    outcomes = [row for row in data.get("outcomes", []) if "video_id" in row]
    added = sum(row["status"] == "added" for row in outcomes)
    failed = len(outcomes) - added
    return _join(
        f"Playlist created with {_plural(added, 'video')}.",
        f"{failed} could not be added; see outcomes." if failed else None,
    )


SUMMARIES: dict[str, Callable[[dict], str]] = {
    "get_video_details": _video_details,
    "find_similar_videos": _similar_videos,
    "find_similar_channels": _similar_channels,
    "recommend_videos": _recommendations,
    "analyze_engagement": _engagement,
    "quota_status": _quota,
    "auth_status": _auth,
    "propose_playlist": _proposal,
    "create_playlist": _creation,
}


def summarize(name: str, data: dict, fallback: str) -> str:
    """Summarize a result; an unexpected shape falls back rather than failing the tool."""
    build = SUMMARIES.get(name)
    if build is None:
        return fallback
    try:
        return build(data)
    except (KeyError, TypeError, ValueError, IndexError):
        return fallback
