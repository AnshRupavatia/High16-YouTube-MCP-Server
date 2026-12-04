import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio_analytics_tools(tmp_path):
    db = tmp_path / "proposals.sqlite3"
    fixture = Path(__file__).with_name("analytics_fixture.py")
    params = StdioServerParameters(command=sys.executable, args=[str(fixture), str(db)])

    async def exercise():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            assert tools["recommend_videos"].annotations.readOnlyHint
            assert tools["analyze_engagement"].annotations.readOnlyHint

            rec = await session.call_tool("recommend_videos", {"max_seconds": 800, "language": "en"})
            assert not rec.isError
            assert len(rec.structuredContent["data"]["recommendations"]) >= 1
            assert "recommendation" in rec.structuredContent["summary"]

            eng = await session.call_tool("analyze_engagement", {"granularity": "month"})
            assert not eng.isError
            assert eng.structuredContent["data"]["provenance"]["watch_history_available"] is False
            assert eng.structuredContent["summary"].startswith("Analyzed ")

            bad = await session.call_tool("analyze_engagement", {"period_a": "2025-01"})
            assert bad.isError
            assert bad.structuredContent["error"]["code"] == "INVALID_INPUT"

    asyncio.run(exercise())
