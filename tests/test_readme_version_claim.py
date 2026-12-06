"""The README says which version `main` is. Nothing checked that.

`tools/version_gate.py` reads `pyproject.toml`, `server.json` and
`__init__.py`; `tools/check_doc_facts.py` counts tests, checks and cases.
Neither of them reads the sentence a visitor sees first, so on 2026-12-06 the
README still said `main` is 0.5.6 while all four machine-readable sources said
0.5.8 -- green CI, wrong sentence. This test is the missing reader.

It asserts agreement, not a particular number: bump the version and the README
must be bumped with it.
"""

import os
import re
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _read(name):
    with open(os.path.join(_REPO, name), encoding="utf-8") as f:
        return f.read()


def _pyproject_version():
    try:
        import tomllib
    except ImportError:  # py3.10
        import tomli as tomllib
    with open(os.path.join(_REPO, "pyproject.toml"), "rb") as f:
        return tomllib.load(f)["project"]["version"]


class TestReadmeVersionClaim(unittest.TestCase):
    def setUp(self):
        self.version = _pyproject_version()

    def test_the_english_readme_says_the_same_version(self):
        m = re.search(r"`main` is \*\*(\d+\.\d+\.\d+)\*\*", _read("README.md"))
        self.assertIsNotNone(m, "README.md lost its '`main` is **x.y.z**' sentence")
        self.assertEqual(m.group(1), self.version,
                         "README.md says main is %s, pyproject says %s" % (m.group(1), self.version))

    def test_the_one_line_banner_says_the_same_version(self):
        if not os.path.exists(os.path.join(_REPO, "README.en.md")):
            # The sdist ships README.md (pyproject `readme =`) and not the English
            # mirror. Running from an unpacked archive is a supported way to run
            # this suite, so the banner assertion applies to the source tree only.
            self.skipTest("README.en.md is not part of the sdist")
        text = _read("README.en.md")
        m = re.search(r"reference implementation v(\d+\.\d+\.\d+)", text)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), self.version)

    def test_the_chinese_heading_says_the_same_version(self):
        text = _read("README.md")
        m = re.search(r"UIBC Core \u53c2\u8003\u5b9e\u73b0 v(\d+\.\d+\.\d+)", text)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), self.version)

    def test_the_readme_does_not_claim_the_pypi_number_is_the_tree_number(self):
        # The tree and PyPI diverged at 0.5.7: built and pinned, never uploaded.
        # A sentence that says "PyPI carries <the tree version>" would be false.
        text = _read("README.md")
        self.assertNotIn("PyPI carries **%s**" % self.version, text)


if __name__ == "__main__":
    unittest.main()