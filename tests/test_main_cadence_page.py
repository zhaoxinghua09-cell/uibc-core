"""The cadence page has to keep its method, or the number becomes a rumour.

`docs/MAIN-CADENCE.md` exists because "main moves fast" was repeated for four rounds without
a number. A page like that decays in two ways: someone edits the table and drops the method,
or someone reads the figure as a ranking. These checks hold the date, the method, the unit,
and the sentence that refuses to be a ranking.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "MAIN-CADENCE.md")


def _text():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def _flat():
    return " ".join(_text().split())


def test_the_page_dates_itself():
    assert re.search(r"2026-12-08", _text()), "the reading has no date"


def test_the_method_survives_edits():
    flat = _flat()
    assert "Thirty commits" in flat, "the sample size is gone"
    assert "default branch" in flat, "which branch was sampled is gone"
    assert "API" in flat, "the source is gone (a clone is not the repository)"
    assert "commits per day" in flat, "the unit is gone"
    assert "depth-1" in flat, "the failed earlier attempt is no longer named"


def test_the_page_refuses_to_be_a_ranking():
    flat = _flat()
    assert "ranking of quality" in flat, "the page must say what the numbers are not"
    assert "not a faster test suite" in flat, "the page must name the wrong remedy it rejects"
    assert "squash" in flat, "the zero-merge reading needs its explanation"


def test_this_repository_is_in_the_table():
    assert "UIBC/uibc-core" in _text()
    assert "21.9" in _text(), "the figure this page was built to carry is gone"
