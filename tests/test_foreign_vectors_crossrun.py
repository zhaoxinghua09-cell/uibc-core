import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import foreign_vectors_crossrun as fx  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VECTORS = ROOT / "docs" / "foreign-vectors" / "chirindo-vectors-v1.json"


def test_both_python_legs_match_every_comparable_foreign_vector():
    res = fx.measure(VECTORS)
    assert res["comparable"] == 10, res["comparable"]
    assert res["per_leg"]["uibc_core"] == "10/10", res["per_leg"]
    assert res["per_leg"]["iverify"] == "10/10", res["per_leg"]


def test_the_one_js_mismatch_is_the_recorded_2_to_the_53_gate():
    res = fx.measure(VECTORS)
    assert res["summary"]["unrecorded_mismatch"] == [], res["summary"]
    assert set(res["summary"]["known_divergence"]) == {"V3_numbers_es6"}


def test_the_must_refuse_vectors_are_not_scored_as_bytes():
    res = fx.measure(VECTORS)
    assert set(res["no_expected_hash"]) == {"V8_unsafe_integer_REJECT", "V9_duplicate_keys_REJECT"}
    rows = {r["id"]: r for r in res["rows"]}
    assert rows["V8_unsafe_integer_REJECT"]["comparable"] is False


def test_iverify_number_form_on_the_two_edges_the_vector_file_exercises():
    from independent_verifier.iverify import canon_bytes

    assert canon_bytes([1e-6]) == b"[0.000001]"
    assert canon_bytes([1e-7]) == b"[1e-7]"
    assert canon_bytes([1e21]) == b"[1e+21]"
    assert canon_bytes([9007199254740992]) == b"[9007199254740992]"


def test_the_exactness_gate_still_refuses_what_no_double_can_hold():
    import pytest

    from independent_verifier.iverify import canon_bytes

    with pytest.raises(ValueError):
        canon_bytes([2 ** 53 + 1])


def test_strict_parse_vectors_are_refused_by_the_strict_ingest_layer():
    res = fx.measure(VECTORS)
    rows = {r["id"]: r for r in res["strict_parse"]}
    assert set(rows) == {"SP1_unsafe_integer_REJECT", "SP2_duplicate_member_REJECT"}
    assert res["summary"]["strict_parse_both_reject"] == list(rows)
    assert res["summary"]["strict_parse_not_both_reject"] == []
    assert all(r["ours"]["strict_ingest"]["verdict"] == "rejected" for r in rows.values())


def test_the_unsafe_integer_is_refused_for_shape_not_for_the_integer():
    """SP1 is a bare number; our strict ingest is object-shaped.

    So it refuses - but with `payload is not a JSON object`, not with a range
    verdict - and the parse layer on its own accepts the literal. Recorded, not
    papered over.
    """
    res = fx.measure(VECTORS)
    sp1 = [r for r in res["strict_parse"] if r["id"] == "SP1_unsafe_integer_REJECT"][0]
    assert sp1["ours"]["strict_ingest"]["code"] == "payload-not-canonical"
    assert "not a JSON object" in sp1["ours"]["strict_ingest"]["detail"]
    assert sp1["ours"]["parse_only"]["verdict"] == "accepted"


def test_the_reason_words_differ_and_that_is_written_down():
    res = fx.measure(VECTORS)
    sp2 = [r for r in res["strict_parse"] if r["id"] == "SP2_duplicate_member_REJECT"][0]
    assert sp2["verdict_parity"] is True
    assert "duplicate member" in sp2["ours"]["strict_ingest"]["detail"]
    assert sp2["ours"]["strict_ingest"]["code"] == "payload-not-ijson"
    assert res["summary"]["reason_vocabulary_same"] == []


def test_key_binding_thumbprint_matches_theirs():
    res = fx.measure(VECTORS)
    assert res["key_binding"]["present"] is True
    assert res["key_binding"]["match"] is True
    assert res["key_binding"]["ours"] == res["key_binding"]["theirs"]


def test_their_entry_hashes_come_out_equal_under_our_canonicaliser():
    res = fx.measure(VECTORS)
    chain = res["receipt_chain"]
    assert chain["present"] is True
    assert len(chain["rows"]) == 3
    assert all(r["entry_hash_match"] for r in chain["rows"])
    assert all(r["prev_link_ok"] for r in chain["rows"])
    assert chain["checkpoint_head_matches_last"] is True
    assert res["summary"]["receipt_chain_all_match"] is True


def test_our_verifier_refuses_the_malleable_signature():
    res = fx.measure(VECTORS)
    n2 = [r for r in res["negative"] if r["id"] == "N2_high_S_malleability"][0]
    assert n2["run"] is True
    assert n2["refused"] is True
    assert res["summary"]["negative_refused"] == ["N2_high_S_malleability"]


def test_the_three_negatives_that_need_a_real_key_are_not_counted_as_run():
    res = fx.measure(VECTORS)
    assert res["summary"]["negative_not_run"] == [
        "N1_tampered_decision", "N3_seq_gap", "N4_thumbprint_mismatch"]


def test_the_tool_exits_green_while_every_mismatch_is_written_down(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "foreign_vectors_crossrun.py"),
                        "--vectors", str(VECTORS), "--out", str(tmp_path / "fx.json")],
                       capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "known divergence" in r.stdout
