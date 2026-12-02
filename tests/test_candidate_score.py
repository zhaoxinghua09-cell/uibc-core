"""Keep the candidate score comparable: same rule, same ruler, no silent re-scoring.

Round 68 found useorgx while searching the unresolved rows and refused to score it. This
file holds that score's conditions rather than its number, so the number cannot be
quietly produced by a different version of the tool or under a different rule.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "candidate-score-useorgx.json"
FROZEN = ROOT / "docs" / "axis-rule-v1.json"

sys.path.insert(0, str(ROOT / "tools"))
import repro_axis as ra  # noqa: E402


def _doc():
    return json.loads(DOC.read_text(encoding="utf-8"))


def test_the_candidate_is_scored_under_the_frozen_rule():
    d = _doc()
    assert d["rule"] == json.loads(FROZEN.read_text(encoding="utf-8"))["scoring"], (
        "a candidate scored under other patterns is not comparable with the fifteen"
    )


def test_the_candidate_names_its_ruler():
    d = _doc()
    assert d["tool"]["sha256"] == ra.tool_digest(), "this score was taken with another version of repro_axis"


def test_every_row_is_a_number_or_explicitly_not_measured():
    d = _doc()
    assert len(d["rows"]) == 2
    for r in d["rows"]:
        assert r["name"].startswith("useorgx/")
        if r.get("status") == "OK":
            assert isinstance(r["score"], int) and 0 <= r["score"] <= 4
        else:
            assert r.get("score") is None, f"{r['name']}: an unmeasured row must not carry a number"


def test_the_score_says_what_it_is_not():
    """A 1/4 for a JavaScript plugin is a statement about four filename patterns."""
    d = _doc()
    assert "not in docs/repro-axis-snapshot.json" in d["scope"]
    assert "filename-level" in d["limit"]


SELF = ROOT / "docs" / "self-remeasure-20261202.json"


def test_our_own_re_measure_is_labelled_as_ours():
    """Round 70: PR #634 was merged, so main was re-measured - by us, outside the snapshot."""
    if not SELF.exists():
        return
    d = json.loads(SELF.read_text(encoding="utf-8"))
    assert d["tool"]["sha256"] == ra.tool_digest(), "re-measured with another version of the ruler"
    assert d["rule"] == json.loads(FROZEN.read_text(encoding="utf-8"))["scoring"]
    assert "outside the snapshot" in d["scope"]
    row = d["rows"][0]
    assert row["name"].startswith("uibc-core(main"), row["name"]


def test_the_entry_point_that_earns_the_fourth_point_is_named():
    """If the re-measure says 4, the row must show which root entry file earned it."""
    if not SELF.exists():
        return
    row = json.loads(SELF.read_text(encoding="utf-8"))["rows"][0]
    if row.get("score") == 4:
        assert any(n in ("repro.sh", "reproduce.py") for n in row["entry"]), (
            "a 4 without a root entry point means the reading is not what it claims"
        )
