"""Category IDs are shown with readable names in every tool (FR-4.1, SK-1, #18)."""

import pytest
from analytics_fixture import FakeAnalyticsProvider
from analytics_fixture import FakeQuota as AnalyticsQuota
from similarity_fixture import SRC_VIDEO, FakeSimilarityProvider
from similarity_fixture import FakeQuota as SimilarityQuota

from youtube_mcp.categories import DEFAULT_REGION, category_label, category_names
from youtube_mcp.engagement import EngagementArgs, EngagementService
from youtube_mcp.recommendations import RecommendArgs, RecommendationService
from youtube_mcp.schemas import ToolError
from youtube_mcp.similarity import (
    GetVideoDetailsArgs,
    SimilarityService,
    SimilarVideosArgs,
)

# The fixtures store category IDs such as "Science"; give each ID a distinct readable name.
NAMES = {"Science": "Science & Technology", "Education": "Education & Learning"}


class NamedAnalytics(FakeAnalyticsProvider):
    def category_names(self, region):
        assert region == DEFAULT_REGION
        return NAMES


class NamedSimilarity(FakeSimilarityProvider):
    def category_names(self, region):
        return NAMES


class FailingLookup(FakeAnalyticsProvider):
    def category_names(self, region):
        raise ToolError("UPSTREAM_ERROR", "Synthetic failure.", "Try later.")


def test_label_falls_back_to_the_id():
    assert category_label(NAMES, "Science") == "Science & Technology"
    assert category_label(NAMES, "History") == "History"
    assert category_label(NAMES, None) is None
    assert category_names(FailingLookup()) == {}


def test_engagement_rows_carry_id_and_name():
    result = EngagementService(NamedAnalytics(), AnalyticsQuota()).analyze(
        EngagementArgs(period_a="2025-04", period_b="2026-01"),
    )
    top = {row["category_id"]: row["name"] for row in result["top_categories"]}
    assert top["Science"] == "Science & Technology"
    assert top["Education"] == "Education & Learning"
    likes = result["sources"]["likes"]["top_categories"]
    assert all(row["name"] == NAMES.get(row["category_id"], row["category_id"]) for row in likes)
    shifts = result["comparison"]["category_shifts"]
    assert shifts
    assert set(shifts) <= set(NAMES.values())


def test_recommendations_use_names_in_rows_and_reasons():
    result = RecommendationService(NamedAnalytics(), AnalyticsQuota()).recommend(RecommendArgs(count=5))
    rows = result["recommendations"]
    assert rows
    for row in rows:
        assert row["category_name"] == NAMES.get(row["category"], row["category"])
    reasons = [reason for row in rows for reason in row["reasons"] if reason.startswith("preferred category")]
    assert reasons
    assert all(reason.removeprefix("preferred category (").rstrip(")") in NAMES.values() for reason in reasons)
    summary = result["profile_summary"]
    assert summary["preferred_category_names"] == [NAMES[c] for c in summary["preferred_categories"]]


def test_similarity_results_include_category_names():
    service = SimilarityService(NamedSimilarity(), SimilarityQuota())
    details = service.get_video_details(GetVideoDetailsArgs(video=SRC_VIDEO.id))
    assert (details["category"], details["category_name"]) == ("Science", "Science & Technology")
    similar = service.find_similar_videos(SimilarVideosArgs(video=SRC_VIDEO.id))
    assert similar["results"]
    assert all(row["category_name"] == NAMES.get(row["category"], row["category"]) for row in similar["results"])


@pytest.mark.parametrize("service", [EngagementService, RecommendationService])
def test_a_failed_lookup_keeps_the_tool_working(service):
    provider = FailingLookup()
    if service is EngagementService:
        result = service(provider, AnalyticsQuota()).analyze(EngagementArgs())
        assert all(row["name"] == row["category_id"] for row in result["top_categories"])
    else:
        result = service(provider, AnalyticsQuota()).recommend(RecommendArgs(count=5))
        assert all(row["category_name"] == row["category"] for row in result["recommendations"])
