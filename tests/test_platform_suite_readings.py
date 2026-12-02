"""The macOS row must not go back to "not run" while nobody checks it.

docs/CROSS-PLATFORM.md said `macOS | 未跑` for two weeks. On 2026-12-02 the test-macos job
finished and the suite ran there, so the row became wrong - and nothing would have noticed,
because no test read that row. This pins the reading (numbers, head, job id) rather than the
document's prose.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
READINGS = ROOT / "docs" / "platform-suite-readings.json"


def _doc():
    return json.loads(READINGS.read_text(encoding="utf-8"))


def test_every_platform_that_ran_is_a_row_and_macos_is_one_of_them():
    d = _doc()
    platforms = {r["platform"] for r in d["rows"]}
    assert platforms == {"linux", "macos"}, (
        "the set of platforms that ran the full suite changed: %r" % (platforms,))


def test_each_row_carries_its_numbers_and_the_job_they_came_from():
    d = _doc()
    for r in d["rows"]:
        assert isinstance(r["passed"], int) and r["passed"] > 0
        assert isinstance(r["skipped"], int) and r["skipped"] >= 0
        assert isinstance(r["subtests"], int)
        assert r["job_ids"], "%s: no job id, so the number cannot be traced" % r["platform"]
        assert all(isinstance(v, int) for v in r["job_ids"].values())
        assert set(r["job_ids"]) == set(r["python"])


def test_the_delta_between_platforms_is_what_the_rows_say():
    d = _doc()
    rows = {r["platform"]: r for r in d["rows"]}
    linux, macos = rows["linux"], rows["macos"]
    assert d["delta"]["passed"] == macos["passed"] - linux["passed"]
    assert d["delta"]["skipped"] == macos["skipped"] - linux["skipped"]
    assert macos["passed"] + macos["skipped"] == linux["passed"] + linux["skipped"], (
        "one platform collected a different number of tests - that is a discovery change, "
        "not a platform difference, and this file would be describing the wrong thing")


def test_the_unmeasured_things_are_named_rather_than_left_empty():
    d = _doc()
    assert d["not_measured"]["windows_full_suite_at_this_head"].strip()
    assert d["not_measured"]["darwin_conformance_regen"].strip()
    assert "010bca37f42fac97b834664b9b5f5bdea5345f4a" in d["head"]["commit"]
