"""The absence report has to be read, and what it says has to be decided somewhere.

`tools/absence_report.py` is a reading, not a gate: it exits 0 whatever it finds. That
makes one failure mode likely - a reading nobody opens. These assertions are the smallest
thing that keeps it a reading someone opened:

1. the report actually computes the content-orphan set (a dict, keyed by path);
2. every orphan it names is a real page carrying at least the threshold it claims;
3. `docs/ABSENCE-ORPHANS.md` uses the same threshold and says it is not a gate;
4. every page that table names exists - a table that invents a row is worse than none;
5. the limits section of `docs/CONTROLS.md` names the reading, so the number has a reader.

Deliberately absent: an assertion that the orphan set matches the table row for row. A
page may become an orphan tomorrow; that should show up in the reading for someone to
decide, not turn a pull request red for writing prose.
"""

import json
import os
import pathlib
import re
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run([sys.executable, str(REPO / "tools" / "absence_report.py"), *args],
                          cwd=str(REPO), capture_output=True, text=True, timeout=600)


_CACHE = {}


def report():
    # The report walks every page; five assertions asking for it separately would walk it
    # five times in each of the four matrix interpreters.
    if "data" not in _CACHE:
        proc = run("--json")
        assert proc.returncode == 0, proc.stderr
        _CACHE["data"] = json.loads(proc.stdout)
    return _CACHE["data"]


def test_the_report_computes_the_orphan_set():
    data = report()
    assert "content_orphans" in data
    assert isinstance(data["content_orphans"], dict)
    assert data["content_orphan_threshold"] >= 2


def test_every_orphan_is_a_real_page_over_the_threshold():
    data = report()
    threshold = data["content_orphan_threshold"]
    for page, n in data["content_orphans"].items():
        assert (REPO / page).is_file(), "the report named a page that is not there: %s" % page
        assert n >= threshold, "%s is listed with %d admissions, under the threshold" % (page, n)
        # And it is genuinely not named by a test, which is the only reason it is here.
        assert page in data["by_page"]


def test_the_decision_table_uses_the_same_threshold_and_is_not_a_gate():
    page = REPO / "docs" / "ABSENCE-ORPHANS.md"
    assert page.is_file()
    text = page.read_text(encoding="utf-8")
    threshold = report()["content_orphan_threshold"]
    assert "threshold" in text.lower()
    assert str(threshold) in text, "the table states a different threshold than the tool"
    assert "not a gate" in text.lower()


def test_the_table_names_no_page_that_does_not_exist():
    text = (REPO / "docs" / "ABSENCE-ORPHANS.md").read_text(encoding="utf-8")
    named = set(re.findall(r"`(docs/[^`]+\.md|README\.md)`", text))
    assert len(named) >= 5, "the table shrank to nothing"
    for rel in named:
        assert (REPO / rel).is_file(), "the table names a page that is not there: %s" % rel


def test_the_limits_section_names_the_reading():
    text = (REPO / "docs" / "CONTROLS.md").read_text(encoding="utf-8")
    assert "## What this mechanism does not cover" in text
    section = text.split("## What this mechanism does not cover", 1)[1]
    assert "absence" in section.lower()
    assert "reading" in section.lower()
