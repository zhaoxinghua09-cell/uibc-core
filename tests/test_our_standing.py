"""Tests for tools/our_standing.py.

The page exists to stop a specific failure: a "we are the best" answer assembled
out of rows that only contain our own numbers. So the tests pin that the rows
where the peer is ahead actually exist, that the unmeasured row is called
unmeasured, and that the zero on independent runs is not laundered into a win.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import our_standing as st  # noqa: E402


class TestTheAnswer(unittest.TestCase):
    def test_the_page_says_where_its_count_came_from(self) -> None:
        page = (ROOT / "docs" / "OUR-STANDING.md").read_text(encoding="utf-8")
        self.assertIn("counted by the formula, recomputed from the receipts and the two logs", page)
        self.assertIn("agrees_with_the_formula", page)

    def test_the_json_carries_the_formula_verdict(self) -> None:
        doc = json.loads((ROOT / "docs" / "our-standing.json").read_text(encoding="utf-8"))
        cf = doc["ours"]["independent_data"]["count_formula"]
        self.assertIs(cf["agrees"], True)
        self.assertEqual(cf["status"], "agrees_with_the_formula")
        self.assertEqual(cf["counted"], cf["claimed_counted"])

    def test_the_answer_is_no(self) -> None:
        doc = st.build()
        self.assertTrue(doc["answer"].startswith("no"), doc["answer"])

    def test_the_peer_is_ahead_on_at_least_the_four_foundational_axes(self) -> None:
        doc = st.build()
        behind = [row["axis"] for row in doc["axes"] if row["verdict"] == "behind"]
        self.assertGreaterEqual(len(behind), 4, behind)
        for axis in ("spec standing", "independent third-party runs",
                     "public verifier a stranger can use", "verifier languages"):
            self.assertIn(axis, behind)

    def test_unmeasured_is_not_counted_as_ahead(self) -> None:
        doc = st.build()
        rows = {row["axis"]: row["verdict"] for row in doc["axes"]}
        self.assertEqual(rows["mutation of admitted input (false-positive direction)"], "unmeasured")
        self.assertEqual(doc["counts"].get("unmeasured"), 1)

    def test_independent_runs_stay_zero_whatever_the_receipt_count(self) -> None:
        doc = st.build()
        self.assertEqual(doc["ours"]["independent_data"]["independent_party_runs"], 0)
        self.assertGreaterEqual(doc["ours"]["independent_data"]["self_run_receipts"], 1)

    def test_the_ruler_row_is_labelled_as_ours(self) -> None:
        doc = st.build()
        row = {r["axis"]: r for r in doc["axes"]}["the 4-item file-name ruler (CI / corpus / entry / sums)"]
        self.assertEqual(row["verdict"], "tie")
        self.assertIn("written here", row["why_it_matters"])

    def test_test_function_count_matches_the_evidence_index_definition(self) -> None:
        doc = st.build()
        self.assertEqual(doc["ours"]["test_functions"], st._count_test_functions())
        index = (ROOT / "docs" / "EVIDENCE-INDEX.md").read_text(encoding="utf-8")
        self.assertIn("**测试套件：%d 个用例**" % doc["ours"]["test_functions"], index)

    def test_the_page_on_disk_matches_a_fresh_build(self) -> None:
        doc = st.build()
        self.assertEqual(json.loads(st.JSON_OUT.read_text(encoding="utf-8")), doc)
        self.assertEqual(st.MD_OUT.read_text(encoding="utf-8"), st.render_md(doc))


if __name__ == "__main__":
    unittest.main()

    def test_the_page_says_where_its_count_came_from(self) -> None:
        page = (ROOT / "docs" / "OUR-STANDING.md").read_text(encoding="utf-8")
        self.assertIn("counted by the formula, recomputed from the receipts and the two logs", page)
        self.assertIn("agrees_with_the_formula", page)

    def test_the_json_carries_the_formula_verdict(self) -> None:
        doc = json.loads((ROOT / "docs" / "our-standing.json").read_text(encoding="utf-8"))
        cf = doc["ours"]["independent_data"]["count_formula"]
        self.assertIs(cf["agrees"], True)
        self.assertEqual(cf["status"], "agrees_with_the_formula")
        self.assertEqual(cf["counted"], cf["claimed_counted"])


if __name__ == "__main__":
    unittest.main()
