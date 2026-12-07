"""The inventory page must print the numbers the tool measures, not the ones it once did.

`docs/PROOF-INVENTORY.md` exists because 8-of-100 was arithmetic on a denominator that
mixed five kinds of file. A table of counts is exactly the kind of document that goes
stale in the direction that flatters it: the total grows, the "named" column does not, and
the page keeps saying what it said when it was written. So the page is re-derived here.
"""
import importlib.util
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "PROOF-INVENTORY.md"
ROW = re.compile(r"^\|\s*`(?P<cls>[a-z\-]+)`\s*\|\s*(?P<files>\d+)\s*\|\s*(?P<base>\d+)\s*\|"
                 r"\s*(?P<path>\d+)\s*\|\s*(?P<who>.+?)\s*\|\s*$")
# The tool counts the bytes a checkout carries; an unpacked sdist carries a subset,
# so the page (written for the repository) cannot agree with it there. Checkout-only.
if not (ROOT / ".git").exists():
    pytest.skip("not a git checkout; the inventory counts tracked files",
                allow_module_level=True)

TOTALS = [re.compile(r"files shipped outside `tests/`:\s*\*\*(?P<n>\d+)\*\*"),
          re.compile(r"\*\*basename\*\* somewhere:\s*\*\*(?P<n>\d+)\*\*"),
          re.compile(r"\*\*full path\*\*:\s*\*\*(?P<n>\d+)\*\*")]


def _tool():
    spec = importlib.util.spec_from_file_location("proof_inventory", ROOT / "tools" / "proof_inventory.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _flat(text):
    """Markdown emphasis is presentation; the claim is the words."""
    return " ".join(text.replace("`", "").split())


def _rows():
    text = DOC.read_text(encoding="utf-8")
    out = {}
    for line in text.splitlines():
        m = ROW.match(line.strip())
        if m:
            out[m.group("cls")] = (int(m.group("files")), int(m.group("base")), int(m.group("path")),
                                   m.group("who"))
    return text, out


def test_the_page_and_the_tool_agree_on_the_class_table():
    reading = _tool().reading()
    text, rows = _rows()
    assert rows, "the class table is not parseable; the format changed without this test"
    assert set(rows) == set(reading["classes"]), (
        "classes in the page but not the tool: %r; in the tool but not the page: %r"
        % (sorted(set(rows) - set(reading["classes"])), sorted(set(reading["classes"]) - set(rows))))
    for cls, (files, base, path, who) in rows.items():
        got = reading["classes"][cls]
        assert (files, base, path) == (got["files"], got["named"], got["named_by_path"]), (
            "%s: page says %r, tool measures %r"
            % (cls, (files, base, path), (got["files"], got["named"], got["named_by_path"])))
        assert _flat(who) == _flat(got["who"]), (
            "%s: the 'who verifies it' column drifted from the tool" % cls)


def test_the_page_and_the_tool_agree_on_the_three_totals():
    reading = _tool().reading()
    text, _ = _rows()
    values = []
    for pat in TOTALS:
        m = pat.search(text)
        assert m, "a total line is missing from the page: %s" % pat.pattern
        values.append(int(m.group("n")))
    assert values == [reading["total"], reading["named"], reading["named_by_path"]]


def test_every_class_states_a_checker_or_says_nobody():
    """An empty 'who verifies it' cell is a set of bytes nobody has said how to check."""
    _, rows = _rows()
    for cls, (files, base, path, who) in rows.items():
        assert who.strip(), "%s has no checker named" % cls
        assert len(who) > 20, "%s names a checker in fewer than 20 characters; that is a shrug" % cls


def test_the_uncomfortable_columns_are_present_and_not_summarised_away():
    """Path-level naming is 0 today. The page must keep saying so."""
    _, rows = _rows()
    assert sum(r[2] for r in rows.values()) == 0, (
        "path-level naming is no longer zero - good - but then the sentence in the page saying it "
        "is zero must change in the same commit")


def test_the_page_names_the_class_it_cannot_check():
    text, rows = _rows()
    assert "old-root-anchor" in rows and "nothing re-verifies them" in text
    assert "foreign-vector" in rows and "unmeasured" in text


@pytest.mark.parametrize("needle", ["tools/proof_inventory.py", "tests/test_proof_inventory_matches_the_tool.py"])
def test_the_page_points_at_its_own_machinery(needle):
    _, _ = _rows()
    assert needle in DOC.read_text(encoding="utf-8")
