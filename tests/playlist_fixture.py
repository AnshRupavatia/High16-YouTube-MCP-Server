from contextlib import contextmanager

from youtube_mcp.schemas import Account, ToolError, Video

CHANNEL = "UC" + "a" * 22


def video(number, seconds, **changes):
    fields = dict(
        id=f"{number:011d}", title=f"Video {number}", channel_id=CHANNEL,
        channel_title="Fixture channel", duration_seconds=seconds, language="en",
    )
    return Video(**(fields | changes))


class FixtureProvider:
    def __init__(self):
        self.identity = Account("fixture", CHANNEL, True)
        self.calls = []
        self.items = [video(1, 320), video(2, 300), video(3, 300)]
        self.playlist_error = None
        self.item_error = None

    def account(self):
        return self.identity

    def search_videos(self, query, limit):
        self.calls.append(("search", query))
        return [v.id for v in self.items][:limit]

    def videos(self, ids):
        self.calls.append(("videos", ids))
        return [v for v in self.items if v.id in ids]

    def category_names(self, region):
        self.calls.append(("categories", region))
        return {"27": "Education"}

    def create_playlist(self, title, visibility):
        self.calls.append(("create", title, visibility))
        if self.playlist_error:
            raise self.playlist_error
        return "PLfixture"

    def insert_item(self, playlist_id, video_id):
        self.calls.append(("insert", video_id))
        if self.item_error and video_id == self.items[-1].id:
            raise self.item_error


class FixtureQuota:
    def __init__(self):
        self.remaining = 10000

    def check(self, estimate):
        if estimate.units > self.remaining:
            raise ToolError("QUOTA_BUDGET_EXCEEDED", "Budget exhausted.", "Wait for reset.")

    @contextmanager
    def reserve(self, estimate):
        self.check(estimate)
        yield

    def status(self):
        return {"remaining": self.remaining}


if __name__ == "__main__":
    import asyncio
    import sys
    from pathlib import Path

    from youtube_mcp.playlists import PlaylistService
    from youtube_mcp.proposal_store import ProposalStore
    from youtube_mcp.server import build_server, run_stdio

    service = PlaylistService(FixtureProvider(), FixtureQuota(), ProposalStore(Path(sys.argv[1])))
    asyncio.run(run_stdio(build_server(service, Path(__file__).resolve().parents[1] / "skills")))
