"""The bundle's output has to be something the slot accepts - proved, not asserted."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import outsider_loop as loop  # noqa: E402

DOC = ROOT / "docs" / "outsider-loop.json"
MD = ROOT / "docs" / "OUTSIDER-LOOP.md"


def _doc():
    return json.loads(DOC.read_text(encoding="utf-8"))


def test_the_loop_reproduces_byte_for_byte():
    assert loop.build() == _doc()
    assert loop.render_md(_doc()) == MD.read_text(encoding="utf-8")


def test_the_loop_is_closed():
    assert _doc()["loop_closed"] is True


def test_the_bundles_own_receipt_is_accepted_by_the_slot():
    for verdict in _doc()["slot_verdicts"]:
        assert verdict["accepted"] is True
        assert verdict["status"] == "accepted_self_declared"
        assert verdict["verified_by_us"] is False


def test_both_cases_come_out_as_the_invite_promises():
    runs = {r["case"]: r for r in _doc()["runs"]}
    assert runs["01-allow"]["verdict"] == "valid"
    assert runs["04-tampered"]["verdict"] == "invalid"
    assert all(r["agrees_with_expected"] for r in runs.values())


def test_our_own_relabelled_dry_run_is_refused():
    assert _doc()["our_own_dry_run"]["accepted"] is False
    assert "does not name who ran it" in _doc()["our_own_dry_run"]["why"]


def test_an_unnamed_run_is_refused():
    assert _doc()["unnamed_run"]["accepted"] is False


def test_the_fabrication_probe_is_recorded_honestly():
    probe = _doc()["fabrication_probe"]
    assert probe["accepted"] is False
    assert "was never issued" in probe["why"]
    assert "not proof that a command executed" in probe["meaning"]
    assert "The hole we measured instead of asserting" in MD.read_text(encoding="utf-8")


def test_a_challenge_nobody_issued_is_refused():
    probe = _doc()["unissued_challenge_probe"]
    assert probe["accepted"] is False
    assert "never issued" in probe["why"]
    assert _doc()["challenge_ledger"]["unissued_challenge_refused"] is True


def test_a_receipt_dated_before_its_challenge_is_refused():
    probe = _doc()["backdating_probe"]
    assert probe["accepted"] is False
    assert "before challenge" in probe["why"]


def test_a_run_counts_only_when_a_pull_request_brackets_it():
    probe = _doc()["bracket_probe"]
    assert probe["bracketed"] is True
    assert probe["counted_as_independent"] is True
    assert probe["unbracketed"] is False


def test_a_receipt_that_claims_a_run_after_it_landed_is_refused():
    probe = _doc()["arrival_probe"]
    assert probe["accepted"] is False
    assert "after it landed" in probe["why"]


def test_two_invitations_are_two_runs():
    probe = _doc()["invitation_probe"]
    assert probe["invite_accepted"] is True
    assert probe["invite_challenge_file"] == "CHALLENGE-invite-1.json"
    assert probe["both_counted"] == 2
    assert _doc()["invitation_replay"]["receipts_accepted"] == 1
    assert "already spent" in _doc()["invitation_replay"]["refused"][0]


def test_the_ledger_says_what_this_run_spent():
    ledger = _doc()["challenge_ledger"]
    assert ledger["issued"] == 2
    assert ledger["spent_by_this_run"] == ["bundle"]
    assert ledger["two_challenges_two_runs"] is True


def test_a_fabricator_who_reads_the_bundle_is_still_accepted():
    # the boundary that remains after the challenge: it is public, so reading it is enough
    chal = _doc()["challenge_probe"]
    assert chal["accepted"] is True
    assert "boundary that remains" in chal["meaning"]
    assert "boundary that remains" in MD.read_text(encoding="utf-8")


def test_a_second_copy_of_a_counted_receipt_is_refused():
    replay = _doc()["replay_probe"]
    assert replay["receipts_accepted"] == 1
    assert "already spent" in replay["refused"][0]


def test_the_page_says_this_is_not_a_stranger():
    text = MD.read_text(encoding="utf-8")
    assert "not a stranger's run" in _doc()["what_this_is"]
    assert "editing one string" in text


def test_the_reading_carries_no_wall_clock():
    payload = DOC.read_text(encoding="utf-8")
    assert "run_at_utc" not in payload
    assert "2026-" not in payload and "2025-" not in payload
