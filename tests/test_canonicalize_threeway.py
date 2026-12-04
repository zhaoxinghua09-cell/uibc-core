import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import canonicalize_threeway as t3  # noqa: E402


def test_nine_vectors_agree_and_the_tenth_is_the_recorded_one():
    res = t3.measure()
    wrote = [r["id"] for r in res["canonicalization"] if "UNAVAILABLE" in r["hashes"].values()]
    assert not wrote, "a leg could not run: %s" % wrote
    assert res["summary"]["unrecorded_disagreement"] == [], res["summary"]
    assert res["summary"]["agree"] == 9


def test_the_one_recorded_divergence_is_about_1e21_not_about_bytes():
    res = t3.measure()
    disagree = [r["id"] for r in res["canonicalization"] if not r["agree"]]
    assert disagree == ["C3_numbers_es6"]
    assert set(res["summary"]["known_divergence"]) == {"C3_numbers_es6"}
    row = [r for r in res["canonicalization"] if r["id"] == "C3_numbers_es6"][0]
    # The two Python legs must at least agree with each other on that vector.
    assert row["hashes"]["uibc_core"] == row["hashes"]["iverify"]


def test_the_two_python_legs_agree_on_small_exponent_form():
    """`1e-07` is Python's spelling; ECMAScript writes `1e-7`."""
    from independent_verifier import iverify
    from uibc_core.canonical import canonicalize

    obj = json.loads('{"b":1e-7}')
    assert canonicalize(obj) == iverify.canon_bytes(obj)
    assert b"1e-7" in canonicalize(obj) and b"1e-07" not in canonicalize(obj)


def test_rejections_are_recorded_with_a_reason_rather_than_smoothed_over():
    res = t3.measure()
    notes = res["rejection_notes"]
    assert set(notes) == {"R1_unsafe_integer", "R2_duplicate_member"}
    assert "2**53" in notes["R1_unsafe_integer"]


def test_the_js_leg_runs_the_js_verifier_s_own_function(tmpdir=None):
    res = t3.measure()
    src = (ROOT / "tools" / "verify-js" / "verify.mjs").read_bytes().decode("utf-8")
    import hashlib
    import re
    m = re.search(r"^function jcs\(value\) \{[\s\S]*?^\}", src, re.M)
    assert m, "the JS verifier no longer has a top-level function jcs"
    assert hashlib.sha256(m[0].encode("utf-8")).hexdigest() == res["js_source_sha256"]


def test_the_tool_exits_green_only_while_every_disagreement_is_written_down(tmp_path):
    out = tmp_path / "threeway.json"
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "canonicalize_threeway.py"),
                        "--out", str(out)],
                       capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "known divergence" in r.stdout
