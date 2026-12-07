"""A citation year is a fact, and it is the third kind of fact we control.

Rows 1 and 2 of docs/CONTROLS.md attack a version and a published number. A
citation is a third: it is the line a stranger copies into a paper, and it is
outside the repository, so nothing in the build reads it back.

The year is not typed here. It is derived from `CITATION.cff`'s
`date-released`, which is the release the citation kit itself claims to pin, and
every `year = {...}` in `CITATION.bib` must agree with it. Adding an entry with
a different year means one of the two files is wrong, and this test says which
value it expected.
"""

import os
import re
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CFF = os.path.join(REPO, "CITATION.cff")
BIB = os.path.join(REPO, "CITATION.bib")


def released_year():
    with open(CFF, encoding="utf-8") as fh:
        m = re.search(r'(?m)^date-released:\s*"?(\d{4})-\d{2}-\d{2}"?', fh.read())
    if m is None:
        raise AssertionError("CITATION.cff carries no date-released in YYYY-MM-DD form")
    return m.group(1)


def bib_years():
    with open(BIB, encoding="utf-8") as fh:
        return re.findall(r"(?m)^\s*year\s*=\s*\{(\d{4})\}", fh.read())


class TestCitationYearsAgree(unittest.TestCase):
    def setUp(self):
        if not (os.path.exists(CFF) and os.path.exists(BIB)):
            self.skipTest("citation kit is not part of this tree (sdist, sub-checkout)")

    def test_every_bib_year_equals_the_declared_release_year(self):
        want = released_year()
        years = bib_years()
        self.assertTrue(years, "CITATION.bib carries no year field at all")
        wrong = [y for y in years if y != want]
        self.assertEqual(wrong, [], "CITATION.bib year(s) %s disagree with CITATION.cff date-released year %s"
                         % (sorted(set(wrong)), want))

    def test_the_kit_has_more_than_one_entry(self):
        with open(BIB, encoding="utf-8") as fh:
            entries = re.findall(r"(?m)^@\w+\{", fh.read())
        self.assertGreaterEqual(len(entries), 3, "the citation kit lost entries")


if __name__ == "__main__":
    unittest.main()
