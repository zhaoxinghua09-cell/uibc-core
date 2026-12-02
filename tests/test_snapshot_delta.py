"""A re-measure is only honest if the previous reading survives it.

Rounds 71 and 72 each replaced docs/repro-axis-snapshot.json: first with a fresh fifteen, then
with a sixteen that includes the promoted useorgx row. Both earlier readings are kept byte for
byte, and the delta is computed rather than remembered - so these tests say which change
belongs to which step instead of letting the two blend into one "we improved".
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIRST = ROOT / "docs" / "repro-axis-snapshot-20261202T0253Z.json"   # 02:53:28Z, 15 rows, before the merge
SECOND = ROOT / "docs" / "repro-axis-snapshot-20261202T0743Z.json"  # 07:43:22Z, 15 rows, after the merge
NEW = ROOT / "docs" / "repro-axis-snapshot.json"                    # 08:08:15Z, 16 rows, useorgx promoted
DELTA = ROOT / "docs" / "snapshot-delta-20261202.json"

sys.path.insert(0, str(ROOT / "tools"))
import snapshot_diff as sd  # noqa: E402


def test_both_earlier_snapshots_are_kept():
    first = json.loads(FIRST.read_text(encoding="utf-8"))
    second = json.loads(SECOND.read_text(encoding="utf-8"))
    assert first["measured_at_utc"] == "2026-12-02T02:53:28Z" and len(first["rows"]) == 15
    assert second["measured_at_utc"] == "2026-12-02T07:43:22Z" and len(second["rows"]) == 15


def test_the_current_snapshot_is_later_and_carries_the_promoted_object():
    new = json.loads(NEW.read_text(encoding="utf-8"))
    second = json.loads(SECOND.read_text(encoding="utf-8"))
    assert new["measured_at_utc"] > second["measured_at_utc"]
    names_new = {r["name"] for r in new["rows"]}
    names_second = {r["name"] for r in second["rows"]}
    assert names_new - names_second == {"useorgx"}
    assert names_second - names_new == set()


def test_the_delta_on_disk_matches_a_fresh_computation():
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    fresh = sd.diff(*sd.load(SECOND), *sd.load(NEW))
    assert d == fresh, "the recorded delta is not what the two snapshots produce"


def test_this_delta_is_an_addition_not_a_score_movement():
    """Round 72 added an object; it must not be reported as if a competitor changed."""
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    assert sd.verdict(d) == "OBJECT_SET_CHANGED"
    assert d["only_in_new"] == ["useorgx"] and d["only_in_old"] == []
    assert not [r for r in d["rows"] if r["state"] == "score_changed"]


def test_the_useorgx_row_carries_the_round_69_number():
    rows = {r["name"]: r for r in json.loads(NEW.read_text(encoding="utf-8"))["rows"]}
    assert rows["useorgx"]["score"] == 1
    assert rows["useorgx"]["ci"] == 5 and rows["useorgx"]["corpus"] == 0
    assert rows["useorgx"]["entry"] == [] and rows["useorgx"]["sums"] == []
