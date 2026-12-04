from collections import Counter
from contextlib import nullcontext
from time import time
from uuid import uuid4

from .categories import category_label, category_names
from .playlist_selection import select_videos
from .proposal_store import ProposalStore, StoredProposal
from .provider import YouTubeDataProvider
from .quota import READ_ATTEMPTS, QuotaLedger
from .schemas import (
    MAX_CANDIDATES,
    PlaylistConstraints,
    PlaylistProposal,
    Quota,
    QuotaEstimate,
    ToolError,
    YouTubeProvider,
)


def playlist_title(proposal: PlaylistProposal) -> str:
    return proposal.constraints.title or proposal.constraints.topic


def preview(proposal: PlaylistProposal) -> dict:
    entries = []
    total = 0
    for video in proposal.videos:
        total += video.duration_seconds
        entries.append({
            "video_id": video.id,
            "youtube_metadata": {"title": video.title, "channel": video.channel_title},
            "duration_seconds": video.duration_seconds,
            "running_total_seconds": total,
            "url": f"https://www.youtube.com/watch?v={video.id}",
            "category": video.category,
            "category_name": category_label(proposal.category_names, video.category),
            "language": video.language,
            "language_verified": video.language is not None,
        })
    return {
        "proposal_id": proposal.id, "title": playlist_title(proposal),
        "channel_id": proposal.channel_id, "expires_at": proposal.expires_at,
        "visibility": proposal.constraints.visibility, "videos": entries,
        "total_seconds": total, "failed_constraints": proposal.failures,
        "insertion_units": QuotaEstimate(inserts=1 + len(entries)).units if entries else 0,
    }


class PlaylistService:
    def __init__(self, provider: YouTubeProvider, quota: Quota, store: ProposalStore):
        self.provider = provider
        self.quota = quota
        self.store = store

    def propose(self, request: PlaylistConstraints) -> dict:
        cap = request.count or (20 if request.target_seconds else 10)
        estimate = QuotaEstimate(searches=READ_ATTEMPTS, reads=2 * READ_ATTEMPTS, inserts=1 + cap)
        with self.quota.reserve(estimate):
            account = self.provider.account()
            found = self.provider.search_videos(request.topic, MAX_CANDIDATES)
            ids = list(dict.fromkeys([*request.seed_video_ids, *found]))[:MAX_CANDIDATES]
            by_id = {video.id: video for video in self.provider.videos(ids)} if ids else {}
            names = category_names(self.provider) if by_id else {}
        candidates = [by_id[video_id] for video_id in ids if video_id in by_id]
        videos, failures = select_videos(candidates, request)
        proposal = PlaylistProposal(
            id=uuid4().hex, account_id=account.id, channel_id=account.channel_id,
            expires_at=int(time()) + 86400, constraints=request, videos=videos, failures=failures,
            category_names={
                video.category: names[video.category] for video in videos if video.category in names
            },
        )
        self.store.save(proposal)
        result = preview(proposal)
        result["unverified_language_video_ids"] = [v.id for v in candidates if not v.language]
        return result

    def create(self, proposal_id: str) -> dict:
        saved = self.store.get(proposal_id)
        proposal = saved.proposal
        account = self.provider.account()
        if account.id != proposal.account_id:
            raise ToolError("ACCOUNT_CHANGED", "The account differs from the preview.", "Generate a new preview.")
        if proposal.channel_id and account.channel_id and proposal.channel_id != account.channel_id:
            raise ToolError("ACCOUNT_CHANGED", "The channel differs from the preview.", "Generate a new preview.")
        if saved.state != "pending":
            return self._result(saved)
        if time() >= proposal.expires_at:
            raise ToolError("PROPOSAL_EXPIRED", "The proposal has expired.", "Generate a new preview.")
        if proposal.failures or not saved.approved:
            raise ToolError(
                "CONFIRMATION_REQUIRED", "A feasible proposal needs local approval.",
                "Review the preview and approve it in your terminal.",
            )
        if not account.channel_id or not proposal.channel_id:
            raise ToolError("NO_YOUTUBE_CHANNEL", "This account has no YouTube channel.", "Create a channel first.")
        if not account.can_write:
            raise ToolError(
                "REAUTH_REQUIRED", "Playlist write access is required.",
                f"Run youtube-mcp authorize-write {proposal_id} in your local terminal.",
            )
        session = (
            self.provider.bind_write_account(account) if isinstance(self.provider, YouTubeDataProvider) else nullcontext()
        )
        with session:
            self._claim_and_write(saved)
        result = self.store.get(proposal_id)
        if result.state == "pending":
            raise ToolError("APPROVAL_UNAVAILABLE", "The proposal could not be claimed.", "Review a new preview.")
        return self._result(result)

    def _claim_and_write(self, saved: StoredProposal) -> None:
        proposal = saved.proposal
        estimate = QuotaEstimate(inserts=1 + len(proposal.videos))
        if isinstance(self.quota, QuotaLedger):
            if self.store.path.resolve() != self.quota.storage.path.resolve():
                raise RuntimeError("Playlist proposals and quota must share the same SQLite database.")
            with self.quota.reserve_if(estimate, lambda db: self.store.claim_in_transaction(db, saved)) as claimed:
                if claimed:
                    self._write(proposal)
        else:
            with self.quota.reserve(estimate):
                if self.store.claim(saved):
                    self._write(proposal)

    def _write(self, proposal: PlaylistProposal) -> None:
        remote_id = None
        outcomes = []
        state = "complete"
        try:
            remote_id = self.provider.create_playlist(
                playlist_title(proposal), proposal.constraints.visibility,
            )
            self.store.record(proposal.id, remote_id, outcomes, "writing")
            for video in proposal.videos:
                try:
                    self.provider.insert_item(remote_id, video.id)
                except ToolError as error:
                    if error.code not in {"VIDEO_UNAVAILABLE", "ITEM_FORBIDDEN"}:
                        raise
                    outcomes.append({"video_id": video.id, "status": "failed", "code": error.code})
                else:
                    outcomes.append({"video_id": video.id, "status": "added"})
                self.store.record(proposal.id, remote_id, outcomes, "writing")
        except ToolError as error:
            state = "reconcile" if error.code in {"NETWORK_ERROR", "UPSTREAM_TIMEOUT"} else "stopped"
            outcomes.append({"status": state, "code": error.code})
        except Exception:
            # The upstream outcome may be unknown. Preserve the claim and prevent a retry.
            state = "reconcile"
        self.store.record(proposal.id, remote_id, outcomes, state)

    @staticmethod
    def _result(saved: StoredProposal) -> dict:
        completed = {row.get("video_id") for row in saved.outcomes}
        added = {row["video_id"] for row in saved.outcomes if row["status"] == "added"}
        videos = [v for v in saved.proposal.videos if v.id in added]
        return {
            "state": saved.state,
            "url": f"https://www.youtube.com/playlist?list={saved.remote_id}" if saved.remote_id else None,
            "outcomes": saved.outcomes,
            "unconfirmed_video_ids": [v.id for v in saved.proposal.videos if v.id not in completed],
            "analysis": {
                "duration_seconds": sum(v.duration_seconds for v in videos),
                "channels": dict(Counter(v.channel_id for v in videos)),
                "categories": dict(Counter(
                    category_label(saved.proposal.category_names, v.category) or "unknown" for v in videos
                )),
            },
        }
