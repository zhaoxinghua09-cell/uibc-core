"""Tests for tools/ccs_detached_sig_crossrun.py — the ccs `detached-sig-v1` slice.

These pin the four normative outcomes and, more importantly, the two things a
cheap verifier gets wrong: it mistakes ERROR for FAIL, and it decides tamper by
looking at structure instead of at the signature.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_detached_sig_crossrun as cross  # noqa: E402

VENDOR = ROOT / "docs" / "foreign-vectors" / "ccs-detached-sig-v1"


class TestCorpusBytesAreTheirs(unittest.TestCase):
    def test_manifest_verifies(self) -> None:
        manifest = cross.check_manifest(VENDOR)
        self.assertEqual(manifest["problems"], [])
        self.assertEqual(manifest["pinned_ok"], manifest["pinned_total"])
        self.assertEqual(manifest["pinned_total"], 7)

    def test_their_manifest_does_not_pin_itself(self) -> None:
        self.assertIn("manifest.json", cross.NOT_PINNED)
        self.assertNotIn("manifest.json", json.loads((VENDOR / "manifest.json").read_text())["files"])

    def test_no_stray_files_on_disk(self) -> None:
        pinned = set(json.loads((VENDOR / "manifest.json").read_text())["files"])
        on_disk = {p.name for p in VENDOR.iterdir() if p.is_file()}
        self.assertEqual(sorted(on_disk - pinned), ["PROVENANCE.md", "manifest.json"])


class TestVerdicts(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.result = cross.run(VENDOR)
        cls.by_name = {c["case"]: c for c in cls.result["cases"]}

    def test_all_four_match_their_normative_labels(self) -> None:
        self.assertEqual(self.result["cases_match_expected"], "4/4")
        for case in self.result["cases"]:
            self.assertEqual(case["verdict"], case["expected"], case["case"])

    def test_allow_case_verifies_with_our_ed25519(self) -> None:
        case = self.by_name["detached-allow.json"]
        self.assertTrue(case["signature_verifies"])
        self.assertEqual(case["verdict"], "PASS")

    def test_their_signed_payload_is_canonical_by_our_jcs(self) -> None:
        # If this ever fails, their payload is padded or ordered differently and
        # "sign the string, do not re-canonicalise it" becomes a live difference.
        for name in ("detached-allow.json", "detached-sig-tamper.json", "detached-missing-sig.json"):
            self.assertTrue(self.by_name[name]["payload_is_our_canonical_body"], name)

    def test_payload_tamper_is_detected_by_the_signature(self) -> None:
        case = self.by_name["detached-payload-tamper.json"]
        self.assertFalse(case["payload_parses_as_json"])
        self.assertFalse(case["signature_verifies"])
        self.assertEqual(case["verdict"], "FAIL")

    def test_sig_tamper_leaves_the_payload_untouched(self) -> None:
        self.assertEqual(
            self.by_name["detached-sig-tamper.json"]["payload_sha256"],
            self.by_name["detached-allow.json"]["payload_sha256"],
        )
        self.assertFalse(self.by_name["detached-sig-tamper.json"]["signature_verifies"])

    def test_missing_sidecar_is_error_not_fail(self) -> None:
        # ERROR says "cannot judge"; FAIL says "judged and rejected". Counting
        # ERROR as a rejection would be the same mistake as counting UNKNOWN as PASS.
        case = self.by_name["detached-missing-sig.json"]
        self.assertEqual(case["verdict"], "ERROR")
        self.assertIsNone(case["signature_verifies"])

    def test_key_binding_is_recomputed_not_trusted(self) -> None:
        for case in self.result["cases"]:
            self.assertTrue(case["key_binding_match"], case["case"])
            self.assertTrue(case["fingerprint_full"].startswith(case["fingerprint_declared"]))
            self.assertEqual(case["der_bytes"], 44)  # SubjectPublicKeyInfo, not a bare 32-byte key
            self.assertEqual(case["key_bytes"], 32)  # the tail 32 bytes are the key

    def test_cross_case_control(self) -> None:
        control = self.result["cross_case_control"]
        self.assertTrue(all(control.values()), control)
        self.assertTrue(self.result["cross_case_ok"])


class TestCli(unittest.TestCase):
    def test_cli_writes_the_reading_and_exits_zero(self) -> None:
        out = ROOT / "docs" / "ccs-detached-sig-crossrun.json"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "ccs_detached_sig_crossrun.py")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["cases_match_expected"], "4/4")
        self.assertTrue(data["cross_case_ok"])
        self.assertNotIn(b"\r\n", out.read_bytes())


if __name__ == "__main__":
    unittest.main()
