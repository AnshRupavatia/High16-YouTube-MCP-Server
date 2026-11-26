import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from time import time

from .schemas import PlaylistProposal, ToolError


@dataclass(frozen=True)
class StoredProposal:
    proposal: PlaylistProposal
    digest: str
    approved: bool
    state: str
    remote_id: str | None
    outcomes: list[dict]


class ProposalStore:
    def __init__(self, path: Path):
        self.path = path
        with closing(self._connect()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS playlist_proposals (
                    id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, digest TEXT NOT NULL,
                    approved_digest TEXT, state TEXT NOT NULL DEFAULT 'pending',
                    remote_id TEXT, outcomes TEXT NOT NULL DEFAULT '[]'
                )"""
            )

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    def save(self, proposal: PlaylistProposal) -> None:
        snapshot = proposal.model_dump_json()
        digest = self._digest(snapshot)
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO playlist_proposals (id,snapshot,digest) VALUES (?,?,?)",
                (proposal.id, snapshot, digest),
            )

    @staticmethod
    def _digest(snapshot: str) -> str:
        return hashlib.sha256(snapshot.encode()).hexdigest()

    def get(self, proposal_id: str) -> StoredProposal:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM playlist_proposals WHERE id=?", (proposal_id,)
            ).fetchone()
        if row is None:
            raise ToolError("UNKNOWN_PROPOSAL", "Proposal not found.", "Generate a new preview.")
        if self._digest(row["snapshot"]) != row["digest"]:
            raise ToolError("INVALID_PROPOSAL", "Proposal content changed.", "Generate a new preview.")
        return StoredProposal(
            PlaylistProposal.model_validate_json(row["snapshot"]),
            row["digest"], row["approved_digest"] == row["digest"],
            row["state"], row["remote_id"], json.loads(row["outcomes"]),
        )

    def approve(self, reviewed: StoredProposal) -> bool:
        if reviewed.proposal.failures:
            return False
        with closing(self._connect()) as db, db:
            return db.execute(
                """UPDATE playlist_proposals SET approved_digest=digest
                   WHERE id=? AND digest=? AND state='pending' AND ? > ?""",
                (reviewed.proposal.id, reviewed.digest, reviewed.proposal.expires_at, time()),
            ).rowcount == 1

    def claim(self, reviewed: StoredProposal) -> bool:
        with closing(self._connect()) as db, db:
            return self.claim_in_transaction(db, reviewed)

    def claim_in_transaction(self, db: sqlite3.Connection, reviewed: StoredProposal) -> bool:
        return db.execute(
            """UPDATE playlist_proposals SET state='writing'
               WHERE id=? AND digest=? AND approved_digest=digest AND state='pending' AND ? > ?""",
            (reviewed.proposal.id, reviewed.digest, reviewed.proposal.expires_at, time()),
        ).rowcount == 1

    def record(self, proposal_id: str, remote_id: str | None, outcomes: list[dict], state: str) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                """UPDATE playlist_proposals SET remote_id=?, outcomes=?, state=?
                   WHERE id=? AND state='writing'""",
                (remote_id, json.dumps(outcomes), state, proposal_id),
            )
