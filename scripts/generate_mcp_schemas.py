"""Generate the checked-in MCP input schemas from the offline tool registry."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "user" / "mcp-schemas.json"


async def collect_schemas() -> str:
    with TemporaryDirectory() as directory:
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(ROOT / "tests" / "team_fixture.py"), str(Path(directory) / "fixture.sqlite")],
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            response = await session.list_tools()
            tools = {
                tool.name: {
                    "description": tool.description,
                    "inputSchema": tool.inputSchema,
                    "readOnly": tool.annotations.readOnlyHint if tool.annotations else None,
                }
                for tool in response.tools
            }
    return json.dumps({"tools": tools}, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the checked-in file is stale.")
    args = parser.parse_args()
    generated = asyncio.run(collect_schemas())
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != generated:
            print("MCP schemas are stale. Run uv run python scripts/generate_mcp_schemas.py.", file=sys.stderr)
            return 1
        print("MCP input schemas are current.")
    else:
        OUTPUT.write_text(generated, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
