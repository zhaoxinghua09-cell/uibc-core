"""The standard matrix fails loudly rather than flattering quietly.

The point of these tests is not that the file is valid JSON. It is that the four
things this matrix could lie about are all refused by the checker:

* claiming a body adopted, endorsed or cited UIBC;
* awarding `DIRECT` or `PARTIAL` without evidence **and** a reviewer;
* calling a status verified with no source to open;
* leaving one of the ten requested fields empty.

The last test keeps `docs/STANDARDS-MATRIX.md` a rendering of the JSON instead of
a second copy that drifts.
"""

import copy
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "standards_report.py")


def load_tool():
    spec = importlib.util.spec_from_file_location("standards_report", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TheMatrixCannotFlatter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()
        cls.doc = cls.tool.load()

    def mutated(self, **changes):
        doc = copy.deepcopy(self.doc)
        doc["rows"][0].update(changes)
        return doc

    def test_the_shipped_matrix_has_no_problems(self):
        self.assertEqual(self.tool.problems(self.doc), [])

    def test_no_row_claims_adoption(self):
        doc = self.mutated(capability="This clause was adopted by the working group")
        found = self.tool.problems(doc)
        self.assertTrue(any("claims adoption" in item for item in found), found)

    def test_a_chinese_adoption_claim_is_refused_too(self):
        doc = self.mutated(gap="该条款已被采纳为标准的一部分")
        found = self.tool.problems(doc)
        self.assertTrue(any("claims adoption" in item for item in found), found)

    def test_direct_without_a_reviewer_is_refused(self):
        doc = self.mutated(level="DIRECT", reviewer="unassigned")
        found = self.tool.problems(doc)
        self.assertTrue(any("needs a reviewer" in item for item in found), found)

    def test_partial_without_evidence_is_refused(self):
        doc = self.mutated(level="PARTIAL", evidence="n/a")
        found = self.tool.problems(doc)
        self.assertTrue(any("needs an evidence pointer" in item for item in found), found)

    def test_verified_without_a_source_url_is_refused(self):
        doc = self.mutated(verified=True, source_url="")
        found = self.tool.problems(doc)
        self.assertTrue(any("no source_url" in item for item in found), found)

    def test_an_empty_field_is_refused(self):
        doc = self.mutated(gap="")
        found = self.tool.problems(doc)
        self.assertTrue(any("'gap' is empty" in item for item in found), found)

    def test_an_unknown_level_is_refused(self):
        doc = self.mutated(level="ADOPTED")
        found = self.tool.problems(doc)
        self.assertTrue(any("is not one of" in item for item in found), found)

    def test_the_readings_say_nothing_was_adopted_and_nobody_reviewed(self):
        rd = self.tool.readings(self.doc)
        self.assertEqual(rd["adoption_claims"], 0)
        self.assertEqual(rd["with_reviewer"], 0,
                         "no third party has reviewed these mappings; if that "
                         "changes, change this test in the same commit")
        self.assertGreaterEqual(rd["rows"], 10)

    def test_every_tracked_body_is_represented(self):
        orgs = {row["org"] for row in self.doc["rows"]}
        for expected in ("IETF", "W3C", "NIST", "ISO/IEC", "ITU-T", "LF AI & Data"):
            self.assertIn(expected, orgs)

    def test_the_page_is_the_json_rendered(self):
        page = os.path.join(ROOT, "docs", "STANDARDS-MATRIX.md")
        with open(page, encoding="utf-8") as fh:
            on_disk = fh.read()
        rendered = self.tool.render(self.doc, self.tool.readings(self.doc))
        self.assertEqual(on_disk, rendered,
                         "docs/STANDARDS-MATRIX.md is stale; regenerate it with "
                         "`python tools/standards_report.py --write`")


if __name__ == "__main__":
    unittest.main()