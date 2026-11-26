import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl

from youtube_mcp import approval
from youtube_mcp.proposal_store import ProposalStore


def test_stdio_playlist_workflow(tmp_path, monkeypatch):
    db = tmp_path / "proposals.sqlite3"
    fixture = Path(__file__).with_name("playlist_fixture.py")
    params = StdioServerParameters(command=sys.executable, args=[str(fixture), str(db)])

    async def exercise():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            assert tools["propose_playlist"].annotations.readOnlyHint
            assert not tools["create_playlist"].annotations.readOnlyHint
            assert tools["create_playlist"].inputSchema["additionalProperties"] is False
            resources = {str(resource.uri) for resource in (await session.list_resources()).resources}
            assert resources == {"youtube://quota", "youtube://skills"}
            skills = await session.read_resource(AnyUrl("youtube://skills"))
            assert "video-to-playlist" in json.loads(skills.contents[0].text)
            quota = await session.read_resource(AnyUrl("youtube://quota"))
            assert json.loads(quota.contents[0].text)["remaining"] == 10000

            proposed = await session.call_tool(
                "propose_playlist", {"topic": "science", "max_seconds": 325, "target_seconds": 600},
            )
            assert not proposed.isError
            data = proposed.structuredContent["data"]
            assert data["total_seconds"] == 600 and data["insertion_units"] == 150
            args = {"proposal_id": data["proposal_id"]}
            before = await session.call_tool("create_playlist", args)
            assert before.isError and before.structuredContent["error"]["code"] == "CONFIRMATION_REQUIRED"
            forged = await session.call_tool("create_playlist", args | {"confirmed": True})
            assert forged.isError and forged.structuredContent["error"]["code"] == "INVALID_INPUT"

            monkeypatch.setattr(sys, "argv", ["approval", "--db", str(db), data["proposal_id"]])
            monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
            monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
            monkeypatch.setattr("builtins.input", lambda _: "decline")
            assert approval.main() == 1
            assert not ProposalStore(db).get(data["proposal_id"]).approved
            monkeypatch.setattr("builtins.input", lambda _: data["proposal_id"])
            assert approval.main() == 0

            created = await session.call_tool("create_playlist", args)
            assert not created.isError
            assert created.structuredContent["data"]["url"].endswith("PLfixture")
            assert (await session.call_tool("create_playlist", args)).structuredContent == created.structuredContent

    asyncio.run(exercise())
