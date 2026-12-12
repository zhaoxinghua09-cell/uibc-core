"""The second-machine runner is only useful if its own reading is checkable.

These three tests build a tiny suite in a temporary directory - one module that passes, one
that fails, one that skips - and read the runner's output against what was planted. They are
deliberately not a test of pytest: they are a test of the *parsing* and of the two claims
the runner is allowed to make (a timed out module is its own bucket, and an interrupted run
is still a run because the file is rewritten after every module).
"""
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import second_machine_suite as sms  # noqa: E402

PASSING = "def test_one():\n    assert 1 == 1\n\n\ndef test_two():\n    assert 2 == 2\n"
FAILING = "def test_one():\n    assert 1 == 2\n\n\ndef test_two():\n    assert 2 == 2\n"
SKIPPING = ("import pytest\n\n\n@pytest.mark.skip(reason='planted')\ndef test_one():\n"
            "    assert True\n")
SLOW = "import time\n\n\ndef test_slow():\n    time.sleep(5)\n"

# The same shape as tests/test_audit_sealed_release.py on a machine without `cryptography`:
# an import at module scope, so every test in the file dies with the same reason.
NEEDS_A_DEPENDENCY = ("import a_dependency_that_is_not_installed_here\n\n\n"
                      "def test_one():\n    assert True\n\n\ndef test_two():\n"
                      "    assert True\n")


def _plant(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_a_passes.py").write_text(PASSING, encoding="utf-8")
    (tests / "test_b_fails.py").write_text(FAILING, encoding="utf-8")
    (tests / "test_c_skips.py").write_text(SKIPPING, encoding="utf-8")
    (tests / "test_d_slow.py").write_text(SLOW, encoding="utf-8")
    (tests / "test_e_needs_dependency.py").write_text(NEEDS_A_DEPENDENCY, encoding="utf-8")
    return tests


def test_counts_come_from_the_summary_line_not_the_exit_code(tmp_path):
    tests = _plant(tmp_path)
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--where", "planted"])
    payload = json.loads(out.read_text(encoding="utf-8"))
    rows = {r["module"]: r for r in payload["rows"]}
    assert payload["schema"] == "uibc-second-machine-suite/1"
    assert rows["test_a_passes.py"]["passed"] == 2 and rows["test_a_passes.py"]["failed"] == 0
    assert rows["test_a_passes.py"]["returncode"] == 0
    assert rows["test_b_fails.py"]["passed"] == 1 and rows["test_b_fails.py"]["failed"] == 1
    assert rows["test_b_fails.py"]["returncode"] == 1, "genuinely red, and read as red"
    assert rows["test_b_fails.py"]["names"], "a failing module carries the names that failed"
    assert rows["test_c_skips.py"]["skipped"] == 1
    assert payload["reading"]["failed"] == 1.0 or payload["reading"]["failed"] == 1
    assert payload["reading"]["failing_modules"] == ["test_b_fails.py"], (
        "a missing dependency must not be filed under the same word as a failing test")
    assert payload["reading"]["env_gap_modules"] == ["test_e_needs_dependency.py"]
    assert payload["reading"]["missing_modules"] == ["a_dependency_that_is_not_installed_here"]
    assert payload["reading"]["buckets"]["green"] >= 1


def test_a_module_that_runs_out_of_budget_is_its_own_bucket(tmp_path):
    tests = _plant(tmp_path)
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--timeout", "2",
              "--limit", "4"])
    payload = json.loads(out.read_text(encoding="utf-8"))
    slow = [r for r in payload["rows"] if r["module"] == "test_d_slow.py"][0]
    assert slow["timed_out"] is True
    assert slow["returncode"] is None, "timing out is not an exit code"
    assert payload["reading"]["timed_out"] == 1
    assert payload["reading"]["buckets"]["red"] == 1, (
        "timing out does not inflate the red count, and a gap does not either")


def test_a_missing_command_is_a_gap_and_not_a_red(tmp_path):
    """Round 95: four `test_ci_step_body` failures on a Windows box that had no bash.

    The module raised FileNotFoundError from CreateProcess, not an assertion; calling that
    red would have reported a workflow defect. The classifier counts the operating system's
    own words for an absent binary the same way it counts an absent module.
    """
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_no_bash.py").write_text(
        "import subprocess\n\n\ndef test_one():\n    subprocess.run(['a-command-that-is-not-here'])\n",
        encoding="utf-8")
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out)])
    rows = json.loads(out.read_text(encoding="utf-8"))["rows"]
    assert rows[0]["bucket"] in ("env_gap", "green"), rows[0]
    if rows[0]["bucket"] == "env_gap":
        assert rows[0]["missing_binary"] is True


def test_the_file_is_rewritten_after_every_module_so_a_kill_keeps_a_reading(tmp_path):
    tests = _plant(tmp_path)
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--limit", "2"])
    first = json.loads(out.read_text(encoding="utf-8"))
    assert len(first["rows"]) == 2
    sms.main(["--tests", str(tests), "--out", str(out), "--resume"])
    second = json.loads(out.read_text(encoding="utf-8"))
    assert len(second["rows"]) == 5, "resume adds the rest instead of starting over"
    assert [r["module"] for r in second["rows"]] == sorted(r["module"] for r in second["rows"])


