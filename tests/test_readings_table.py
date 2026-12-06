import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import readings_table as rt  # noqa: E402


SAMPLE = {"readings": [{"project": "sigstore", "attested_files": 2},
                       {"project": "uibc-core", "attested_files": 0}],
          "verdict": "agree"}


class Pointers(unittest.TestCase):
    def test_plain_field(self):
        self.assertEqual(rt.resolve(SAMPLE, "verdict"), (True, "agree"))

    def test_filter_by_equality(self):
        ok, v = rt.resolve(SAMPLE, "readings[project=uibc-core].attested_files")
        self.assertTrue(ok)
        self.assertEqual(v, 0)

    def test_filter_by_substring(self):
        ok, v = rt.resolve({"rows": [{"subject": "sigstore 4.6.0", "killed": 6}]},
                           "rows[subject~sigstore].killed")
        self.assertTrue(ok)
        self.assertEqual(v, 6)

    def test_a_pointer_that_does_not_resolve_is_not_zero(self):
        ok, v = rt.resolve(SAMPLE, "readings[project=nobody].attested_files")
        self.assertFalse(ok)
        self.assertIsNone(v)


class Ledger(unittest.TestCase):
    def _base(self, tmp):
        (tmp / "r.json").write_text(json.dumps(SAMPLE))
        return tmp

    def test_a_moved_number_fails_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = self._base(pathlib.Path(tmp))
            ledger = {"rows": [{
                "axis": "ax",
                "ours": {"claim": "2", "ref": {"file": "r.json",
                        "pointer": "readings[project=sigstore].attested_files"}, "value": 3},
                "theirs": {"claim": "x"}, "leader": "ours"}]}
            t = rt.build(ledger, tmp)
            self.assertEqual(len(t["problems"]), 1)
            self.assertIn("file now says", t["problems"][0])

    def test_a_win_claimed_without_both_sides_checked_is_not_printed_as_a_win(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = self._base(pathlib.Path(tmp))
            ledger = {"rows": [{
                "axis": "ax",
                "ours": {"claim": "2", "ref": {"file": "r.json",
                        "pointer": "readings[project=sigstore].attested_files"}, "value": 2},
                "theirs": {"claim": "no reading"}, "leader": "ours"}]}
            t = rt.build(ledger, tmp)
            self.assertEqual(t["rows"][0]["shown"], "UNVERIFIED-COMPARISON")
            self.assertFalse(t["rows"][0]["checked"])

    def test_both_sides_checked_keeps_the_leader(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = self._base(pathlib.Path(tmp))
            ledger = {"rows": [{
                "axis": "ax",
                "ours": {"claim": "0", "ref": {"file": "r.json",
                        "pointer": "readings[project=uibc-core].attested_files"}, "value": 0},
                "theirs": {"claim": "2", "ref": {"file": "r.json",
                          "pointer": "readings[project=sigstore].attested_files"}, "value": 2},
                "leader": "theirs"}]}
            t = rt.build(ledger, tmp)
            self.assertTrue(t["rows"][0]["checked"])
            self.assertEqual(t["rows"][0]["shown"], "theirs")
            self.assertEqual(t["problems"], [])


if __name__ == "__main__":
    unittest.main()
