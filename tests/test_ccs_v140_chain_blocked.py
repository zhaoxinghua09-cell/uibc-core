"""The chain-blocked reading is an experiment, so it has to keep its own receipts.

Two things are asserted here and both are checked: the run reproduces byte for
byte, and the corpus really ships no private key. If someone later adds a private
key to the fixtures, the count moves and the claim in the page becomes false -
the test below is what would notice.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import ccs_v140_chain_blocked as blocked  # noqa: E402

DOC = ROOT / "docs" / "ccs-v140-chain-blocked.json"
MD = ROOT / "docs" / "CCS-V140-CHAIN-BLOCKED.md"


def _doc():
    return json.loads(DOC.read_text(encoding="utf-8"))


def test_the_experiment_reproduces_byte_for_byte():
    assert blocked.build() == _doc()
    assert blocked.render_md(_doc()) == MD.read_text(encoding="utf-8")


def test_every_chain_case_is_measured():
    doc = _doc()
    assert doc["cases_with_a_chain_json"] == 6
    assert len(doc["cases"]) == doc["cases_with_a_chain_json"]
    assert {r["case"].split("/")[-1] for r in doc["cases"]} == {
        "10a-sequence-gap", "10b-prev-hash-mismatch", "10c-trace-id-mismatch",
        "10d-empty-chain", "10e-prev-hash-unanchored", "12a-nonce-replay"}


def test_no_chain_case_is_claimed_repairable_by_an_outsider():
    doc = _doc()
    assert doc["cases_blocked_to_outsiders"] == doc["cases_with_a_chain_json"]
    for row in doc["cases"]:
        assert row["outsider_can_repair_and_reverify"] is False, row["case"]
        assert row["why_not"]


def test_each_blocked_case_names_the_coupling_that_broke():
    """A blocked verdict has to point at evidence, not at a sentence."""
    doc = _doc()
    for row in doc["cases"]:
        one = row["resign_one"]
        all_ = row["resign_all"]
        evidence = (
            any(v == "RECEIPT_KEY_NOT_BOUND" for v in one["untouched_verdicts"].values())
            or any("prev digest" in v or "predecessor" in v for v in all_["chain_violations"])
        )
        assert evidence, row["case"]


def test_the_corpus_ships_no_private_key():
    doc = _doc()
    assert doc["private_key_scan"]["private_key_files"] == []
    assert doc["private_key_scan"]["files_searched"] > 400


def test_signing_both_ways_is_ours_and_the_limit_says_so():
    doc = _doc()
    assert "no third party has run it yet" in doc["limit"]
    assert "one key file for the whole chain" in doc["claim"]


def test_the_page_carries_the_composition_argument():
    doc = _doc()
    assert "isolates the key-binding coupling" in doc["how_the_two_attempts_compose"]
    assert "isolates the digest pinning" in doc["how_the_two_attempts_compose"]
    assert "Neither attempt is a full repair" in doc["how_the_two_attempts_compose"]
