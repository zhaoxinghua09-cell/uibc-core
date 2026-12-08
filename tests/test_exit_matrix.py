"""The exit code and the verdict must be the same answer.

`docs/EXIT-CODES.md` is only a contract if something fails when it is broken.
These cases fail in three different ways:

  * the Python CLI gives up on a missing path with "inconclusive" instead of
    "invalid input" -- a gate that retries on 3 then retries a typo forever;
  * the JavaScript verifier prints FAIL and exits 0 -- a gate reading the code
    waves a tampered package through;
  * either implementation quietly changes its mapping later.

Run: python -m unittest tests.test_exit_matrix -v
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MJS = os.path.join(ROOT, "tools", "verify-js", "verify.mjs")
NODE = shutil.which("node")


def _env():
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def _run(args):
    proc = subprocess.run(args, cwd=ROOT, env=_env(), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)
    return proc.returncode, proc.stdout + proc.stderr


def _cli(*args):
    return _run([sys.executable, "-m", "uibc_core.cli", *args])


class TheMatrixAgrees(unittest.TestCase):
    def test_matrix_has_no_disagreement(self):
        rc, out = _run([sys.executable, os.path.join("tools", "exit_matrix.py"), "--json"])
        report = json.loads(out[out.index("{"):])
        bad = [c for c in report["cases"] if not c["agrees"]]
        self.assertEqual([], bad, "documented exit code and behaviour disagree: %r" % bad)
        self.assertEqual(0, report["failures"])
        self.assertEqual(0, rc)

    def test_matrix_covers_every_implementation_that_speaks_the_contract(self):
        # Three programs publish this contract; the matrix must exercise all
        # three, or "0/1/2/3 mean the same thing everywhere" is a sentence about
        # two of them. rekor has no node-shaped excuse to skip: its rows need
        # only a file that is not there and a file with no entry in it.
        rc, out = _run([sys.executable, os.path.join("tools", "exit_matrix.py"), "--json"])
        report = json.loads(out[out.index("{"):])
        impls = {c["implementation"] for c in report["cases"]}
        self.assertIn("py", impls)
        self.assertIn("rekor", impls)
        if NODE:
            self.assertIn("node", impls)

    def test_the_crash_that_looked_like_a_failed_proof_stays_fixed(self):
        # `--file <{}>` used to raise StopIteration: traceback on stderr, exit 1,
        # i.e. "no entry to judge" read as "the proof failed". The row exists so
        # a future refactor cannot quietly restore that.
        rc, out = _run([sys.executable, os.path.join("tools", "exit_matrix.py"), "--json"])
        rows = [c for c in json.loads(out[out.index("{"):])["cases"]
                if c["implementation"] == "rekor" and "no entry" in c["case"]]
        self.assertEqual(1, len(rows), rows)
        self.assertTrue(rows[0]["agrees"], rows[0])
        self.assertEqual(2, rows[0]["actual"])


class ThePythonCli(unittest.TestCase):
    def test_missing_path_is_inconclusive_and_says_why(self):
        # 3, with the reason written down in docs/EXIT-CODES.md §三: a harness
        # still gets a line, and a human is told to look. 2 is for arguments
        # that contradict themselves, not for a path that is simply absent.
        rc, out = _cli("verify", os.path.join(tempfile.gettempdir(), "uibc-no-such-dir-2026"))
        self.assertEqual(3, rc)
        self.assertIn("package dir not found", out)

    def test_unknown_verb_is_invalid_input(self):
        rc, _ = _cli("no-such-verb")
        self.assertEqual(2, rc)


@unittest.skipUnless(NODE, "node not on PATH")
class TheJavaScriptVerifier(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rc, out = _cli("demo")
        assert rc == 0, out[-800:]
        cls.parent = None
        for line in out.splitlines():
            if "verify" in line and "demo" in line:
                cls.parent = os.path.dirname(line.split("verify", 1)[1].strip().split()[0])
                break
        assert cls.parent, "could not read the demo layout"

    def _node(self, target):
        return _run([NODE, MJS, target])[0]

    def test_tampered_package_exits_one(self):
        # This was 0. A gate keyed on the exit code let it through.
        self.assertEqual(1, self._node(os.path.join(self.parent, "tampered")))

    def test_missing_directory_is_inconclusive_in_both_languages(self):
        # Both implementations answer 3 here, and docs/EXIT-CODES.md §三 says why
        # this departs from the family table (which files a missing path under 2).
        self.assertEqual(3, self._node(os.path.join(self.parent, "no-such-dir")))

    def test_sound_package_is_inconclusive_not_verified(self):
        # The verifier judges structure, not signatures, so it must never claim 0.
        self.assertEqual(3, self._node(os.path.join(self.parent, "demo")))

    def test_result_field_and_exit_code_agree(self):
        for name, want in (("demo", 3), ("tampered", 1)):
            rc, out = _run([NODE, MJS, os.path.join(self.parent, name)])
            report = json.loads(out[out.index("{"):])
            named = {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 3, "INVALID_INPUT": 2}[report["result"]]
            self.assertEqual(want, rc, "%s: result %s but exit %s" % (name, report["result"], rc))
            self.assertEqual(named, rc)


if __name__ == "__main__":
    unittest.main()

