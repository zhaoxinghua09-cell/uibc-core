import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import identity_witness as iw  # noqa: E402


class Judgement(unittest.TestCase):
    def test_load_bearing_needs_both_halves(self):
        rows = [{"name": "right", "expect": "pass", "exit": 0},
                {"name": "wrong repo", "expect": "fail", "exit": 1}]
        self.assertTrue(iw.judge(rows)["load_bearing"])

    def test_accepting_a_wrong_identity_is_not_load_bearing(self):
        rows = [{"name": "right", "expect": "pass", "exit": 0},
                {"name": "wrong repo", "expect": "fail", "exit": 0}]
        v = iw.judge(rows)
        self.assertFalse(v["load_bearing"])
        self.assertFalse(v["wrong_identities_refused"])

    def test_only_one_side_measured_is_not_a_verdict(self):
        self.assertFalse(iw.judge([{"name": "right", "expect": "pass", "exit": 0}])["load_bearing"])


if __name__ == "__main__":
    unittest.main()
