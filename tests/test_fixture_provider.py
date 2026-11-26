import pytest
from fixture_provider import FIXTURE_VIDEO, FixtureYouTubeProvider

from youtube_mcp.schemas import ToolError, YouTubeProvider


def test_fixture_records_calls_and_injected_errors():
    fixture = FixtureYouTubeProvider()
    provider: YouTubeProvider = fixture
    ids = provider.search_videos("topic", 10)
    assert provider.videos(ids) == [FIXTURE_VIDEO]
    fixture.errors["videos"] = ToolError("RATE_LIMITED", "Rate limited.", "Try again later.")
    with pytest.raises(ToolError) as exc:
        provider.videos(ids)
    assert exc.value.code == "RATE_LIMITED"
    assert fixture.calls == [("search_videos", "topic", 10), ("videos", tuple(ids)), ("videos", tuple(ids))]


def test_fixture_rejects_unauthenticated_library_and_readonly_write_before_api_call():
    unsigned = FixtureYouTubeProvider(account=None)
    with pytest.raises(ToolError, match="Login"):
        unsigned.library()
    readonly = FixtureYouTubeProvider()
    with pytest.raises(ToolError, match="Write consent"):
        readonly.create_playlist("A playlist", "private")
    assert unsigned.calls == readonly.calls == []
