"""A verifier that could not run must not read as an approval."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import ecosystem_verify as ev  # noqa: E402


class TestEcosystemVerify(unittest.TestCase):
    def test_verified(self) -> None:
        self.assertEqual(ev.judge("verified")["verdict"], ev.VERIFIED)

    def test_rejected_carries_the_reason(self) -> None:
        r = ev.judge("rejected", "VerificationError: bad signature")
        self.assertEqual(r["verdict"], ev.FAILED)
        self.assertIn("bad signature", r["reason"])

    def test_absent_is_not_a_failure_but_is_not_a_pass(self) -> None:
        self.assertEqual(ev.judge("absent")["verdict"], ev.NO_ATTESTATION)

    def test_not_installed_cannot_be_judged(self) -> None:
        self.assertEqual(ev.judge(None, "not installed")["verdict"], ev.CANNOT)

    def test_page_names_the_verifier_and_the_blind_spot(self) -> None:
        page = ev.render([{"project": "p", "filename": "f", "publisher": None,
                           "verdict": ev.VERIFIED}], "2026-12-04T00:00:00Z")
        self.assertIn("pypi-attestations", page)
        self.assertIn("What this would miss", page)
        self.assertIn("compromise of that root is", page)


if __name__ == "__main__":
    unittest.main()
