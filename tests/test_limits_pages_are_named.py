"""A limits page nobody reads is a page that will drift.

Round 30 made the limits *section* of the controls page fail when it shrank. That fixed
one page. It left the other shape of the same problem: a page whose whole job is to say
what is not covered, sitting in `docs/`, referenced by nothing, free to become wrong.

So the rule here is small and mechanical: every page whose name says it is about limits,
scope, absence or non-goals has to be named by at least one test file. Named, not
asserted on in full - naming it is what makes the next edit cost something, because the
person changing the page will find the test that mentions it.

This is a coverage rule about prose, not a proof that the prose is complete. It cannot
be one, and the page it protects says so itself.
"""

import os
import re
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(REPO, "docs")
TESTS = os.path.join(REPO, "tests")

LIMIT_NAME = re.compile(
    r"(ABSENCE|KNOWN-LIMIT|LIMITS?|NON-?GOALS?|SCOPE|NOT-COVERED|UNSUPPORTED|CONTROLS?)\b",
    re.IGNORECASE,
)


def limits_pages():
    if not os.path.isdir(DOCS):
        return []
    out = []
    for name in sorted(os.listdir(DOCS)):
        if name.endswith(".md") and LIMIT_NAME.search(name):
            out.append(os.path.join(DOCS, name))
    return out


def page_sources():
    if not os.path.isdir(TESTS):
        return {}
    out = {}
    for name in sorted(os.listdir(TESTS)):
        if name.startswith("test_") and name.endswith(".py"):
            with open(os.path.join(TESTS, name), encoding="utf-8", errors="ignore") as fh:
                out[name] = fh.read()
    return out


class TestEveryLimitsPageIsNamedByATest(unittest.TestCase):
    def setUp(self):
        if not os.path.isdir(DOCS):
            self.skipTest("docs/ is not in this tree (sdist)")

    def test_the_rule_has_pages_to_apply_to(self):
        # A rule that matches nothing is a rule that passes for the wrong reason.
        self.assertGreaterEqual(len(limits_pages()), 4, [os.path.basename(p) for p in limits_pages()])

    def test_no_limits_page_is_an_orphan(self):
        sources = page_sources()
        orphans = []
        for path in limits_pages():
            base = os.path.basename(path)
            named = [t for t, src in sources.items() if base in src]
            if not named:
                orphans.append(base)
        self.assertEqual(orphans, [],
                         "these limits pages are named by no test, so nothing will notice if they rot: %s"
                         % orphans)

    def test_absence_page_still_says_what_it_is_about(self):
        path = os.path.join(DOCS, "ABSENCE.md")
        if not os.path.exists(path):
            self.skipTest("docs/ABSENCE.md is not in this tree")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertGreater(len(text.splitlines()), 20, "the absence page has been reduced to a stub")
        # The one claim that must not drift: absence is not provable, and INCONCLUSIVE is
        # the honest third value. If either sentence goes, the page is no longer the page.
        for phrase in ("cannot prove", "INCONCLUSIVE", "ABSENT_FROM_COPY"):
            self.assertIn(phrase, text, "the absence page no longer says %r" % phrase)


if __name__ == "__main__":
    unittest.main()
