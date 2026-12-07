"""docs/CONTROLS.md is a claim about the repository, so it is checked like one.

The page lists every place something is deliberately broken and required to go
red. A page like that rots the moment a step is renamed: the list keeps claiming
a control that no longer exists, and a reader who trusts it is worse off than a
reader who has no list at all.

So the page is parsed, and each row must still find its exact string in the file
it names. This does not prove the control fires - that is what the control's own
demonstration does - it proves the page is not describing a repository that has
moved on.
"""
import os
import re
import unittest

import pytest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_PAGE = os.path.join(_REPO, "docs", "CONTROLS.md")
_CI = os.path.join(_REPO, ".github", "workflows", "ci.yml")

# The sdist carries the package and the tests, not the workflows or every docs
# page. Measuring the page from an archive that never held it would report a
# missing control where the truth is a missing file - the same mistake that put
# 'sdist-self-check' red on 2026-12-07 with this file newly added.
if not (os.path.exists(_PAGE) and os.path.exists(_CI)):
    pytest.skip("the controls page or the workflow is not in this tree (sdist)",
                allow_module_level=True)

_ROW = re.compile(r"^\|\s*(\d+)\s*\|(.+?)\|(.+?)\|(.+?)\|(.+?)\|\s*$")


def rows():
    with open(_PAGE, encoding="utf-8") as fh:
        text = fh.read()
    begin = text.index("<!-- controls: begin -->")
    end = text.index("<!-- controls: end -->")
    out = []
    for line in text[begin:end].splitlines():
        m = _ROW.match(line.strip())
        if not m:
            continue
        num, fact, where, string, must = (g.strip() for g in m.groups())
        out.append({"n": int(num), "fact": fact, "where": where.strip("`"),
                    "string": string.strip("`"), "must": must})
    return out


class TestControlsAreReal(unittest.TestCase):
    def test_the_page_parses_and_is_not_empty(self):
        rs = rows()
        self.assertGreaterEqual(len(rs), 6, rs)
        self.assertEqual([r["n"] for r in rs], list(range(1, len(rs) + 1)),
                         "rows must be numbered 1..n with no gaps")

    def test_every_row_still_finds_its_string(self):
        missing = []
        for r in rows():
            path = os.path.join(_REPO, r["where"])
            if not os.path.exists(path):
                missing.append("%d: %s does not exist" % (r["n"], r["where"]))
                continue
            with open(path, encoding="utf-8") as fh:
                body = fh.read()
            if r["string"] not in body:
                missing.append("%d: %r is not in %s" % (r["n"], r["string"], r["where"]))
        self.assertEqual(missing, [], "the page names controls that are gone: %s" % missing)

    def test_the_page_says_what_this_mechanism_does_not_cover(self):
        """A page of controls without a list of limits reads as a completeness claim.

        The section is required, has to carry at least four items, and each item has
        to say enough to be argued with - a placeholder bullet is how a limits section
        turns into decoration. Two of the items must point at a file, so a reader can
        go and check the gap instead of taking it on faith.
        """
        with open(_PAGE, encoding="utf-8") as fh:
            text = fh.read()
        heading = "## What this mechanism does not cover"
        self.assertIn(heading, text, "the page lost its limits section")
        section = text.split(heading, 1)[1]
        for stop in ("\n## ", "\n<!-- controls: end -->"):
            if stop in section:
                section = section.split(stop, 1)[0]
        # Bullets wrap: a limit that fits in one line cannot say much, so join the
        # continuation lines before measuring length. Counting lines instead of items
        # is how a limits section passes while saying nothing.
        bullets, current = [], None
        for line in section.splitlines():
            if line.strip().startswith("- **"):
                if current:
                    bullets.append(current)
                current = line.strip()
            elif current and line.startswith("  ") and line.strip():
                current += " " + line.strip()
            elif current:
                bullets.append(current)
                current = None
        if current:
            bullets.append(current)
        self.assertGreaterEqual(len(bullets), 4, bullets)
        short = [b[:60] for b in bullets if len(b) < 100]
        self.assertEqual(short, [], "these limit items say too little to be argued with: %s" % short)
        withfile = [b for b in bullets if ".md" in b or ".patch" in b or ".json" in b]
        self.assertGreaterEqual(len(withfile), 2,
                                "no limit item points at a file a reader could check")
        # Named limits, not just a count: a section that keeps four items but drops the
        # uncomfortable one has improved its own scorecard, which is the failure this
        # whole page exists to prevent.
        for word in ("mutation runner", "assertion coverage", "by accident",
                     "independent_party_runs", "proposal, not a control"):
            self.assertIn(word, section, "the limits section no longer names %r" % word)

    def test_every_inline_control_still_demands_a_failure(self):
        """A control that no longer insists on a red run is just a step.

        Written against the name pattern rather than a list of two names: on
        2026-12-07 a third and a fourth negative control were added, and a guard
        that names its subjects silently covers fewer of them each time one is
        added. Every step called "Negative control (...)" must fence the run with
        `if python -m pytest` and exit non-zero when it passes.
        """
        with open(os.path.join(_REPO, ".github", "workflows", "ci.yml"),
                  encoding="utf-8") as fh:
            ci = fh.read()
        names = re.findall(r"- name: (Negative control \([^)]*\))", ci)
        self.assertGreaterEqual(len(names), 4, names)
        for name in names:
            start = ci.index(name)
            block = ci[start:start + 1600]
            self.assertIn("if python -m pytest", block,
                          "%s no longer guards a failing run" % name)
            self.assertIn("exit 1", block, "%s no longer exits non-zero" % name)
            self.assertIn("exit 1", block,
                          "%s no longer turns a green run into a red one" % name)

