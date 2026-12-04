import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from similarity_fixture import CH_SOURCE, SRC_VIDEO


def test_stdio_similarity_tools(tmp_path):
    db = tmp_path / "proposals.sqlite3"
    fixture = Path(__file__).with_name("similarity_fixture.py")
    params = StdioServerParameters(command=sys.executable, args=[str(fixture), str(db)])

    async def exercise():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            assert tools["get_video_details"].annotations.readOnlyHint
            assert tools["find_similar_videos"].annotations.readOnlyHint
            assert tools["find_similar_channels"].annotations.readOnlyHint

            details = await session.call_tool("get_video_details", {"video": SRC_VIDEO.id})
            assert not details.isError
            assert details.structuredContent["data"]["video_id"] == SRC_VIDEO.id
            assert "metadata" in details.structuredContent["data"]["metadata_only_notice"].lower()
            assert details.structuredContent["summary"].startswith(f"Video {SRC_VIDEO.id}: ")
            assert SRC_VIDEO.title not in details.structuredContent["summary"]

            sim_vids = await session.call_tool("find_similar_videos", {"video": f"https://youtu.be/{SRC_VIDEO.id}"})
            assert not sim_vids.isError
            assert len(sim_vids.structuredContent["data"]["results"]) >= 1
            assert "similar video" in sim_vids.structuredContent["summary"]

            sim_chs = await session.call_tool("find_similar_channels", {"channel": CH_SOURCE.handle})
            assert not sim_chs.isError
            assert len(sim_chs.structuredContent["data"]["results"]) >= 1
            assert "similar channel" in sim_chs.structuredContent["summary"]

            bad = await session.call_tool("find_similar_videos", {"video": "invalid"})
            assert bad.isError
            assert bad.structuredContent["error"]["code"] == "INVALID_ID"

            bad_ch = await session.call_tool("find_similar_channels", {"channel": "invalid-channel"})
            assert bad_ch.isError
            assert bad_ch.structuredContent["error"]["code"] == "INVALID_ID"

    asyncio.run(exercise())
