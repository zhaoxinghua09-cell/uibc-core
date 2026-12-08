"""The endpoint census must not drift from its own page.

282 entries, four verdicts, one board. Two ways this goes wrong quietly:
the page is hand-edited to claim numbers the JSON does not contain, or the
JSON is re-run and the page is left describing yesterday. Both are refused
here: the board must equal what the renderer produces from the JSON, and the
numbers printed in the Markdown must equal the totals in the JSON.
"""

import importlib.util
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CENSUS = os.path.join(ROOT, "docs", "ENDPOINT-CENSUS.json")
BOARD = os.path.join(ROOT, "docs", "ENDPOINT-CENSUS-BOARD.html")
DOC = os.path.join(ROOT, "docs", "ENDPOINT-CENSUS.md")

VERDICTS = ("ENDPOINT_OK", "ENDPOINT_NOT_OK",
            "NO_PUBLIC_ENDPOINT_IN_SPEC", "SPEC_UNAVAILABLE")


def _census():
    return json.load(open(CENSUS, encoding="utf-8"))


def _renderer():
    spec = importlib.util.spec_from_file_location(
        "render_endpoint_census", os.path.join(ROOT, "tools", "render_endpoint_census.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_denominator_is_the_registry():
    d = _census()
    assert d["universe"] == d["denominator"] == len(d["methods"]) == 282
    assert sum(d["total"].values()) == 282


def test_every_verdict_is_one_of_four():
    d = _census()
    bad = [m["method"] for m in d["methods"] if m["verdict"] not in VERDICTS]
    assert not bad, bad[:5]


def test_ok_means_2xx_with_bytes():
    for m in _census()["methods"]:
        if m["verdict"] == "ENDPOINT_OK":
            assert isinstance(m["status"], int) and 200 <= m["status"] < 300, m["method"]


def test_board_equals_the_json():
    """The page is generated. If it differs by one byte, someone edited it by hand."""
    want = _renderer().render()
    have = open(BOARD, encoding="utf-8").read()
    assert have == want, "ENDPOINT-CENSUS-BOARD.html is stale: run tools/render_endpoint_census.py --write"


def test_markdown_numbers_equal_the_json():
    """The table in the .md is prose people quote; it must not outlive the JSON."""
    d = _census()
    md = open(DOC, encoding="utf-8").read().split("## 与 11-27")[0]
    for k in VERDICTS:
        row = re.search(r"\|\s*%s\s*\|\s*(?:\*\*)?(\d+)" % k, md)
        assert row, "no row for %s in ENDPOINT-CENSUS.md" % k
        assert int(row.group(1)) == d["total"][k], (k, row.group(1), d["total"][k])


def test_board_has_no_external_resources():
    board = open(BOARD, encoding="utf-8").read()
    assert "http://" not in board and "https://" not in board
    assert "<img" not in board
