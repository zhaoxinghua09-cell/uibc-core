"""The corpus page has to keep naming all seven, and has to keep its arithmetic.

`docs/CORPUS-REACH.md` records the one day the seven corpora were mounted: 29 of 34
tests ran and passed, 5 could not be reached because the sibling package needs
credentials. A page like that rots in a specific way - a variable gets renamed, or a
corpus grows tests, and the totals stop matching the skip ledger. This guard reads
both pages and refuses the drift.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "CORPUS-REACH.md")
LEDGER = os.path.join(ROOT, "docs", "SKIP-LEDGER.md")

VARIABLES = ("UIBC_AGENT_CARD_RECEIPT_CORPUS", "UIBC_AUTHORITY_AT_DISPATCH_CORPUS",
             "UIBC_DELEGATION_CHAIN_CORPUS", "UIBC_DELEGATOR_RIGHT_CORPUS",
             "UIBC_KEY_REVOCATION_CORPUS", "UIBC_REFUSAL_REASON_CORPUS",
             "UIBC_REVOCATION_DELTA_CORPUS")
RAN, NEVER = 29, 5          # 34 in all, from the ledger's environment row
TOTAL = 34


def _page():
    with open(PAGE, encoding="utf-8") as f:
        return f.read()


def test_every_variable_is_named_on_the_page():
    text = _page()
    missing = [v for v in VARIABLES if v not in text]
    assert missing == [], missing


def test_the_two_numbers_add_up():
    text = _page()
    assert "%d passed" % RAN in text, "the page no longer states how many ran"
    assert re.search(r"\b%d / %d\b" % (RAN, TOTAL), text), "the page no longer states the ratio"
    assert str(NEVER) in text, "the page no longer says which five never ran"
    assert RAN + NEVER == TOTAL


def test_the_total_matches_the_ledger():
    """34 is the ledger's number for the environment row; the page must not invent its own."""
    with open(LEDGER, encoding="utf-8") as f:
        ledger = f.read()
    m = re.search(r"^\| `environment` \| (\d+) \| (\d+) \|", ledger, re.M)
    assert m, "the mechanism row for `environment` is gone from the ledger"
    assert int(m.group(2)) == TOTAL, (m.group(2), TOTAL)


def test_the_page_says_what_it_does_not_prove():
    text = _page()
    assert "independent_party_runs" in text, "the page no longer disclaims third-party repetition"
    assert "CI" in text, "the page no longer says CI does not mount them"
