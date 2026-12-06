"""The committed snapshot must itself obey the gate, and the gate must be wired.

Round 58 wrote the rule ("a score may not sit next to an unmeasured row") and
shipped it as a tool. A tool nobody calls is not a gate - the 2026-12-01 defect
(4/4 next to url=null) survived a whole round precisely because the check was
manual. Round 59 puts the snapshot in the tree and the gate in CI, so the claim
is auditable by a stranger and a bad row fails on the contribution.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "docs" / "repro-axis-snapshot.json"
CI = ROOT / ".github" / "workflows" / "ci.yml"

sys.path.insert(0, str(ROOT / "tools"))
import repro_axis  # noqa: E402


def _doc():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_the_snapshot_is_in_the_tree():
    assert SNAPSHOT.is_file(), "the gate in CI has nothing to read without this"


def test_the_snapshot_is_a_real_measurement_not_a_placeholder():
    doc = _doc()
    assert doc["kind"] == "repro_axis"
    rows = doc["rows"]
    assert len(rows) >= 10, f"only {len(rows)} rows - this is not the 15-object ruler"
    assert all(r.get("status") for r in rows)


def test_every_measured_row_names_the_commit_it_was_measured_at():
    # A head that is not pinned cannot be re-checked: a reader has no anchor for
    # "3/4" other than a reading taken on some unknown tree.
    for r in _doc()["rows"]:
        if r.get("status") == "OK":
            assert r.get("head"), f"{r.get('name')}: OK row without a head"


def test_the_snapshot_passes_its_own_gate():
    bad = repro_axis.gate_rows(_doc()["rows"])
    assert bad == [], bad


@pytest.mark.skipif(not CI.is_file(), reason="sdist does not ship .github/workflows; repo-only guard")
def test_ci_actually_calls_the_gate():
    # Second time this class of failure bit us: the sdist ships docs/ but not
    # .github/ (2026-12-02, sdist-self-check red: FileNotFoundError on ci.yml;
    # the hooks test hit the same thing on 2026-12-01). The guard is about the
    # repository, so it is skipped - loudly named, not silently absent - when
    # the workflow file is not shipped.
    text = CI.read_text(encoding="utf-8")
    assert "tools/repro_axis.py --gate docs/repro-axis-snapshot.json" in text, \
        "the gate step was dropped from ci.yml - the rule is back to being a habit"
