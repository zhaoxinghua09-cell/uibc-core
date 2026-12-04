"""The frozen table is a parity target, and the harness says so in its own data."""

from __future__ import annotations

import json
import pathlib

from uibc_core.parity_table import Case, Table, check, digest_of, load, summarise

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _table(cases, digest=None, manifest="x"):
    cases = tuple(Case(i, v, tuple(sorted(r))) for i, v, r in cases)
    return Table(manifest, "test", cases, digest or digest_of(cases))


def _manifest_sha():
    from uibc_core.parity_table import _sha256, MANIFEST
    return _sha256(ROOT / MANIFEST)


def test_the_committed_table_is_self_consistent_and_bound_to_this_corpus():
    t = load(ROOT / "docs" / "PARITY-TABLE.json")
    assert t.digest == digest_of(t.cases), "rows were edited after the table was built"
    verdict, checks = check(ROOT, t, t)
    assert verdict == "ready", [c.reason for c in checks if c.verdict != "pass"]
    assert len(t.cases) == 58
    assert t.corpus_manifest_sha256 == _manifest_sha()


def test_the_table_says_it_is_a_parity_target_not_a_truth_claim():
    raw = json.loads((ROOT / "docs" / "PARITY-TABLE.json").read_text(encoding="utf-8"))
    assert "not a truth claim" in raw["about"]
    assert "if our runner is wrong" in raw["about"]


def test_a_diverging_verdict_is_named_by_case():
    want = _table([("01", "INCONCLUSIVE", []), ("02", "FAIL", ["S3"])], manifest=_manifest_sha())
    got = _table([("01", "INCONCLUSIVE", []), ("02", "PASS", [])], manifest=_manifest_sha())
    verdict, checks = check(ROOT, want, got)
    assert verdict == "blocked"
    bad = [c.name for c in checks if c.verdict == "fail"]
    assert "verdict:02" in bad


def test_the_same_verdict_with_different_reasons_is_still_a_divergence():
    want = _table([("07", "FAIL", ["S3", "S9"])], manifest=_manifest_sha())
    got = _table([("07", "FAIL", ["S3"])], manifest=_manifest_sha())
    verdict, checks = check(ROOT, want, got)
    assert verdict == "blocked"
    assert any(c.name == "reasons:07" and c.verdict == "fail" for c in checks)


def test_a_case_that_was_not_answered_is_named_not_scored():
    want = _table([("01", "INCONCLUSIVE", []), ("02", "FAIL", ["S3"])], manifest=_manifest_sha())
    got = _table([("01", "INCONCLUSIVE", [])], manifest=_manifest_sha())
    verdict, checks = check(ROOT, want, got)
    assert verdict == "blocked"
    assert any(c.name == "coverage:missing" and "02" in c.reason for c in checks)


def test_extra_cases_are_refused_rather_than_credited():
    want = _table([("01", "INCONCLUSIVE", [])], manifest=_manifest_sha())
    got = _table([("01", "INCONCLUSIVE", []), ("99", "PASS", [])], manifest=_manifest_sha())
    verdict, checks = check(ROOT, want, got)
    assert verdict == "blocked"
    assert any(c.name == "coverage:extra" and "99" in c.reason for c in checks)


def test_a_hand_edited_row_breaks_the_digest():
    want = _table([("01", "INCONCLUSIVE", [])], digest="0" * 64, manifest=_manifest_sha())
    verdict, checks = check(ROOT, want, want)
    assert verdict == "blocked"
    assert any(c.name == "table:digest" and c.verdict == "fail" for c in checks)


def test_a_table_bound_to_a_different_corpus_is_refused():
    want = _table([("01", "INCONCLUSIVE", [])], manifest="deadbeef")
    verdict, checks = check(ROOT, want, want)
    assert verdict == "blocked"
    assert any(c.name == "corpus:bound" and c.verdict == "fail" for c in checks)


def test_an_empty_table_is_unknown_not_a_vacuous_pass():
    verdict, _ = check(ROOT, _table([], manifest=_manifest_sha()), _table([], manifest=_manifest_sha()))
    assert verdict == "blocked"


def test_summary_counts_what_the_table_holds():
    t = load(ROOT / "docs" / "PARITY-TABLE.json")
    s = summarise(t)
    assert s["cases"] == 58
    assert s.get("INCONCLUSIVE", 0) > 0
