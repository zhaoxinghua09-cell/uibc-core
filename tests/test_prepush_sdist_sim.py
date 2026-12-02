"""Pin what the sdist job saw when this was run locally (round 67).

The tool `tools/prepush_sdist_sim.py` builds an sdist, unpacks it outside the repo and
runs the suite there - the layout the `sdist-self-check` job uses. The report in
docs/prepush-sdist-report.json is one such run; these tests keep it honest and keep
the two parsers from drifting.

Measured on Windows, head 2620c7d, 2026-12-2: 2700 passed, 177 skipped, rc=0 in 381.7s,
2531 files in the tarball, no .git inside. The 177 skips carry 36 distinct reasons -
that number is the interesting one, not the pass count, because a skip is where a test
stops being able to fail.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "docs" / "prepush-sdist-report.json"

sys.path.insert(0, str(ROOT / "tools"))
import prepush_sdist_sim as sim  # noqa: E402


def test_the_committed_report_is_a_pass_without_git():
    d = json.loads(REPORT.read_text(encoding="utf-8"))
    assert d["verdict"] == "PASS" and d["pytest_rc"] == 0, d["log_tail"]
    assert d["has_git_in_sdist"] is False, "the whole point is that the sdist has no .git"
    assert d["counts"].get("passed", 0) > 2000
    assert d["counts"].get("failed", 0) == 0


def test_the_git_guard_is_visible_in_the_skip_reasons():
    """Round 66's fix must show up as a named skip, not as a silent pass."""
    d = json.loads(REPORT.read_text(encoding="utf-8"))
    assert any(".git" in reason for reason in d["skip_reasons"]), sorted(d["skip_reasons"])


def test_counts_takes_the_last_summary_line():
    text = "12 passed in 3.1s\nsub process: 40 passed, 2 failed in 9.0s\n300 passed, 7 skipped in 12.0s\n"
    assert sim.counts(text) == {"passed": 300, "failed": 2, "skipped": 7}


def test_skip_reasons_are_kept_with_their_counts():
    line = "SKIPPED [3] tests/test_x.py:21: needs .git (the generator walks tracked files)"
    assert sim.skip_reasons(line) == {"needs .git (the generator walks tracked files)": 3}


def test_the_report_states_what_it_does_not_reproduce():
    d = json.loads(REPORT.read_text(encoding="utf-8"))
    assert "runner's OS" in d["limit"], "a local preflight that claims to replace CI would be the lie"
