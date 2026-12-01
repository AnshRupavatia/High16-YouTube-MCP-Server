import pytest
from fixture_provider import FIXTURE_CHANNEL, FIXTURE_VIDEO, FixtureYouTubeProvider

from youtube_mcp.cli import read_tools
from youtube_mcp.playlists import PlaylistService
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.quota import QuotaCost, QuotaLedger
from youtube_mcp.schemas import PlaylistConstraints, ToolError
from youtube_mcp.storage import Storage


@pytest.mark.parametrize(("name", "arguments"), [
    ("find_similar_videos", {"video": FIXTURE_VIDEO.id}),
    ("find_similar_channels", {"channel": FIXTURE_CHANNEL.id}),
    ("recommend_videos", {"topic": "fixture"}),
    ("analyze_engagement", {}),
])
def test_insufficient_workflow_budget_rejects_before_any_provider_request(tmp_path, name, arguments):
    quota = QuotaLedger(
        Storage(tmp_path / "quota.sqlite"), daily=QuotaCost(1000, 100, 8), course_reserve=0,
    )
    provider = FixtureYouTubeProvider()
    tool = next(tool for tool in read_tools(provider, quota) if tool.name == name)
    with pytest.raises(ToolError) as exc:
        tool.call(tool.inputs.model_validate(arguments))
    assert exc.value.code == "QUOTA_BUDGET_EXCEEDED"
    assert provider.calls == []
    assert quota.attempt_units() == 0


@pytest.mark.parametrize("workflow", ["similar_videos", "similar_channels", "playlist"])
def test_six_worst_case_workflows_fit_daily_allocation(tmp_path, workflow):
    planned = []

    class RecordingLedger(QuotaLedger):
        def reserve(self, estimate):
            planned.append(estimate)
            return super().reserve(estimate)

    quota = RecordingLedger(Storage(tmp_path / "quota.sqlite"))
    provider = FixtureYouTubeProvider()
    if workflow == "playlist":
        service = PlaylistService(provider, quota, ProposalStore(quota.storage.path))
        preview = service.propose(PlaylistConstraints(topic="fixture", max_seconds=600))
        # One playlist insert and one item insert are shown before approval.
        assert preview["insertion_units"] == 100
    else:
        name, arguments = {
            "similar_videos": ("find_similar_videos", {"video": FIXTURE_VIDEO.id}),
            "similar_channels": ("find_similar_channels", {"channel": FIXTURE_CHANNEL.id}),
        }[workflow]
        tool = next(tool for tool in read_tools(provider, quota) if tool.name == name)
        tool.call(tool.inputs.model_validate(arguments))

    estimate, = planned
    assert estimate.units <= 1500
    for _ in range(6):
        with quota.reserve(estimate):
            for method, attempts in (
                ("search.list", estimate.searches),
                ("videos.list", estimate.reads),
                ("playlistItems.insert", estimate.inserts),
            ):
                for _ in range(attempts):
                    quota.debit(method)
    status = quota.status()
    assert status["used"]["course_units"] == 6 * estimate.units
    assert status["used"]["search_calls"] == 6 * estimate.searches
    assert min(status["remaining"].values()) >= 0
