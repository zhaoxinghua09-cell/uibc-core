"""Tests for the adapter that runs their negatives on our primitives."""

import json
from pathlib import Path

import pytest

import tools.foreign_negative_receipts as fneg

FIXTURE = Path(__file__).resolve().parent.parent / "docs" / "foreign-vectors" / "chirindo-vectors-v1.json"


@pytest.fixture(scope="module")
def res():
    return fneg.measure(FIXTURE)


def _case(res, cid):
    return [c for c in res["cases"] if c["id"] == cid][0]


def test_n1_their_bytes_are_refused_for_the_signature(res):
    c = _case(res, "N1_tampered_decision")
    assert c["provenance"].startswith("their bytes")
    assert c["verdict"]["result"] == "INVALID_SIGNATURE"
    assert c["refused_for"] == "signature"


def test_n2_malleable_signature_still_refused(res):
    c = _case(res, "N2_high_S_malleability")
    assert c["refused"] is True


def test_the_control_chain_passes_so_the_refusals_are_not_vacuous(res):
    c = _case(res, "C0_constructive_control")
    assert c["verdict"]["result"] == "VALID"
    assert c["verdict"]["stage"] == "done"


def test_n3_reports_both_signals_their_step_four_names(res):
    c = _case(res, "N3_seq_gap")
    assert c["verdict"]["result"] == "CHAIN_BREAK"
    assert c["verdict"]["at"] == 2
    assert set(c["verdict"]["reasons"]) == {"prev_hash_mismatch", "seq_not_contiguous"}


def test_n4_binding_fires_before_the_signature(res):
    c = _case(res, "N4_thumbprint_mismatch")
    assert c["verdict"]["result"] == "INVALID_KEY_BINDING"
    d = _case(res, "N4_ordering_discriminator")
    assert d["signature_valid_under_served_key"] is True
    assert d["signature_only_verifier_would_say"] == "VALID"
    assert d["binding_precedes_signature"] is True


def test_summary_keeps_provenance_apart(res):
    s = res["summary"]
    assert s["from_their_bytes"] == ["N1_tampered_decision", "N2_high_S_malleability"]
    assert "N3_seq_gap" in s["constructed"] and "N4_thumbprint_mismatch" in s["constructed"]
    assert s["all_refusals_landed"] is True
    assert "do not prove anything about their bytes" in s["limit"]


def test_tool_exits_zero_and_writes_the_reading(tmp_path):
    out = tmp_path / "neg.json"
    rc = fneg.main(["--fixture", str(FIXTURE), "--out", str(out)])
    assert rc == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["summary"]["all_refusals_landed"] is True


def test_a_chain_with_the_middle_record_dropped_is_not_valid(res):
    # The gap must not be masked by the earlier records being fine.
    own = fneg._own_chain(bytes(range(32)))
    assert fneg.verify_chain(own, lambda r: fneg.jwk_from_seed(bytes(range(32))))["result"] == "VALID"
    assert fneg.verify_chain([own[0], own[2]], lambda r: fneg.jwk_from_seed(bytes(range(32))))["result"] == "CHAIN_BREAK"
