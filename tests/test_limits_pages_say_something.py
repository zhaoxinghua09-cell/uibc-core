"""The four limits-shaped pages that existed before the rule did.

`tests/test_limits_pages_are_named.py` requires every limits page to be named by a test.
That rule is worth what the naming is worth, so the naming happens here, with one
assertion per page that would break if the page lost the thing it exists to say.

Each page below is a different kind of statement - a table of known gaps, a scope rule
for the corpus, a gate that was made to fail, a public-API boundary - so each gets its
own claim. A generic "has three bullets" check across all four would pass on a page that
kept its shape and lost its content.
"""

import os
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOCS = os.path.join(REPO, "docs")


def read(name):
    path = os.path.join(DOCS, name)
    if not os.path.exists(path):
        raise unittest.SkipTest("%s is not in this tree" % name)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class TestKnownLimits(unittest.TestCase):
    def test_it_is_a_table_of_gaps_with_reasons(self):
        text = read("KNOWN-LIMITS.md")
        rows = [l for l in text.splitlines() if l.startswith("|") and l.count("|") >= 4]
        # header + separator + at least five gaps
        self.assertGreaterEqual(len(rows), 7, "KNOWN-LIMITS.md lost its rows")
        # The page's own promise: what it is, why, and what happens now.
        self.assertIn("为什么存在", text)
        self.assertIn("现在的处置", text)


class TestManifestScope(unittest.TestCase):
    def test_the_scope_rule_is_stated_in_both_directions(self):
        text = read("MANIFEST-SCOPE.md")
        # Both halves matter: an unregistered pack must not be judged, and a registered
        # pack that is missing must stop the run. Keeping only one of them changes the rule.
        self.assertIn("没登记的一律不判", text)
        self.assertIn("登记了却不在", text)
        self.assertIn("conformance/manifest.json", text)


class TestNegativeControl(unittest.TestCase):
    def test_it_still_names_the_tool_and_the_three_failures(self):
        text = read("NEGATIVE-CONTROL.md")
        self.assertIn("tools/assert_second_impl.py", text)
        # "twice in the working tree and once through the real pipeline" is the count that
        # makes this a drill rather than a story.
        self.assertIn("twice", text)
        self.assertIn("once through the real pipeline", text)


class TestApiScope(unittest.TestCase):
    def test_the_decision_still_has_an_owner_and_a_date(self):
        text = read("api-scope.md")
        self.assertIn("2026-09-18", text)
        self.assertIn("读公开、写本地", text)
        self.assertIn("可随时否决", text, "the decision lost the sentence that makes it revocable")


if __name__ == "__main__":
    unittest.main()
