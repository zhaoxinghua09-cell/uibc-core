"""The decision table has to be true, not merely present.

Round 32 added `content_orphans` - pages carrying three or more admissions that no file in
`tests/` names. Round 33 added the table that says what will be done about each one. A
table that is not read back is a paragraph with pipes in it: a row can name a page that
was deleted last week, quote a count that has since moved, or keep sitting there for a page
that stopped being an orphan after someone wrote a test for it.

What is asserted here is only what is a fact about the table:

  * every row points at a page that exists
  * every row quotes the count the tool measures
  * no row survives its own reason

What is deliberately *not* asserted: that the set of orphans is empty, or unchanged. A page
that starts admitting three things is not a defect and not a licence to fail a build; it
appears in the reading and waits for a decision. Turning that into a gate would be the rule
about taste this project has spent several rounds refusing to write.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import absence_report as ar  # noqa: E402


def _real():
    rows = ar.collect()
    pages = {}
    for r in rows:
        pages.setdefault(r["page"], {"n": 0, "cited": False})
        pages[r["page"]]["n"] += 1
        pages[r["page"]]["cited"] = pages[r["page"]]["cited"] or r["page_cited_in_limits"]
    return pages, ar.pages_named_by_a_test()


def test_every_decision_points_at_a_page_that_exists():
    pages, named = _real()
    found = ar.adjudication_findings(pages, named)
    assert found["decisions_pointing_at_nothing"] == [], (
        "the decision table names pages that are not in the tree: %r"
        % found["decisions_pointing_at_nothing"])


def test_every_decision_quotes_the_count_the_tool_measures():
    pages, named = _real()
    found = ar.adjudication_findings(pages, named)
    assert found["decisions_quoting_a_wrong_count"] == [], (
        "a row quotes an admission count that no longer matches: %r"
        % {p: found["counts"][p] for p in found["decisions_quoting_a_wrong_count"]})


def test_no_decision_survives_its_reason():
    pages, named = _real()
    found = ar.adjudication_findings(pages, named)
    assert found["decisions_whose_reason_is_gone"] == [], (
        "these pages are no longer orphans, so the row now claims something false: %r"
        % found["decisions_whose_reason_is_gone"])


def test_the_table_is_read_at_all():
    """A parser that finds nothing would make the three tests above vacuously green."""
    pages, named = _real()
    found = ar.adjudication_findings(pages, named)
    assert found["rows"] >= 7
    assert set(found["counts"]) >= set(found.get("counts") or {})
    assert all(v["measured"] is not None for v in found["counts"].values())


def test_an_orphan_without_a_decision_is_a_reading_not_a_failure():
    """Shown here so the next reader does not 'fix' it into a gate.

    A synthetic page with three admissions and no row is reported by name and counts
    nowhere else. Nothing raises.
    """
    pages = {"docs/NEW-LIMITS.md": {"n": 3, "cited": False}}
    found = ar.adjudication_findings(pages, set(), table={})
    assert found["orphans_without_a_decision"] == ["docs/NEW-LIMITS.md"]
    assert found["decisions_pointing_at_nothing"] == []


def test_negative_control_a_deleted_page_is_caught():
    pages = {"docs/GONE.md": {"n": 4, "cited": False}}
    found = ar.adjudication_findings(pages, set(), table={"docs/GONE.md": 4})
    assert found["decisions_pointing_at_nothing"] == ["docs/GONE.md"]


def test_negative_control_a_stale_count_is_caught():
    pages = {"docs/ALIVE.md": {"n": 5, "cited": False}}
    found = ar.adjudication_findings(pages, set(), table={"docs/ALIVE.md": 4})
    assert found["decisions_quoting_a_wrong_count"] == ["docs/ALIVE.md"]
    assert found["counts"]["docs/ALIVE.md"] == {"claimed": 4, "measured": 5}


def test_negative_control_a_row_that_outlived_its_reason_is_caught():
    pages = {"docs/SHRUNK.md": {"n": 1, "cited": False}}
    found = ar.adjudication_findings(pages, set(), table={"docs/SHRUNK.md": 1})
    assert found["decisions_whose_reason_is_gone"] == ["docs/SHRUNK.md"]

    pages = {"docs/NAMED.md": {"n": 4, "cited": False}}
    found = ar.adjudication_findings(pages, {"docs/NAMED.md"}, table={"docs/NAMED.md": 4})
    assert found["decisions_whose_reason_is_gone"] == ["docs/NAMED.md"]


def test_rows_are_parsed_only_from_the_first_two_columns():
    text = (
        "| Page | Admissions | Why | What would name it |\n"
        "| --- | --- | --- | --- |\n"
        "| `docs/A.md` | 4 | because | a test of A |\n"
        "| `docs/B.md` | 3 | because | `docs/C.md` mentioned in prose, not a row |\n"
        "prose with `docs/D.md` and 9 in it\n"
    )
    parsed = ar.parse_adjudication(text)
    assert parsed == {"docs/A.md": 4, "docs/B.md": 3}


@pytest.mark.parametrize("n", [3, 4, 5])
def test_the_threshold_is_the_one_the_tool_documents(n):
    assert ar.CONTENT_ORPHAN_THRESHOLD == 3
    assert ar.content_orphans({"docs/X.md": {"n": n}}, set()) == {"docs/X.md": n}
