"""Local interactive approval command. This module is not registered as a tool."""

import argparse
import json
import re
import sys
from pathlib import Path

from .playlists import preview
from .proposal_store import ProposalStore
from .schemas import ToolError


def main() -> int:
    parser = argparse.ArgumentParser(description="Review and approve a YouTube playlist proposal.")
    parser.add_argument("--db", required=True, type=Path, help="The proposal database used by the MCP server.")
    parser.add_argument("proposal_id")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{32}", args.proposal_id):
        parser.error("Invalid proposal ID")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error("Approval requires an interactive terminal.")
    if not args.db.is_file():
        parser.error("The proposal database does not exist.")
    store = ProposalStore(args.db)
    try:
        reviewed = store.get(args.proposal_id)
    except ToolError as error:
        print(error, file=sys.stderr)
        return 1
    if reviewed.proposal.failures or reviewed.state != "pending":
        print("This proposal is ineligible for approval.", file=sys.stderr)
        return 1
    print(json.dumps(preview(reviewed.proposal), indent=2, ensure_ascii=True))
    try:
        typed = input("To approve this exact preview, type the proposal ID: ").strip()
    except (EOFError, KeyboardInterrupt):
        return 1
    if typed != args.proposal_id or not store.approve(reviewed):
        print("No approval recorded.")
        return 1
    print("Approved. Return to your MCP client to create the playlist.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
