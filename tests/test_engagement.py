import pytest
from analytics_fixture import FakeAnalyticsProvider, FakeQuota

from youtube_mcp.engagement import EngagementArgs, EngagementService
from youtube_mcp.schemas import ToolError, UserLibrary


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
