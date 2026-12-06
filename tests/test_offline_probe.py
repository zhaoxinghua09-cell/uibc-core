import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import offline_probe as op  # noqa: E402


def r(exit_code, output=""):
    return {"exit": exit_code, "output": output}


class Classification(unittest.TestCase):
    def test_refusal_with_network_gone_is_the_only_pass(self):
        v = op.classify(r(0, "PASS"), r(1, "FAIL: hash mismatch"), "FAIL")
        self.assertEqual(v["verdict"], "REFUSES_OFFLINE")

    def test_a_broken_copy_that_verifies_is_the_dangerous_case(self):
        v = op.classify(r(0, "PASS"), r(0, "PASS"), "FAIL")
        self.assertEqual(v["verdict"], "NOT_REFUSED")

    def test_infrastructure_death_is_not_a_refusal(self):
        v = op.classify(r(0, "PASS"), r(1, "FAIL: TUFError: Failed to refresh TUF metadata"), "FAIL")
        self.assertEqual(v["verdict"], "CANNOT_JUDGE")
        self.assertIn("TUF", v["why"])

    def test_broken_clean_run_makes_the_row_unjudgeable(self):
        v = op.classify(r(1, "PASS"), r(1, "FAIL"), "FAIL")
        self.assertEqual(v["verdict"], "CANNOT_JUDGE")

    def test_non_zero_without_marker_and_without_infra_is_its_own_bucket(self):
        v = op.classify(r(0, "PASS"), r(2, "something else"), "FAIL")
        self.assertEqual(v["verdict"], "REJECTED_WRONG_WORDS")


class Measurement(unittest.TestCase):
    def test_measure_records_every_row_and_keeps_the_empty_buckets(self):
        spec = [
            {"subject": "ours", "clean": [sys.executable, "-c", "print('PASS')"],
             "broken": [sys.executable, "-c", "print('FAIL: mismatch');raise SystemExit(1)"],
             "refusal_marker": "FAIL"},
            {"subject": "theirs", "clean": [sys.executable, "-c", "print('PASS')"],
             "broken": [sys.executable, "-c", "print('FAIL: TUFError');raise SystemExit(1)"],
             "refusal_marker": "FAIL"},
        ]
        v = op.measure(spec, 60)
        self.assertEqual(v["refuses_offline"], ["ours"])
        self.assertEqual(v["cannot_judge"], ["theirs"])
        self.assertEqual(v["not_refused"], [])
        self.assertIn("theirs", op.render(v))


if __name__ == "__main__":
    unittest.main()
