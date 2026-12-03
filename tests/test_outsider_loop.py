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
    assert probe["accepted"] is True          # the hole is real; we measure it, we do not hide it
    assert "not proof that a command executed" in probe["meaning"]
    assert "The hole we measured instead of asserting" in MD.read_text(encoding="utf-8")


def test_the_page_says_this_is_not_a_stranger():
    text = MD.read_text(encoding="utf-8")
    assert "not a stranger's run" in _doc()["what_this_is"]
    assert "editing one string" in text


def test_the_reading_carries_no_wall_clock():
    payload = DOC.read_text(encoding="utf-8")
    assert "run_at_utc" not in payload
    assert "2026-" not in payload and "2025-" not in payload
