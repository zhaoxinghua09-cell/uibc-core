"""Tests for the agent-receipts cross-run."""

import json
from pathlib import Path

import pytest

import tools.agent_receipts_crossrun as arx

VENDOR = Path(__file__).resolve().parent.parent / "docs" / "foreign-vectors" / "agent-receipts-v0.1"


@pytest.fixture(scope="module")
def res():
    return arx.measure()


def _row(res, name):
    return [r for r in res["vectors"] if r["vector"] == name][0]


def test_every_case_matches_their_sidecar(res):
    s = res["summary"]
    assert s["cases"] == 8
    assert s["payload_hash_match"] == 8
    assert s["signature_verdict_match"] == 8
    assert s["errors_match"] == 8


def test_the_seven_positives_verify_and_the_two_negatives_are_refused(res):
    s = res["summary"]
    assert s["positives_all_verify"] is True
    assert s["negatives_all_refused"] is True
    assert s["negative_vectors"] == ["07-invalid-signature.json", "08-broken-chain.json"]


def test_a_broken_parent_is_reported_as_a_chain_break(res):
    row = _row(res, "08-broken-chain.json")
    assert row["our_errors"] == ["E_CHAIN_BROKEN"]
    assert row["errors_match"] is True


def test_a_corrupted_signature_is_reported_as_a_signature_error(res):
    row = _row(res, "07-invalid-signature.json")
    assert row["our_errors"] == ["E_SIG_INVALID"]
    assert row["signatures_valid"] == [False]


def test_multi_record_vectors_say_which_record_the_sidecar_spoke_for(res):
    assert res["summary"]["multi_record_vectors"] == {
        "02-with-chain.json": 3, "08-broken-chain.json": 3}
    row = _row(res, "02-with-chain.json")
    assert row["records"] == 3
    assert len(row["payload_hash_matched_records"]) == 1


def test_their_key_order_diverges_from_their_own_prose(res):
    p = res["key_order_probe"]
    assert p["agree"] is False
    assert p["ref_impl_still_sorts_by_ord"] is True
    assert p["corpus_has_a_vector_for_it"] is False
    assert res["summary"]["their_house_divergence"] is True


def test_their_runner_never_reads_the_sidecar_hash(res):
    assert res["summary"]["their_runner_reads_sidecar_hash"] is False


def test_tool_exits_zero_when_all_sidecars_agree(tmp_path):
    out = tmp_path / "ar.json"
    assert arx.main(["--vectors", str(VENDOR / "test-vectors"), "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["summary"]["errors_match"] == 8


TARBALL_SHA256 = {
    "test-vectors/01-minimal.json": "7f83d018e98691ea044c843dc4db2796094a17b1677f6881f3ddf2796427abec",
    "test-vectors/test-key.json": "8e061fa09598bcd065ccf3edd393823b41f64d1040fac4463ba0c421161050a3",
    "canonical.md": "c7bddbe77bd3df5b82ac646bce8ac51fd4dfe9cdd0883b4f86f494d44d9c4c05",
    "signing.md": "60cce1b72a43516ca463a8a7b8cf72b25b605690ca3aec01f47eed8727113ef6",
    "reference_impl.py": "ec21f5ded86ca5394bc33fbed00b8058a55f906e7258ecd3d1fb41f476ece8a7",
}


def test_vendored_files_are_byte_identical_to_the_published_package():
    # The provenance README says "content unchanged"; these hashes were taken from
    # the npm tarball (257741dce0c4...a2ce1), so the claim is checkable here.
    import hashlib

    for rel, want in TARBALL_SHA256.items():
        got = hashlib.sha256((VENDOR / rel).read_bytes()).hexdigest()
        assert got == want, rel
