"""The receipt must be refusable: these tests break it on purpose and expect a refusal."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT / "tools"))
import ci_fetch_repro as r  # noqa: E402


class TestTheReceipt(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.receipt = self.tmp / "receipt.json"
        self.dump = self.tmp / "dump.json"
        shutil.copy(r.RECEIPT, self.receipt)
        shutil.copy(r.DUMP, self.dump)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _patch(self, **changes) -> None:
        doc = json.loads(self.receipt.read_text(encoding="utf-8"))
        doc.update(changes)
        self.receipt.write_text(json.dumps(doc), encoding="utf-8")

    def check(self) -> list:
        saved_r, saved_d = r.RECEIPT, r.DUMP
        r.RECEIPT, r.DUMP = self.receipt, self.dump
        try:
            return r.check()
        finally:
            r.RECEIPT, r.DUMP = saved_r, saved_d

    def test_the_shipped_receipt_holds_up(self) -> None:
        saved_r, saved_d = r.RECEIPT, r.DUMP
        try:
            self.assertEqual(r.check(), [])
        finally:
            r.RECEIPT, r.DUMP = saved_r, saved_d

    def test_a_dump_that_is_not_the_fetched_bytes_is_refused(self) -> None:
        self.dump.write_text(self.dump.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        problems = self.check()
        self.assertTrue(any("tree has" in p for p in problems), problems)

    def test_a_receipt_that_admits_a_difference_is_refused(self) -> None:
        self._patch(identical=False)
        self.assertTrue(any("does not claim identical" in p for p in self.check()))

    def test_two_fetches_that_differ_are_refused(self) -> None:
        doc = json.loads(self.receipt.read_text(encoding="utf-8"))
        doc["fetches"][1]["file_sha256"] = "0" * 64
        self.receipt.write_text(json.dumps(doc), encoding="utf-8")
        self.assertTrue(any("hash differently" in p for p in self.check()))

    def test_a_wall_clock_in_the_receipt_is_refused(self) -> None:
        doc = json.loads(self.receipt.read_text(encoding="utf-8"))
        doc["generated_at"] = "2026-12-03T23:00:00Z"
        self.receipt.write_text(json.dumps(doc), encoding="utf-8")
        self.assertTrue(any("wall clock" in p for p in self.check()))


if __name__ == "__main__":
    unittest.main()
