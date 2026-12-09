"""A registered object has to be measured in the same pass as the others, or not called measured.

Round 69 scored useorgx alone and said the number was not comparable. Round 72 put it in the
registry, which means the snapshot must carry it - measured with everyone else, at one moment.
These tests hold that: the row exists, it was produced by the same ruler and rule, and the
candidate file that used to hold it is archived rather than left lying around as a second truth.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "docs" / "repro-axis-snapshot.json"
REGISTRY = ROOT / "docs" / "axis-registry.json"
CANDIDATE = ROOT / "docs" / "candidate-score-useorgx.json"
CANDIDATE_ARCHIVE = ROOT / "docs" / "archive" / "candidate-score-useorgx-20261202.json"

sys.path.insert(0, str(ROOT / "tools"))
import repro_axis as ra  # noqa: E402
import axis_registry as reg  # noqa: E402


def test_useorgx_is_on_record_with_an_address():
    d = json.loads(REGISTRY.read_text(encoding="utf-8"))
    obj = {o["name"]: o for o in d["objects"]}["useorgx"]
    assert obj["status"] == "measured"
    assert obj["url"].startswith("https://github.com/useorgx/")
    assert "promoted" in obj, "a registered candidate must say which round registered it"


def test_useorgx_is_in_the_snapshot_it_is_now_measured_in():
    rows = {r["name"]: r for r in json.loads(SNAPSHOT.read_text(encoding="utf-8"))["rows"]}
    assert "useorgx" in rows
    assert rows["useorgx"]["score"] == 1, "round 69 measured 1/4; a different number here needs an explanation"
    assert rows["useorgx"]["status"] == "OK"


def test_the_snapshot_and_registry_agree():
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["rows"]
    objs = json.loads(REGISTRY.read_text(encoding="utf-8"))["objects"]
    cov = reg.coverage(snap, objs)
    assert cov["missing"] == [] and cov["unregistered"] == [] and cov["url_missing"] == []
    assert cov["duplicates"] == []


def test_no_candidate_file_can_be_a_second_source_of_truth():
    assert not CANDIDATE.exists(), "the candidate file must be archived once its object is registered"
    assert CANDIDATE_ARCHIVE.exists(), "the archived candidate file must still be readable"
    archived = json.loads(CANDIDATE_ARCHIVE.read_text(encoding="utf-8"))
    assert archived["tool"]["sha256"] == ra.tool_digest(str(ROOT / "docs" / "rulers" / "repro_axis-aac8881bf120.py"))
