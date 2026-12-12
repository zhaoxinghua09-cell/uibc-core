"""The case file CI leaves must be readable by a program, not only by a person.

Round 99 made the test leg write `ci-junit/junit.xml` and upload it. Round 100
added `tools/ci_case_file.py` so that the file answers two questions on its own:
which cases are red, and which cases are slow. These tests pin the answers on
synthetic files, plus one shape that only the real artifact taught us - a module
skipped at collection time arrives with an empty `classname`, and a pytest
`tests=` count includes subtests that get no row.

Each synthetic file is written here rather than committed: a fixture that is
generated cannot drift from the format the tests claim to read.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "ci_case_file.py")


def _write(tmp_path, body, name="junit.xml"):
    path = os.path.join(str(tmp_path), name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


GREEN = """<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="3" failures="0" errors="0" skipped="0" time="1.0">
  <testcase classname="tests.test_a" name="test_one" time="0.5"/>
  <testcase classname="tests.test_a" name="test_two" time="0.3"/>
  <testcase classname="tests.test_b" name="test_three" time="0.2"/>
</testsuite></testsuites>
"""

WITH_RED = """<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="2" failures="1" errors="0" skipped="0" time="2.0">
  <testcase classname="tests.test_a" name="test_one" time="1.9"/>
  <testcase classname="tests.test_a" name="test_two" time="0.1">
    <failure message="AssertionError: boom"/>
  </testcase>
</testsuite></testsuites>
"""

COLLECTION_SKIP_AND_SUBTESTS = """<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="4" failures="0" errors="0" skipped="1" time="3.0">
  <testcase classname="tests.test_a" name="test_one" time="1.5"/>
  <testcase classname="tests.test_a" name="test_two" time="1.5"/>
  <testcase classname="" name="tests.test_skipped_whole">
    <skipped message="collection skipped"/>
  </testcase>
</testsuite></testsuites>
"""

NOT_A_CASE_FILE = """<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="1" failures="0" errors="0" skipped="0" time="1.0">
  <testcase name="no classname anywhere" time="1.0"/>
</testsuite></testsuites>
"""


def _run(*args):
    proc = subprocess.run([sys.executable, TOOL] + list(args),
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout


def test_a_green_file_says_so_and_counts_its_cases(tmp_path):
    path = _write(tmp_path, GREEN)
    code, out = _run("--check", path)
    assert code == 0, out
    assert "CASE FILE OK: 3 cases" in out


def test_a_red_case_is_named_with_its_duration(tmp_path):
    path = _write(tmp_path, WITH_RED)
    code, out = _run(path)
    assert code == 0, out
    assert "the reds, named:" in out
    assert "tests.test_a::test_two" in out
    # the slow one must lead the slowest list, and the red must not
    slow = out.split("the slowest")[1]
    assert "test_one" in slow.splitlines()[1], slow


def test_collection_skip_and_subtests_are_reported_not_failed(tmp_path):
    """The two shapes the real artifact taught us: empty classname on a
    collection skip, and a tests= count that includes subtests."""
    path = _write(tmp_path, COLLECTION_SKIP_AND_SUBTESTS)
    code, out = _run("--check", path)
    assert code == 0, out
    assert "collection time" in out
    assert "1 difference is subtests" in out


def test_a_case_that_ran_but_cannot_be_named_is_a_problem(tmp_path):
    path = _write(tmp_path, NOT_A_CASE_FILE)
    code, out = _run("--check", path)
    assert code == 1, out
    assert "CASE FILE NOT USABLE" in out


def test_a_file_that_is_not_xml_is_a_problem(tmp_path):
    path = _write(tmp_path, "this is a log, not a case file\n")
    code, out = _run("--check", path)
    assert code == 1, out
    assert "not junit XML" in out


def test_a_missing_file_says_which_leg_did_not_run(tmp_path):
    code, out = _run(os.path.join(str(tmp_path), "absent.xml"))
    assert code == 2, out
    assert "no case file" in out
