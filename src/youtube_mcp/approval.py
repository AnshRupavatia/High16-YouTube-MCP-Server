"""Local interactive approval command. This module is not registered as a tool."""

import argparse
import json
import re
import sys
from pathlib import Path
from time import time

from .playlists import preview
from .proposal_store import ProposalStore, StoredProposal
from .schemas import Account, ToolError


def verify_write_approval(store: ProposalStore, reviewed: StoredProposal, account: Account) -> None:
    current = store.get(reviewed.proposal.id)
    proposal = current.proposal
    if current.digest != reviewed.digest:
        raise ToolError("INVALID_PROPOSAL", "The proposal changed.", "Review a new preview.")
    if (account.id, account.channel_id) != (proposal.account_id, proposal.channel_id):
        raise ToolError("ACCOUNT_CHANGED", "The account or channel differs from the preview.", "Generate a new preview.")
    if proposal.expires_at <= time():
        raise ToolError("PROPOSAL_EXPIRED", "The proposal has expired.", "Generate a new preview.")
    if current.state != "pending" or proposal.failures or not current.approved:
        raise ToolError(
            "CONFIRMATION_REQUIRED", "A feasible pending proposal needs local approval.",
            "Review and approve an exact preview before requesting write consent.",
        )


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