def test_report_only_does_not_throw_the_reading_away(tmp_path):
    """Round 95, caught by losing a 164-module reading to it.

    `--report-only` promised to write the markdown from what was already there, and it
    wrote the markdown from *rows*, which it had just initialised to empty - overwriting
    the file it was told to read. The reading is the only copy; a reporter that erases it
    is worse than no reporter.
    """
    tests = _plant(tmp_path)
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--limit", "2"])
    before = out.read_text(encoding="utf-8")
    sms.main(["--tests", str(tests), "--out", str(out), "--report-only"])
    assert out.read_text(encoding="utf-8") == before, "the rows are still there, unchanged"


def test_limit_counts_the_modules_it_starts_not_the_head_of_the_list(tmp_path):
    """Round 96, caught by trying to resume exactly the way round 95 recommended.

    A 509-module sweep is run in segments: `--limit 80 --resume`, again, again. The old
    code truncated the list to the first 80 *and then* skipped all 80 as already read, so
    the second segment ran nothing, printed nothing, and exited 0 - a finished run and an
    empty run were the same command. `--limit` now bounds the modules this run starts.
    """
    tests = _plant(tmp_path)
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--limit", "2"])
    assert len(json.loads(out.read_text(encoding="utf-8"))["rows"]) == 2
    sms.main(["--tests", str(tests), "--out", str(out), "--resume", "--limit", "2"])
    assert len(json.loads(out.read_text(encoding="utf-8"))["rows"]) == 4, (
        "the second segment must advance, not re-skip the first segment")
    sms.main(["--tests", str(tests), "--out", str(out), "--resume", "--limit", "2"])
    rows = json.loads(out.read_text(encoding="utf-8"))["rows"]
    assert len(rows) == 5, "and the third segment finishes the suite instead of stalling"
    assert len({r["module"] for r in rows}) == 5


def test_a_bucket_can_be_retried_without_rerunning_the_rest(tmp_path):
    """A timed out module is not a verdict, it is a module that did not finish in budget.

    Round 95 left one of those in an 80-module reading and the only way to retry it was
    `--force`, which re-runs every module in the file. `--retry-bucket timed_out` re-runs
    exactly the rows in that bucket and leaves the rest of the reading as it was.
    """
    tests = _plant(tmp_path)
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--timeout", "2"])
    before = json.loads(out.read_text(encoding="utf-8"))["rows"]
    slow = [r for r in before if r["module"] == "test_d_slow.py"][0]
    assert slow["timed_out"] is True
    sms.main(["--tests", str(tests), "--out", str(out), "--resume",
              "--retry-bucket", "timed_out", "--timeout", "30"])
    after = json.loads(out.read_text(encoding="utf-8"))["rows"]
    assert len(after) == len(before), "a retry replaces a row, it does not add one"
    retried = [r for r in after if r["module"] == "test_d_slow.py"][0]
    assert retried["timed_out"] is False and retried["passed"] == 1, (
        "with a budget it fits in, the same module finishes and says so")
    greens = [r for r in after if r["module"] == "test_a_passes.py"][0]
    assert greens["seconds"] == [r for r in before if r["module"] == "test_a_passes.py"][0]["seconds"], (
        "the modules outside the bucket were not re-run")


def test_a_retry_does_not_queue_the_unread_modules_behind_it(tmp_path):
    """Round 96: same misreading as `--limit`, one layer down.

    `--retry-bucket timed_out` over a 160-module file that still had 353 unread modules
    queued all 353 behind the three it was asked for; the retry became a fourth sweep,
    and the first module alone took four minutes. A retry run re-runs what it names.
    """
    tests = _plant(tmp_path)
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--timeout", "2", "--limit", "2"])
    sms.main(["--tests", str(tests), "--out", str(out), "--resume",
              "--retry-bucket", "timed_out", "--timeout", "30"])
    rows = json.loads(out.read_text(encoding="utf-8"))["rows"]
    assert {r["module"] for r in rows} == {"test_a_passes.py", "test_b_fails.py"}, (
        "the three unread modules were not started; only the named bucket was touched")


@pytest.mark.skipif(os.name != "posix", reason="process-group kill is the POSIX path")
def test_a_timed_out_module_takes_its_children_with_it(tmp_path):
    """Round 96: a shell timeout killed the pytest parent and left four grandchildren.

    The module below spawns a long child (same session, as pytest-spawned helpers are),
    writes its pid down, then sleeps. With the group kill the child is gone after the
    timeout; with a plain `subprocess.run(timeout=...)` only the parent dies and the
    child - the thing that actually cost round 96 two rows - outlives the reading.
    """
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_spawns_a_child.py").write_text(
        "import os, subprocess, sys, time\n\n\n"
        "def test_one():\n"
        "    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'],\n"
        "                             )\n"
        f"    open({str(tmp_path / 'child.pid')!r}, 'w').write(str(child.pid))\n"
        "    time.sleep(120)\n",
        encoding="utf-8")
    out = tmp_path / "reading.json"
    sms.main(["--tests", str(tests), "--out", str(out), "--timeout", "3"])
    child = int((tmp_path / "child.pid").read_text())
    alive = True
    for _ in range(20):
        try:
            os.kill(child, 0)
        except OSError:
            alive = False
            break
        time.sleep(0.2)
    assert alive is False, "the child outlived the module that spawned it"
