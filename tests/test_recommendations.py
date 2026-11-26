import pytest
from analytics_fixture import (
    CANDIDATE_1,
    CANDIDATE_LONG_ES,
    LIKED_1,
    FakeAnalyticsProvider,
    FakeQuota,
)

from youtube_mcp.recommendations import RecommendArgs, RecommendationService
from youtube_mcp.schemas import ToolError, UserLibrary


def test_recommend_requires_auth_before_youtube_calls():
    provider = FakeAnalyticsProvider(authenticated=False)
    service = RecommendationService(provider, FakeQuota())
    with pytest.raises(ToolError) as exc:
        service.recommend(RecommendArgs())
    assert exc.value.code == "REAUTH_REQUIRED"
    assert provider.calls == ["account"]


def test_recommend_excludes_seen_private_and_applies_filters():
    provider = FakeAnalyticsProvider()
    service = RecommendationService(provider, FakeQuota())
    result = service.recommend(RecommendArgs(max_seconds=800, language="en", count=5))
    ids = [item["video_id"] for item in result["recommendations"]]
    assert LIKED_1.id not in ids
    assert CANDIDATE_LONG_ES.id not in ids
    assert CANDIDATE_1.id in ids
    assert all(item["reasons"] for item in result["recommendations"])
    assert not result["profile_summary"]["sparse_profile"]


def test_recommend_sparse_profile_without_and_with_topic():
    provider = FakeAnalyticsProvider(library=UserLibrary())
    service = RecommendationService(provider, FakeQuota())

    no_topic = service.recommend(RecommendArgs())
    assert no_topic["recommendations"] == []
    assert no_topic["profile_summary"]["sparse_profile"] is True
    assert "too few" in no_topic["notice"].lower()

    with_topic = service.recommend(RecommendArgs(topic="optics"))
    assert with_topic["profile_summary"]["sparse_profile"] is True
    assert "topic-based" in with_topic["notice"].lower()
    assert len(with_topic["recommendations"]) >= 1


def test_recommend_blocks_when_quota_insufficient():
    provider = FakeAnalyticsProvider()
    service = RecommendationService(provider, FakeQuota(remaining=10))
    with pytest.raises(ToolError) as exc:
        service.recommend(RecommendArgs())
    assert exc.value.code == "QUOTA_EXCEEDED"
    assert provider.calls == ["account"]


def test_recommend_boundaries_custom_scorer_and_truncation():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RecommendArgs(count=0)
    with pytest.raises(ValidationError):
        RecommendArgs(count=51)

    provider = FakeAnalyticsProvider(
        library=UserLibrary(
            likes=FakeAnalyticsProvider().library().likes,
            playlist_items=FakeAnalyticsProvider().library().playlist_items,
            subscriptions=FakeAnalyticsProvider().library().subscriptions,
            truncated=True,
        )
    )
    service = RecommendationService(
        provider,
        FakeQuota(),
        scorer=lambda video, profile, topic: (0.99, ["custom FR-1 scorer"]),
    )
    res = service.recommend(RecommendArgs(max_seconds=480, count=50))
    ids = [r["video_id"] for r in res["recommendations"]]
    assert CANDIDATE_1.id in ids  # exact max_seconds=480 boundary included
    assert res["recommendations"][0]["reasons"] == ["custom FR-1 scorer"]
    assert "truncated" in res["notice"].lower()
