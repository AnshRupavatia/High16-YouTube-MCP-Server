import pytest
from analytics_fixture import FakeAnalyticsProvider, FakeQuota

from youtube_mcp.engagement import EngagementArgs, EngagementService
from youtube_mcp.schemas import LibraryEntry, ToolError, UserLibrary


def test_engagement_requires_auth_before_youtube_calls():
    provider = FakeAnalyticsProvider(authenticated=False)
    service = EngagementService(provider, FakeQuota())
    with pytest.raises(ToolError) as exc:
        service.analyze(EngagementArgs())
    assert exc.value.code == "REAUTH_REQUIRED"
    assert provider.calls == ["account"]


def test_engagement_breakdowns_provenance_and_durations():
    provider = FakeAnalyticsProvider()
    service = EngagementService(provider, FakeQuota())
    result = service.analyze(EngagementArgs(granularity="quarter"))

    assert result["denominators"] == {
        "likes": 2,
        "playlist_items": 2,
        "unique_videos": 3,
        "subscriptions": 2,
        "subscription_uploads_sampled": 4,
    }
    assert result["sources"]["likes"]["video_count"] == 2
    assert result["sources"]["playlist_items"]["video_count"] == 2
    assert result["sources"]["subscriptions"]["subscribed_channel_count"] == 2
    assert result["sources"]["subscriptions"]["sampled_uploads_count"] == 4
    assert result["provenance"]["watch_history_available"] is False
    assert "video_publish_date_proxy" in result["provenance"]["likes_date_source"]
    assert result["duration_preferences"]["buckets"] == {
        "<5m": 1,
        "5-10m": 1,
        "10-20m": 1,
        "20-40m": 0,
        ">40m": 0,
    }
    assert result["duration_preferences"]["median_seconds"] == 420
    assert result["trends"]["subscriptions"] == {"2025-Q1": 1, "2026-Q1": 1}


def test_engagement_period_comparison_and_empty_period():
    provider = FakeAnalyticsProvider()
    service = EngagementService(provider, FakeQuota())
    compared = service.analyze(EngagementArgs(period_a="2025-Q1", period_b="2026-Q1"))
    cmp = compared["comparison"]
    assert cmp is not None
    assert "Code Craft" in cmp["new_top_channels"]
    assert cmp["mean_duration_delta_seconds"] == -90.0

    empty_cmp = service.analyze(EngagementArgs(period_a="2020-01", period_b="2020-02"))
    assert empty_cmp["insufficient_data"] is True
    assert "No library activity" in empty_cmp["message"]


def test_engagement_empty_library():
    provider = FakeAnalyticsProvider(library=UserLibrary())
    service = EngagementService(provider, FakeQuota())
    result = service.analyze(EngagementArgs())
    assert result["insufficient_data"] is True
    assert result["denominators"]["unique_videos"] == 0
    assert result["duration_preferences"]["mean_seconds"] is None


def test_engagement_groups_channels_by_id_across_names_and_periods():
    library = FakeAnalyticsProvider().library()
    first = library.likes[0].video
    renamed = first.model_copy(update={"id": "renamed0001", "channel_title": "New name"})
    other = first.model_copy(update={"id": "another0001", "channel_id": "UC" + "z" * 22})
    library = UserLibrary(playlist_items=(
        LibraryEntry(video=first, added_at="2025-01-01T00:00:00Z"),
        LibraryEntry(video=renamed, added_at="2026-01-01T00:00:00Z"),
        LibraryEntry(video=other, added_at="2026-01-01T00:00:00Z"),
    ))
    result = EngagementService(FakeAnalyticsProvider(library=library)).analyze(
        EngagementArgs(period_a="2025-01", period_b="2026-01"),
    )
    assert {row["channel_id"]: row["count"] for row in result["top_channels"]} == {
        first.channel_id: 2, other.channel_id: 1,
    }
    assert result["comparison"]["new_top_channels"] == [other.channel_title]
    assert result["comparison"]["dropped_top_channels"] == []


def test_subscription_only_periods_count_as_activity():
    library = FakeAnalyticsProvider().library()
    subscriptions_only = UserLibrary(subscriptions=library.subscriptions)
    service = EngagementService(FakeAnalyticsProvider(library=subscriptions_only), FakeQuota())
    result = service.analyze(EngagementArgs(period_a="2025-01", period_b="2026-01"))
    assert result["insufficient_data"] is False
    assert result["comparison"]["period_a"]["subscription_count"] == 1
    assert result["comparison"]["period_b"]["subscription_count"] == 1
    assert result["comparison"]["mean_duration_delta_seconds"] is None


def test_missing_playlist_add_date_is_not_counted_as_an_addition():
    library = FakeAnalyticsProvider().library()
    entry = library.playlist_items[0]
    if not entry.video.published_at:
        entry = entry.model_copy(update={"video": entry.video.model_copy(
            update={"published_at": "2026-01-01T00:00:00Z"},
        )})
    entry = entry.model_copy(update={"added_at": None})
    service = EngagementService(FakeAnalyticsProvider(library=UserLibrary(playlist_items=(entry,))), FakeQuota())
    assert service.analyze(EngagementArgs())["trends"]["playlist_items"] == {}


def test_engagement_monthly_trends_and_invalid_periods():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        EngagementArgs(period_a="2025-13", period_b="2026-01")
    with pytest.raises(ValidationError):
        EngagementArgs(period_a="2025-Q5", period_b="2026-Q1")
    with pytest.raises(ValidationError):
        EngagementArgs(period_a="2025-01")

    provider = FakeAnalyticsProvider()
    service = EngagementService(provider, FakeQuota())
    monthly = service.analyze(EngagementArgs(granularity="month"))
    assert monthly["trends"]["subscriptions"] == {"2025-01": 1, "2026-01": 1}

    one_empty = service.analyze(EngagementArgs(period_a="2020-01", period_b="2026-Q1"))
    assert one_empty["insufficient_data"] is False
    assert "2020-01" in one_empty["message"]
