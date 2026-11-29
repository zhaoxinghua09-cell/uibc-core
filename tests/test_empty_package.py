"""A package that declares zero entries is refused at step 1, in both readers.

The document said "a package with `count = 0` is refused at step 1" before the
code did: `/2` refused it later, by throwing out of `registered_value`, and `/1`
did not refuse it at all — the Python reader computed a root over an empty list
and reported a mismatch against the receipt, while the Node reader threw "count
must be a positive int". Three behaviours for one input is exactly the
two-reader divergence these tests exist to prevent, so the rule now sits at
step 1 in `uibc_core/profile.py`, `uibc_core/profile2.py`,
`tools/verify-js/profile.mjs` and `tools/verify-js/profile2.mjs`, and this test
pins all four.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)

from uibc_core import profile, profile2  # noqa: E402

RECEIPT = b"\xa1\x00"  # any bytes: the refusal must come before the receipt is read


def _empty_package(root: str) -> str:
    os.makedirs(os.path.join(root, "evidence"), exist_ok=True)
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"agent_id": "empty-agent", "profile": profile.PROFILE_ID}, fh)
    with open(os.path.join(root, "evidence", "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"entries": []}, fh)
    return root


class TestEmptyPackage(unittest.TestCase):
    def test_v1_refuses_at_step_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = _empty_package(os.path.join(tmp, "pkg"))
            res = profile.verify(pkg, RECEIPT)
        self.assertEqual(res["verdict"], profile.FAIL_MALFORMED)
        self.assertEqual(len(res["steps"]), 1)
        self.assertEqual(res["steps"][0]["step"], 1)
        self.assertIn("zero entries", res["steps"][0]["detail"])

    def test_v2_refuses_at_step_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = _empty_package(os.path.join(tmp, "pkg"))
            res = profile2.verify(pkg, RECEIPT)
        self.assertEqual(res["verdict"], profile2.FAIL_MALFORMED)
        self.assertEqual(len(res["steps"]), 1)
        self.assertEqual(res["steps"][0]["step"], 1)

    def test_registered_value_rejects_zero_entries(self):
        for mod in (profile, profile2):
            with self.assertRaises(ValueError, msg=mod.__name__):
                mod.registered_value("0" * 64, 0, "empty-agent")

    def test_node_readers_refuse_the_same_way(self):
        try:
            subprocess.run(["node", "--version"], capture_output=True, check=True)
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            self.skipTest("node not on PATH: %s" % exc)
        receipt = os.path.join(_REPO, "conformance", "profile2", "cases", "ok-one-leaf.cose")
        with tempfile.TemporaryDirectory() as tmp:
            pkg = _empty_package(os.path.join(tmp, "pkg"))
            for script in ("profile.mjs", "profile2.mjs"):
                out = subprocess.run(
                    ["node", os.path.join(_REPO, "tools", "verify-js", script),
                     pkg, "--receipt", receipt],
                    capture_output=True, text=True, encoding="utf-8")
                body = out.stdout.strip() or out.stderr.strip()
                try:
                    res = json.loads(body)
                except ValueError:
                    self.fail("%s printed no JSON: %r" % (script, body[:200]))
                self.assertEqual(res["verdict"], "FAIL_MALFORMED", script)
                self.assertEqual(res["steps"][0]["step"], 1, script)
                self.assertIn("zero entries", res["steps"][0]["detail"], script)


if __name__ == "__main__":
    unittest.main()
