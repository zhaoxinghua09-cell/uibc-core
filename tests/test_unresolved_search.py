"""Every unresolved row must have a search record, or it is a name nobody looked for.

The registry (docs/axis-registry.json) carries rows with status "unresolved". Round 68
found that five of them had never been searched for - they were carried forward each
round because they were already there. This test makes the search record a condition of
the row: no record, no unresolved row.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "docs" / "axis-registry.json"
SEARCH = ROOT / "docs" / "unresolved-search-20261202.json"


def _unresolved_names():
    d = json.loads(REGISTRY.read_text(encoding="utf-8"))
    return sorted(r.get("name") or r.get("slug") for r in d["objects"] if r.get("status") == "unresolved")


def _records():
    d = json.loads(SEARCH.read_text(encoding="utf-8"))
    return {r["name"]: r for r in d["rows"]}, d


def test_every_unresolved_row_has_been_searched():
    names = _unresolved_names()
    assert names, "no unresolved rows - then this file is stale and should say so"
    records, _ = _records()
    missing = [n for n in names if n not in records]
    assert not missing, f"unresolved rows never searched: {missing}"


def test_each_record_says_how_it_ended():
    _, d = _records()
    allowed = set(d["verdicts_allowed"])
    for name, r in _records()[0].items():
        assert r["verdict"] in allowed, f"{name}: {r['verdict']}"
        assert r["query"], f"{name}: no query recorded, so the search cannot be repeated"
        assert r["note"], f"{name}: no reason given"
        if r["verdict"] == "repo_found":
            assert r["found"], f"{name}: claims a repo but names none"


def test_the_null_result_is_not_dressed_up_as_proof():
    _, d = _records()
    assert "not a proof" in d["limit"], "a search record that reads like an existence proof is the falsifiable kind of claim"
