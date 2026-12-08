"""What `uibc demo` leaves behind must verify the way the demo says it will.

Until 2026-12-08 the demo tampered the package in place and then printed
"Try it yourself: verify <pkg> (no key needed - the seal is public)". Running
that command returned exit 1 with "Violations were detected" -- the verifier was
right and the hint was wrong, which on the five-minute path reads as "this tool
does not work on its own demo".

These four tests pin the three artefacts the closing lines name: the pristine
package PASSes, the tampered copy FAILs for the tamper, and the forged copy FAILs
only when the owner's key is pinned.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def run_demo():
    from uibc_core.cli import main

    buf = io.StringIO()
    old = sys.argv
    try:
        sys.argv = ["uibc", "demo"]
        with contextlib.redirect_stdout(buf):
            main()
    finally:
        sys.argv = old
    return buf.getvalue()


class DemoArtefacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_demo()
        # The closing block names three paths; each line starts PASS or FAIL.
        cls.paths = re.findall(r"^  (PASS|FAIL)  python -m uibc_core\.cli verify (\S+)",
                               cls.out, re.M)
        cls.pristine = re.search(r"^  PASS  python -m uibc_core\.cli verify (\S+)", cls.out, re.M)
        cls.tampered = re.search(r"^  FAIL  python -m uibc_core\.cli verify (\S+)   \(a line", cls.out, re.M)
        cls.forge = re.search(r"^  FAIL  python -m uibc_core\.cli verify (\S+) --pubkey", cls.out, re.M)

    def test_the_closing_block_names_three_directories(self):
        self.assertTrue(self.pristine, self.out[-600:])
        self.assertTrue(self.tampered, self.out[-600:])
        self.assertTrue(self.forge, self.out[-600:])
        self.assertEqual([v for v, _ in self.paths], ["PASS", "FAIL", "FAIL"])

    def test_they_are_three_distinct_directories(self):
        three = {self.pristine.group(1), self.tampered.group(1), self.forge.group(1)}
        self.assertEqual(len(three), 3, three)

    def test_the_pristine_package_passes_with_no_key(self):
        from uibc_core.verify import verify

        r = verify(self.pristine.group(1))
        self.assertEqual(r["result"], "PASS", r)

    def test_the_tampered_copy_fails(self):
        from uibc_core.verify import verify

        r = verify(self.tampered.group(1))
        self.assertEqual(r["result"], "FAIL", r)

    def test_the_forged_copy_fails_only_when_pinned(self):
        from uibc_core.verify import verify
        from uibc_core.cli import _load_pubkey

        base = os.path.dirname(self.pristine.group(1))
        pub = os.path.join(base, "owner.key.pub")
        self.assertTrue(os.path.exists(pub), pub)
        self.assertEqual(verify(self.forge.group(1))["result"], "PASS")
        self.assertEqual(verify(self.forge.group(1), pubkey=_load_pubkey(pub))["result"], "FAIL")


if __name__ == "__main__":
    unittest.main()