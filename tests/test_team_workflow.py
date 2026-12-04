import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl
from similarity_fixture import CH_SOURCE, SRC_VIDEO

from youtube_mcp.proposal_store import ProposalStore


def test_team_fixture_seed_to_playlist(tmp_path):
    db = tmp_path / "state.sqlite"
    fixture = Path(__file__).with_name("team_fixture.py")
    params = StdioServerParameters(command=sys.executable, args=[str(fixture), str(db)])

    async def exercise():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()

            skills = await session.read_resource(AnyUrl("youtube://skills"))
            assert json.loads(skills.contents[0].text) == [
                "brain-ingest", "brain-query", "brain-refine", "local-check", "video-to-playlist",
            ]

            async def call(name, args):
                result = await session.call_tool(name, args)
                assert not result.isError, result.structuredContent
                return result.structuredContent["data"]

            assert (await call("get_video_details", {"video": SRC_VIDEO.id}))["youtube_metadata"]["title"]
            ranked = await call("find_similar_videos", {"video": SRC_VIDEO.id})
            assert ranked["results"]
            related = await call("find_similar_channels", {"channel": CH_SOURCE.id})
            assert related["results"]
            assert (await call("recommend_videos", {"topic": "fixture"}))["recommendations"]
            assert (await call("analyze_engagement", {}))["denominators"]["likes"] == 1

            for name, key in (("get_video_details", "video"), ("find_similar_channels", "channel")):
                invalid = await session.call_tool(name, {key: "https://[broken"})
                assert invalid.isError
                assert invalid.structuredContent["error"]["code"] == "INVALID_ID"

            seed = ranked["results"][0]["video_id"]
            proposed = await call("propose_playlist", {
                "topic": "Fixture study", "count": 1, "max_seconds": 1800, "seed_video_ids": [seed],
            })
            assert proposed["videos"][0]["video_id"] == seed
            proposal_id = proposed["proposal_id"]
            refused = await session.call_tool("create_playlist", {"proposal_id": proposal_id})
            assert refused.isError
            assert refused.structuredContent["error"]["code"] == "CONFIRMATION_REQUIRED"
            store = ProposalStore(db)
            assert store.approve(store.get(proposal_id))
            created = await call("create_playlist", {"proposal_id": proposal_id})
            assert created["outcomes"] == [{"video_id": seed, "status": "added"}]
            assert created["analysis"]["duration_seconds"] == proposed["total_seconds"]

    asyncio.run(exercise())
