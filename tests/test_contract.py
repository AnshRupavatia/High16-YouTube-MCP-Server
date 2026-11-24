import pytest
from pydantic import ValidationError

from youtube_mcp.schemas import PlaylistConstraints, QuotaEstimate, ToolError


@pytest.mark.parametrize("extra", [
    {"count": 0}, {"count": 21}, {"target_seconds": "600"},
    {"min_seconds": 601}, {"language": "en US"}, {"visibility": "friends"},
    {"seed_video_ids": ["bad"]}, {"confirmation": True},
])
def test_constraints_reject_invalid_input(extra):
    with pytest.raises(ValidationError):
        PlaylistConstraints(topic="science", max_seconds=600, **extra)


def test_default_constraints_and_quota():
    request = PlaylistConstraints(topic="  science ", max_seconds=600)
    assert request.topic == "science"
    assert request.visibility == "private"
    assert QuotaEstimate(searches=2, reads=6, inserts=11).units == 756
    assert set(ToolError("EXAMPLE", "message", "hint").as_dict()) == {
        "code", "message", "recovery_hint",
    }
