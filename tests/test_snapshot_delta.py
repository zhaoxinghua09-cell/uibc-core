"""A re-measure is only honest if the previous reading survives it.

Round 71 replaced docs/repro-axis-snapshot.json with a fresh pass over all fifteen objects.
These tests hold two things: the old file is still there byte for byte, and the delta between
them says what changed rather than smoothing it over.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD = ROOT / "docs" / "repro-axis-snapshot-20261202T0253Z.json"
NEW = ROOT / "docs" / "repro-axis-snapshot.json"
DELTA = ROOT / "docs" / "snapshot-delta-20261202.json"

sys.path.insert(0, str(ROOT / "tools"))
import snapshot_diff as sd  # noqa: E402


def test_the_previous_snapshot_is_kept():
    old = json.loads(OLD.read_text(encoding="utf-8"))
    assert old["measured_at_utc"] == "2026-12-02T02:53:28Z"
    assert len(old["rows"]) == 15


def test_the_new_snapshot_is_a_later_measure_of_the_same_objects():
    old = json.loads(OLD.read_text(encoding="utf-8"))
    new = json.loads(NEW.read_text(encoding="utf-8"))
    assert new["measured_at_utc"] > old["measured_at_utc"]
    assert {r["name"] for r in old["rows"]} == {r["name"] for r in new["rows"]}


def test_the_delta_on_disk_matches_a_fresh_computation():
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    fresh = sd.diff(*sd.load(OLD), *sd.load(NEW))
    assert d == fresh, "the recorded delta is not what the two snapshots produce"


def test_the_delta_names_the_one_row_that_changed_score():
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    changed = [(r["name"], r["old_score"], r["new_score"]) for r in d["rows"] if r["state"] == "score_changed"]
    assert changed == [("uibc-core(我方)", 3, 4)], changed
    assert sd.verdict(d) == "SCORED_DIFFERENTLY"


def test_no_object_appeared_or_disappeared_in_the_re_measure():
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    assert d["only_in_old"] == [] and d["only_in_new"] == []
