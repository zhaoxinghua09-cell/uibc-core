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


def test_the_tool_exits_green_while_the_mismatch_is_written_down(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "foreign_vectors_crossrun.py"),
                        "--vectors", str(VECTORS), "--out", str(tmp_path / "fx.json")],
                       capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "known divergence" in r.stdout
