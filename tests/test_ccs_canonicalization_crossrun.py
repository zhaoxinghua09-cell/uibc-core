"""Tests for the ccs canonicalization cross-run."""

import json
from pathlib import Path

import pytest

import tools.ccs_canonicalization_crossrun as ccs

ROOT = Path(__file__).resolve().parent.parent / "docs" / "foreign-vectors" / "ccs-canonicalization-v1"


@pytest.fixture(scope="module")
def res():
    return ccs.measure()


def test_both_cases_pass_every_assertion(res):
    s = res["summary"]
    assert s["cases"] == 2
    assert s["assertions"] == s["assertions_passed"]
    assert all(c["passed"] for c in res["cases"])


def test_their_manifest_pins_every_file_and_nothing_is_unpinned(res):
    m = res["manifest"]
    assert m["ok"] is True
    assert m["pinned"] == 16
    assert m["mismatched"] == [] and m["missing"] == []
    assert m["present_but_unpinned"] == []
    assert m["self_unpinned"] == ["manifest.json"]


def test_the_negative_zero_case_normalises_to_plain_zero(res):
    case = [c for c in res["cases"] if c["case"] == "negzero"][0]
    assert case["assertions"]["canonical_utf8_matches"] is True
    assert case["assertions"]["canonical_hex_matches"] is True


def test_a_signature_over_each_nonconformant_preimage_is_refused(res):
    for case in res["cases"]:
        assert case["assertions"]["signature_invalid_on_rejected_literal"] is True
        assert case["assertions"]["signature_invalid_on_every_confusion"] is True
        for label, row in case["confusions"].items():
            assert row["signature_invalid"] is True, label
            assert row["bytes_match"] is True, label


def test_the_negative_signature_is_valid_only_over_the_rejected_literal(res):
    case = [c for c in res["cases"] if c["case"] == "negzero"][0]
    assert case["assertions"]["negative_signature_valid_on_rejected"] is True
    assert case["assertions"]["negative_signature_invalid_on_canonical"] is True


def test_pluszero_has_no_negative_signature_and_we_do_not_invent_one(res):
    case = [c for c in res["cases"] if c["case"] == "pluszero"][0]
    assert "negative_signature_valid_on_rejected" not in case["assertions"]


def test_the_two_cases_are_not_the_same_bytes(res):
    cross = res["cross_case_controls"]
    assert cross == {"sibling_canonical_differs": True, "sibling_signature_differs": True}


def test_tool_exits_zero_and_writes_the_reading(tmp_path):
    out = tmp_path / "ccs.json"
    assert ccs.main(["--root", str(ROOT), "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["summary"]["manifest_ok"] is True


def test_their_readme_is_pinned_by_their_own_manifest():
    # Our provenance note lives in PROVENANCE.md precisely so that their README
    # stays byte-identical; the manifest proves it.
    import hashlib

    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    want = manifest["files"]["README.md"]
    assert hashlib.sha256((ROOT / "README.md").read_bytes()).hexdigest() == want
