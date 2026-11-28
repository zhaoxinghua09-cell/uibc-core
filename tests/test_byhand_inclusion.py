"""The hand-written third check must keep agreeing with the vector table.

`tools/check_inclusion_byhand.py` does not import `uibc_core` and does not run
the Node reader: it decodes CBOR by hand and folds the tree with `hashlib` alone.
If it ever stops confirming the four `OK` cases, or starts confirming a case
that the table refuses for its inclusion proof, the vectors and the written rule
have drifted apart.
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "check_inclusion_byhand.py")


class TestByHand(unittest.TestCase):
    def test_the_tool_runs_and_confirms_the_ok_cases(self):
        out = subprocess.run([sys.executable, TOOL, "--json"], cwd=ROOT,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        doc = json.loads(out.stdout)
        self.assertEqual(doc["problems"], [])
        self.assertEqual(sorted(doc["ok_cases"]),
                         sorted(["ok-one-leaf", "ok-three-first", "ok-three-middle", "ok-three-last"]))
        self.assertGreaterEqual(doc["checked"], 10)

    def test_it_skips_the_cases_it_cannot_judge_instead_of_guessing(self):
        out = subprocess.run([sys.executable, TOOL, "--json"], cwd=ROOT,
                             capture_output=True, text=True, timeout=120)
        doc = json.loads(out.stdout)
        skipped = [r["id"] for r in doc["rows"] if r["outcome"] != "CHECKED"]
        for cid in ("no-vdp", "vdp-not-cbor", "vdp-five-elements", "v1-receipt"):
            self.assertIn(cid, skipped)


if __name__ == "__main__":
    unittest.main()
