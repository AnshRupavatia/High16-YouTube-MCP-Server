"""The terminal approval gate (FR-5.5, NFR-7, TQ-9, #22)."""

import sys
from dataclasses import replace

import pytest
from playlist_fixture import CHANNEL, FixtureProvider, FixtureQuota

from youtube_mcp import approval
from youtube_mcp.playlists import PlaylistService
from youtube_mcp.proposal_store import ProposalStore
from youtube_mcp.schemas import Account, PlaylistConstraints, ToolError

FEASIBLE = dict(topic="science", target_seconds=600, max_seconds=325)
INFEASIBLE = FEASIBLE | {"target_seconds": 5000}


@pytest.fixture
def setup(tmp_path):
    db = tmp_path / "proposals.sqlite3"
    store = ProposalStore(db)
    service = PlaylistService(FixtureProvider(), FixtureQuota(), store)

    def propose(**constraints) -> str:
        return service.propose(PlaylistConstraints(**constraints))["proposal_id"]

    return db, store, propose


@pytest.fixture
def terminal(monkeypatch):
    """Run approval.main() as if from an interactive terminal, typing the given answer."""
    def run(*args, answer=None, tty=True):
        monkeypatch.setattr(sys, "argv", ["high16-approve", *map(str, args)])
        monkeypatch.setattr(sys.stdin, "isatty", lambda: tty)
        monkeypatch.setattr(sys.stdout, "isatty", lambda: tty)

        def typed(_prompt):
            if isinstance(answer, BaseException):
                raise answer
            if answer is None:
                pytest.fail("The command must not prompt in this case")
            return answer

        monkeypatch.setattr("builtins.input", typed)
        return approval.main()

    return run


def test_typing_the_exact_id_approves(setup, terminal, capsys):
    db, store, propose = setup
    key = propose(**FEASIBLE)
    assert terminal("--db", db, key, answer=f"  {key}  ") == 0
    assert store.get(key).approved
    out = capsys.readouterr().out
    assert key in out and "Approved." in out


@pytest.mark.parametrize("answer", ["", "yes", "y", "decline", "0" * 32])
def test_anything_but_the_exact_id_declines(setup, terminal, capsys, answer):
    db, store, propose = setup
    key = propose(**FEASIBLE)
    assert terminal("--db", db, key, answer=answer) == 1
    assert not store.get(key).approved
    assert "No approval recorded." in capsys.readouterr().out


@pytest.mark.parametrize("interrupt", [EOFError(), KeyboardInterrupt()])
def test_closed_or_interrupted_prompt_declines(setup, terminal, interrupt):
    db, store, propose = setup
    key = propose(**FEASIBLE)
    assert terminal("--db", db, key, answer=interrupt) == 1
    assert not store.get(key).approved


def test_invalid_id_is_rejected_before_reading_the_database(tmp_path, terminal):
    with pytest.raises(SystemExit) as exc:
        terminal("--db", tmp_path / "missing.sqlite3", "not-a-proposal-id")
    assert exc.value.code == 2
    assert not (tmp_path / "missing.sqlite3").exists()


def test_non_interactive_terminal_is_refused(setup, terminal):
    """Prompt injection or an AI client cannot approve: a human must be at a real terminal."""
    db, store, propose = setup
    key = propose(**FEASIBLE)
    with pytest.raises(SystemExit) as exc:
        terminal("--db", db, key, tty=False)
    assert exc.value.code == 2
    assert not store.get(key).approved


def test_missing_database_is_refused(tmp_path, terminal):
    with pytest.raises(SystemExit) as exc:
        terminal("--db", tmp_path / "missing.sqlite3", "a" * 32)
    assert exc.value.code == 2
    assert not (tmp_path / "missing.sqlite3").exists()


def test_unknown_proposal_reports_the_error(setup, terminal, capsys):
    db, _, _ = setup
    assert terminal("--db", db, "b" * 32) == 1
    assert "Proposal not found." in capsys.readouterr().err


def test_infeasible_proposal_cannot_be_approved(setup, terminal, capsys):
    db, store, propose = setup
    key = propose(**INFEASIBLE)
    assert terminal("--db", db, key) == 1
    assert "ineligible" in capsys.readouterr().err
    assert not store.get(key).approved


def test_already_claimed_proposal_cannot_be_approved_again(setup, terminal, capsys):
    db, store, propose = setup
    key = propose(**FEASIBLE)
    assert store.approve(store.get(key))
    assert store.claim(store.get(key))
    assert terminal("--db", db, key) == 1
    assert "ineligible" in capsys.readouterr().err


# verify_write_approval: rechecked when the user grants write access for a reviewed proposal.

def account_for(store, key, **changes):
    proposal = store.get(key).proposal
    return replace(Account(proposal.account_id, proposal.channel_id, True), **changes)


def test_verified_approval_passes(setup):
    _, store, propose = setup
    key = propose(**FEASIBLE)
    assert store.approve(store.get(key))
    reviewed = store.get(key)
    approval.verify_write_approval(store, reviewed, account_for(store, key))


@pytest.mark.parametrize(("change", "code"), [
    ({"id": "other-account"}, "ACCOUNT_CHANGED"),
    ({"channel_id": "UC" + "b" * 22}, "ACCOUNT_CHANGED"),
    ({"channel_id": None}, "ACCOUNT_CHANGED"),
])
def test_a_different_account_is_refused(setup, change, code):
    _, store, propose = setup
    key = propose(**FEASIBLE)
    assert store.approve(store.get(key))
    with pytest.raises(ToolError) as exc:
        approval.verify_write_approval(store, store.get(key), account_for(store, key, **change))
    assert exc.value.code == code


def test_a_changed_proposal_is_refused(setup):
    _, store, propose = setup
    key = propose(**FEASIBLE)
    assert store.approve(store.get(key))
    stale = replace(store.get(key), digest="0" * 64)
    with pytest.raises(ToolError) as exc:
        approval.verify_write_approval(store, stale, account_for(store, key))
    assert exc.value.code == "INVALID_PROPOSAL"


def test_an_expired_proposal_is_refused(setup, monkeypatch):
    _, store, propose = setup
    key = propose(**FEASIBLE)
    assert store.approve(store.get(key))
    expires = store.get(key).proposal.expires_at
    monkeypatch.setattr("youtube_mcp.approval.time", lambda: expires)
    with pytest.raises(ToolError) as exc:
        approval.verify_write_approval(store, store.get(key), account_for(store, key))
    assert exc.value.code == "PROPOSAL_EXPIRED"


@pytest.mark.parametrize("prepare", ["unapproved", "infeasible", "claimed"])
def test_only_a_feasible_pending_approved_proposal_passes(setup, prepare):
    _, store, propose = setup
    key = propose(**(INFEASIBLE if prepare == "infeasible" else FEASIBLE))
    if prepare == "claimed":
        assert store.approve(store.get(key))
        assert store.claim(store.get(key))
    with pytest.raises(ToolError) as exc:
        approval.verify_write_approval(store, store.get(key), account_for(store, key))
    assert exc.value.code == "CONFIRMATION_REQUIRED"


def test_fixture_account_matches_the_proposal(setup):
    """Guard for the helper above: proposals record the fixture's own channel."""
    _, store, propose = setup
    assert store.get(propose(**FEASIBLE)).proposal.channel_id == CHANNEL
