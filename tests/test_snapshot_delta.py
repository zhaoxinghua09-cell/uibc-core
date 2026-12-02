"""A re-measure is only honest if the previous reading survives it.

Rounds 71, 72 and 73 each replaced docs/repro-axis-snapshot.json: fifteen after the merge,
sixteen with the promoted useorgx row, then eighteen after a search turned up two peers that had
never been on the table. Every earlier reading is kept byte for byte and the delta is computed
rather than remembered - so these tests say which change belongs to which step instead of letting
them blend into one "we improved".
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = [
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0253Z.json", "2026-12-02T02:53:28Z", 15),  # before the merge
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0743Z.json", "2026-12-02T07:43:22Z", 15),  # after the merge
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0808Z.json", "2026-12-02T08:08:15Z", 16),  # useorgx promoted
    (ROOT / "docs" / "repro-axis-snapshot-20261202T0825Z.json", "2026-12-02T08:25:25Z", 18),  # rounds 74-78, unchanged
]
NEW = ROOT / "docs" / "repro-axis-snapshot.json"
BASE = ROOT / "docs" / "repro-axis-snapshot-20261202T0825Z.json"
DELTA = ROOT / "docs" / "snapshot-delta-20261202-r79.json"

sys.path.insert(0, str(ROOT / "tools"))
import snapshot_diff as sd  # noqa: E402


def test_every_earlier_snapshot_is_kept_with_its_own_clock_and_row_count():
    for path, clock, rows in ARCHIVE:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["measured_at_utc"] == clock and len(doc["rows"]) == rows, path.name


def test_the_archive_is_in_order_and_the_current_reading_is_newest():
    clocks = [json.loads(p.read_text(encoding="utf-8"))["measured_at_utc"] for p, _, _ in ARCHIVE]
    assert clocks == sorted(clocks)
    current = json.loads(NEW.read_text(encoding="utf-8"))["measured_at_utc"]
    assert current > clocks[-1]


def test_the_current_snapshot_carries_the_two_objects_round_79_found():
    """Round 79 went back to the rows that had never had an address: scvd turned out to have one
    and is now measured; ATTEST came back from the peer search and had never been on the table."""
    new = json.loads(NEW.read_text(encoding="utf-8"))
    base = json.loads(BASE.read_text(encoding="utf-8"))
    names_new = {r["name"] for r in new["rows"]}
    names_base = {r["name"] for r in base["rows"]}
    assert names_new - names_base == {"scvd", "ATTEST(attestlayer)"}
    assert names_base - names_new == set()
    assert len(new["rows"]) == 20


def test_the_delta_on_disk_matches_a_fresh_computation():
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    fresh = sd.diff(*sd.load(BASE), *sd.load(NEW))
    assert d == fresh, "the recorded delta is not what the two snapshots produce"


def test_this_delta_is_an_addition_not_a_score_movement():
    """Round 79 added objects; it must not be reported as if a competitor changed."""
    d = json.loads(DELTA.read_text(encoding="utf-8"))
    assert sd.verdict(d) == "OBJECT_SET_CHANGED"
    assert sorted(d["only_in_new"]) == ["ATTEST(attestlayer)", "scvd"]
    assert d["only_in_old"] == []
    assert not [r for r in d["rows"] if r["state"] == "score_changed"]


def test_the_promoted_useorgx_row_keeps_its_round_69_number():
    rows = {r["name"]: r for r in json.loads(NEW.read_text(encoding="utf-8"))["rows"]}
    assert rows["useorgx"]["score"] == 1
    assert rows["useorgx"]["ci"] == 5 and rows["useorgx"]["corpus"] == 0
    assert rows["useorgx"]["entry"] == [] and rows["useorgx"]["sums"] == []


def test_the_two_rows_round_79_added_carry_their_own_numbers():
    rows = {r["name"]: r for r in json.loads(NEW.read_text(encoding="utf-8"))["rows"]}
    scvd = rows["scvd"]
    assert scvd["score"] == 3 and (scvd["files"], scvd["ci"], scvd["corpus"]) == (5043, 15, 1)
    at = rows["ATTEST(attestlayer)"]
    assert at["score"] == 2 and (at["files"], at["ci"], at["corpus"]) == (266, 3, 0)


def test_the_two_new_rows_carry_the_numbers_measured_in_round_73():
    rows = {r["name"]: r for r in json.loads(NEW.read_text(encoding="utf-8"))["rows"]}
    vaara = rows["vaara"]
    assert vaara["score"] == 4
    assert (vaara["files"], vaara["ci"], vaara["corpus"]) == (2435, 16, 33)
    assert vaara["entry"] == ["Makefile"] and vaara["sums"] == [
        "MANIFEST.in", "conformance/sep2828/MANIFEST.json", "tests/adversarial/MANIFEST.sha256"]
    awr = rows["useorgx/agent-work-receipt"]
    assert awr["score"] == 2 and (awr["files"], awr["ci"], awr["corpus"]) == (59, 3, 12)
    assert awr["entry"] == [] and awr["sums"] == []
