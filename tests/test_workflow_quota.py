import pytest
from fixture_provider import FIXTURE_CHANNEL, FIXTURE_VIDEO, FixtureYouTubeProvider

from youtube_mcp.cli import read_tools
from youtube_mcp.quota import QuotaCost, QuotaLedger
from youtube_mcp.schemas import ToolError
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
