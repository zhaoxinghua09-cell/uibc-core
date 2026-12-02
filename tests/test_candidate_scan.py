"""The registry scan has to account for every hit, and the queue has to age out.

Two failures this is written against, both of which happened before this existed:

- the competitor search had only ever read GitHub repositories, so a package published
  elsewhere (or under an unstarred repo) could be in the exact same space and never appear;
- a search returns N results, some get quoted, the rest get dropped, and the report reads as
  if the field had been surveyed.

The second one is what the disposition rules and the queue are for: a hit is either quoted
with an address, dismissed with a reason, or listed as found-and-not-measured with a date.
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import candidate_scan as cs  # noqa: E402

SCAN = ROOT / "docs" / "candidate-scan-20261202.json"
QUEUE = ROOT / "docs" / "candidate-queue.json"


def _scan():
    return json.loads(SCAN.read_text(encoding="utf-8"))


def test_the_committed_scan_accounts_for_every_hit_it_returned():
    problems = cs.check(SCAN)
    assert problems == [], problems


def test_the_queue_holds_exactly_the_objects_the_scan_kept():
    assert cs.check_queue(QUEUE, SCAN) == []
    kept = {r["address"] for r in _scan()["candidates"] if r["verdict"] == "in_space"}
    queued = {e["address"] for e in json.loads(QUEUE.read_text(encoding="utf-8"))["entries"]}
    assert kept == queued


def test_a_hit_with_no_verdict_is_refused():
    d = copy.deepcopy(_scan())
    d["candidates"][0]["verdict"] = "unreviewed"
    d["counts"]["unreviewed"] = 1
    tmp = SCAN.parent / "_tmp_scan_unreviewed.json"
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    try:
        assert cs.check(tmp), "an unreviewed hit has to fail the check"
    finally:
        tmp.unlink()


def test_a_readable_registry_marked_unreadable_without_a_reason_is_refused():
    d = copy.deepcopy(_scan())
    for q in d["queries"]:
        if q["registry"] == "pypi":
            q["note"] = ""
            q["readable"] = False
    tmp = SCAN.parent / "_tmp_scan_pypi.json"
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    try:
        assert cs.check(tmp), "an unreadable registry with no reason has to fail"
    finally:
        tmp.unlink()


def test_an_entry_left_pending_past_the_limit_is_refused():
    q = json.loads(QUEUE.read_text(encoding="utf-8"))
    q = copy.deepcopy(q)
    q["entries"][0]["first_seen"] = "2026-01-01"
    q["entries"][0]["status"] = "pending"
    tmp = QUEUE.parent / "_tmp_queue_old.json"
    tmp.write_text(json.dumps(q, ensure_ascii=False), encoding="utf-8")
    try:
        assert cs.check_queue(tmp, SCAN), "a pending entry older than ttl_days has to fail"
    finally:
        tmp.unlink()
