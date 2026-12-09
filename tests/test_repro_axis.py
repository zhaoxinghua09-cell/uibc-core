"""Two things this axis did to itself.

1. It wrote `"date": "2026-12-01"` as a literal. Re-running it on 2026-12-02
   produced a file labelled 2026-12-01 - a table that looks freshly measured and
   claims the day it was written. (Same defect family as the baked interpreter
   path in .githooks/pre-push.)
2. The 2026-12-01 receipt records `url: null` for ccs-vectors - the one third
   party that scores 4/4 against our 3/4. The single row that beats us was the
   single row nobody else could re-measure.

Both are checkable from the source and from the receipt, which is what this does.
"""

import datetime
import importlib.util
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "repro_axis.py")


def _load():
    spec = importlib.util.spec_from_file_location("repro_axis", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_run_date_comes_from_the_clock():
    mod = _load()
    assert mod.run_date() == datetime.date.today().isoformat()


def test_no_literal_date_is_left_in_the_source():
    src = open(TOOL, encoding="utf-8").read()
    # ISO dates outside comments would be a baked measurement day.
    for line in src.splitlines():
        if line.lstrip().startswith("#"):
            continue
        assert not re.search(r'"(20\d\d-\d\d-\d\d)"', line), line.strip()


def test_every_public_row_carries_an_address():
    mod = _load()
    # Round 85: one object lives on GitLab. The invariant is "an https address with
    # host/owner/repo", not "a GitHub address" - a list that can only hold one host is a search
    # surface pretending to be the field (E11 again, one layer down).
    for name, url, ref in mod.REPOS:
        assert url.startswith(("https://github.com/", "https://gitlab.com/")), (name, url)
        assert url.rstrip("/").count("/") == 4, (name, url)


def test_the_third_party_that_beats_us_is_in_the_list():
    mod = _load()
    urls = {url for _, url, _ in mod.REPOS}
    assert "https://github.com/DSHCorrectover/ccs-conformance-vectors" in urls
    names = {n.lower() for n, _, _ in mod.REPOS}
    assert any("ccs" in n for n in names), names


def test_the_receipt_records_when_it_was_measured():
    src = open(TOOL, encoding="utf-8").read()
    assert "measured_at_utc" in src, "a table with only a date cannot say how old it is"
