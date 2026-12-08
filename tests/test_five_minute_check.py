"""Seven items, seven readings -- not seven files.

`governance/five-minute.json` is written by the tool and read by
`tools/adoption_report.py`; these cases keep the two of them honest about the
same four items that used to be "present, not run".

Run: python -m unittest tests.test_five_minute_check -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "governance", "five-minute.json")
TOOL = os.path.join(ROOT, "tools", "five_minute_check.py")


def _env():
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


class TheSevenItems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proc = subprocess.run([sys.executable, TOOL], cwd=ROOT, env=_env(),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=900)
        cls.rc = proc.returncode
        cls.out = proc.stdout + proc.stderr
        with open(STATE, encoding="utf-8") as fh:
            cls.state = json.load(fh)

    def test_tool_exits_zero_only_when_every_item_passed(self):
        if self.rc != 0:
            self.fail("five-minute check failed:\n" + self.out[-3000:])

    def test_all_seven_items_carry_a_reading(self):
        rows = self.state["rows"]
        self.assertEqual(7, len(rows))
        for row in rows:
            self.assertIn(row["status"], {"PASS", "FAIL", "SKIP"}, row)
            self.assertIsNotNone(row["seconds"], row)
            self.assertTrue(row["detail"], row)

    def test_f2_says_the_page_was_not_opened(self):
        # The one item a script cannot honestly claim. If this note ever
        # disappears, somebody has started counting a headless run as a browser.
        f2 = [r for r in self.state["rows"] if r["id"] == "F2"][0]
        if f2["status"] == "SKIP":
            self.skipTest("node not on PATH")
        self.assertIn("not", f2["detail"]["note"])
        self.assertIn("browser", f2["detail"]["note"])

    def test_state_file_matches_this_run(self):
        self.assertEqual(self.state["items_present"], 7)
        self.assertEqual(self.state["items_run"] + self.state["items_failed"]
                         + self.state["items_skipped"], 7)


if __name__ == "__main__":
    unittest.main()