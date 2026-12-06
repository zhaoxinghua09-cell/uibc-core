import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import refusal_receipt as rr  # noqa: E402


BASE = bytes(range(64))


class Differences(unittest.TestCase):
    def test_one_flipped_byte_is_named_by_offset(self):
        a = BASE
        b = bytearray(BASE)
        b[17] ^= 0xFF
        d = rr.first_difference(a, bytes(b))
        self.assertEqual(d["first_difference_offset"], 17)
        self.assertEqual(d["differing_bytes"], 1)

    def test_truncation_reports_the_short_end_and_the_missing_tail(self):
        d = rr.first_difference(BASE, BASE[:-5])
        self.assertEqual(d["first_difference_offset"], 59)
        self.assertEqual(d["differing_bytes"], 5)

    def test_identical_bytes_have_no_offset(self):
        d = rr.first_difference(BASE, BASE)
        self.assertIsNone(d["first_difference_offset"])
        self.assertEqual(d["differing_bytes"], 0)


class Completeness(unittest.TestCase):
    def test_a_receipt_with_equal_digests_is_flagged(self):
        f = rr.facts("S4", "files/a.whl", rr.hashlib.sha256(BASE).hexdigest(), BASE, BASE)
        self.assertIn("expected_sha256==actual_sha256 (nothing was refused)", rr.complete(f))

    def test_missing_offset_is_reported_not_defaulted(self):
        f = rr.facts("S4", "files/a.whl", "ab" * 32, BASE + b"x", BASE)
        f["first_difference_offset"] = None
        self.assertIn("first_difference_offset", rr.complete(f))


class Recompute(unittest.TestCase):
    def _receipt(self):
        b = bytearray(BASE)
        b[3] ^= 0x01
        return rr.facts("S4", "files/a.whl", rr.hashlib.sha256(BASE).hexdigest(),
                        bytes(b), BASE), bytes(b)

    def test_same_bytes_recompute(self):
        r, broken = self._receipt()
        self.assertTrue(rr.recompute(r, BASE, broken)["holds"])

    def test_a_claim_that_the_bytes_do_not_support_is_caught(self):
        r, broken = self._receipt()
        r["actual_sha256"] = "00" * 32
        out = rr.recompute(r, BASE, broken)
        self.assertFalse(out["holds"])
        self.assertIn("actual_sha256", out["differences"])


class Capture(unittest.TestCase):
    def test_cli_refusal_is_paired_with_bytes_we_hash_ourselves(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            original = tmp / "a.whl"
            original.write_bytes(BASE)
            pkg = tmp / "pkg"
            (pkg / "evidence" / "files").mkdir(parents=True)
            broken = pkg / "evidence" / "files" / "a.whl"
            bad = bytearray(BASE)
            bad[40] ^= 0x80
            broken.write_bytes(bytes(bad))
            (pkg / "evidence" / "index.json").write_text(json.dumps({"entries": [{
                "path": "files/a.whl",
                "content_hash": rr.hashlib.sha256(BASE).hexdigest()}]}))
            cli = tmp / "uibc"
            cli.write_text(
                "import json\n"
                "print(json.dumps({'result': 'FAIL', 'checks': [\n"
                "  {'id': 'S4', 'name': 'evidence integrity', 'result': 'FAIL',\n"
                "   'detail': '1 entries checked; hash mismatch on files/a.whl'}]}))\n"
                "raise SystemExit(1)\n")
            f = rr.capture([sys.executable, str(cli)], pkg, tmp / "pub", original, broken)
            self.assertEqual(f["missing"], [])
            self.assertEqual(f["check"], "S4")
            self.assertEqual(f["first_difference_offset"], 40)
            self.assertEqual(f["cli_exit"], 1)

    def test_cli_that_prints_nothing_is_cannot_judge_not_a_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            original = tmp / "a.whl"
            original.write_bytes(BASE)
            pkg = tmp / "pkg"
            (pkg / "evidence").mkdir(parents=True)
            (pkg / "evidence" / "index.json").write_text('{"entries": []}')
            cli = tmp / "uibc"
            cli.write_text("raise SystemExit(3)\n")
            f = rr.capture([sys.executable, str(cli)], pkg, tmp / "pub", original, original)
            self.assertIn("error", f)


if __name__ == "__main__":
    unittest.main()
