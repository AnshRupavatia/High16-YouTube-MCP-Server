import re

from .schemas import PlaylistConstraints, Video

_DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", re.ASCII)


def parse_duration(value: str) -> int:
    """Parse the integer day/hour/minute/second form used for video lengths."""
    match = _DURATION.fullmatch(value)
    if not match or not any(match.groups()) or value.endswith("T"):
        raise ValueError("Expected an ISO 8601 video duration")
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return (((days * 24) + hours) * 60 + minutes) * 60 + seconds


def select_videos(
    candidates: list[Video], request: PlaylistConstraints
) -> tuple[tuple[Video, ...], tuple[str, ...]]:
    verified: dict[str, Video] = {}
    unverified: dict[str, Video] = {}
    for video in candidates:
        if not video.available or video.private or video.live:
            continue
        if not (request.min_seconds or 1) <= video.duration_seconds <= request.max_seconds:
            continue
        if request.language and video.language is None:
            # FR-5.3: keep videos without language metadata, flagged "language not verified"
            # in the preview, but only after every video whose language matches.
            unverified.setdefault(video.id, video)
            continue
        if request.language and video.language.lower() != request.language.lower():
            continue
        verified.setdefault(video.id, video)

    videos = tuple(verified.values()) + tuple(v for k, v in unverified.items() if k not in verified)
    target = request.target_seconds
    if target is None:
        count = request.count or 10
        return videos[:count], () if len(videos) >= count else ("count",)

    # Preserve the first (highest-ranked) combination for each count and total.
    cap = request.count or 20
    states: list[dict[int, tuple[Video, ...]]] = [{0: ()}] + [{} for _ in range(cap)]
    for video in videos:
        for size in range(cap, 0, -1):
            current = states[size]
            best_over = next((total for total in current if total > target), None)
            for total, selected in states[size - 1].items():
                next_total = total + video.duration_seconds
                if next_total <= target:
                    current.setdefault(next_total, selected + (video,))
                elif best_over is None or next_total < best_over:
                    if best_over is not None:
                        del current[best_over]
                    current[next_total] = selected + (video,)
                    best_over = next_total
    choices = [
        (abs(total - target), size, total, selected)
        for size in range(1, cap + 1)
        for total, selected in states[size].items()
        if request.count is None or size == request.count
    ]
    if not choices:
        preview = videos[:cap]
        failed = ["count"] if request.count is not None else []
        if 10 * abs(sum(video.duration_seconds for video in preview) - target) > target:
            failed.append("target_seconds")
        return preview, tuple(failed)
    difference, _, _, selected = min(choices)
    return selected, () if 10 * difference <= target else ("target_seconds",)
