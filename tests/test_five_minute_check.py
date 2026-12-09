"""Seven items, seven readings -- not seven files.

`governance/five-minute.json` is written by the tool (`--write`) and read by
`tools/adoption_report.py`; these cases keep the two of them honest about the
same four items that used to be "present, not run".

The run below deliberately does **not** write the tracked file: every run
produces different timings, the file is inside the outsider receipt's tree
digest, and a test that rewrites it turns "the receipt matches this commit"
into a lie on every machine that runs the suite.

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
        proc = subprocess.run([sys.executable, TOOL, "--json"], cwd=ROOT, env=_env(),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=900)
        cls.rc = proc.returncode
        cls.out = proc.stdout + proc.stderr
        cls.state = json.loads(cls.out[cls.out.index("{"):])
        with open(STATE, encoding="utf-8") as fh:
            cls.recorded = json.load(fh)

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
        # the recorded file must agree with what the tool says today, field by
        # field, or the claim in ADOPTION-FUNNEL.md is one run out of date
        for key in ("items_present", "items_run", "items_failed", "items_skipped"):
            self.assertEqual(self.recorded[key], self.state[key], key)
        self.assertEqual({r["id"]: r["status"] for r in self.recorded["rows"]},
                         {r["id"]: r["status"] for r in self.state["rows"]})
        # F2's note is now conditional: measured in a browser when the record matches the
        # page, the caveat when it does not. Either way the tracked file has to agree with
        # what the tool says today -- pinning a phrase would pin yesterday's state.
        self.assertEqual(self.recorded["note"], self.state["note"])

    def test_a_plain_run_leaves_the_tracked_file_alone(self):
        # Writing is opt-in, so the suite cannot move the tree the receipt
        # covers. If this flips, test_outsider_rerun goes red on every machine
        # that runs the suite -- which is exactly what happened on 2026-12-09.
        before = open(STATE, "rb").read()
        proc = subprocess.run([sys.executable, TOOL], cwd=ROOT, env=_env(),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=900)
        self.assertEqual(0, proc.returncode, proc.stdout[-2000:] + proc.stderr[-2000:])
        self.assertEqual(before, open(STATE, "rb").read())


if __name__ == "__main__":
    unittest.main()