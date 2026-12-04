"""The subset planner must not be able to flatter itself."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gate_plan as gp  # noqa: E402

TESTS = {
    "test_alpha.py": "import uibc_core.alpha\n",
    "test_beta.py": "from uibc_core import beta\n",
    "test_gamma.py": "nothing here\n",
}


class TestGatePlan(unittest.TestCase):
    def test_a_changed_module_selects_the_tests_that_name_it(self) -> None:
        p = gp.plan(["uibc_core/alpha.py"], TESTS)
        self.assertEqual(p["selected"], ["test_alpha.py"])

    def test_a_changed_test_selects_itself(self) -> None:
        p = gp.plan(["tests/test_gamma.py"], TESTS)
        self.assertEqual(p["selected"], ["test_gamma.py"])

    def test_a_path_nobody_mentions_is_listed_rather_than_dropped(self) -> None:
        p = gp.plan(["docs/never-mentioned-anywhere.md"], TESTS)
        self.assertEqual(p["selected"], [])
        self.assertEqual(p["unmatched"], ["docs/never-mentioned-anywhere.md"])

    def test_a_partial_match_on_a_longer_name_is_not_a_match(self) -> None:
        # `alpha` must not select a test that only mentions `alphabet`.
        p = gp.plan(["uibc_core/alpha.py"], {"test_x.py": "import alphabet\n"})
        self.assertEqual(p["selected"], [])

    def test_the_ratio_is_of_all_tests_not_of_the_selected_ones(self) -> None:
        p = gp.plan(["uibc_core/alpha.py"], TESTS)
        self.assertAlmostEqual(p["ratio"], 1 / 3, places=3)

    def test_the_page_states_that_it_is_not_a_gate(self) -> None:
        page = gp.render(gp.plan(["uibc_core/alpha.py"], TESTS))
        self.assertIn("not decide anything", page)
        self.assertIn("not proof of coverage", page)


if __name__ == "__main__":
    unittest.main()
