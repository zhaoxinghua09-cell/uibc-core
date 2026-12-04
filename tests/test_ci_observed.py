"""What GitHub reports has to be derived from the dump, not typed into the reading."""

from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import ci_observed as co  # noqa: E402


def _dump_sha() -> str:
    """The short sha the committed dump is about. Read, never typed.

    Round 176: these three assertions pinned "227888f". When the reading moved to the
    green commit 4b8b536 the tests failed on a fact that had changed on purpose - the
    same class of defect the parity table had, where the number in the test was the
    only place that knew it.
    """
    return json.loads(Path(co.DUMP).read_text(encoding="utf-8"))["sha"]


class TestCICounts(unittest.TestCase):
    def test_four_versions_are_green_in_the_committed_dump(self) -> None:
        doc = co.build()
        self.assertEqual(doc["chain_green_on"], ["3.10", "3.11", "3.12", "3.13"])
        self.assertEqual(doc["chain_red_on"], [])
        self.assertEqual(doc["sha"], _dump_sha())
        self.assertEqual(doc["total"], 35)
        # The tip still carries one red job of its own, and it is the oracle by design.
        self.assertEqual(doc["other_red"], ["trusted-verify"])
        # A cancelled job is not pending and not green: it is its own bucket, because
        # "still running" and "will never conclude" are different facts.
        self.assertEqual(doc["pending"], [])
        self.assertEqual(doc["cancelled"], [])

    def test_a_red_chain_job_is_named_not_counted_green(self) -> None:
        runs = [{"name": "trust-chain (3.10)", "id": "1", "status": "completed", "conclusion": "success"},
                {"name": "trust-chain (3.11)", "id": "2", "status": "completed", "conclusion": "failure"},
                {"name": "trust-chain (3.12)", "id": "3", "status": "completed", "conclusion": "skipped"},
                {"name": "codeql", "id": "4", "status": "completed", "conclusion": "failure"}]
        raw = {"sha": "abc1234", "full_sha": "abc1234" * 5, "source": "s", "count": len(runs),
               "check_runs": runs}
        f = Path(self.id().replace(".", "_") + ".json")
        f.write_text(json.dumps(raw), encoding="utf-8")
        self.addCleanup(f.unlink)
        with mock.patch.object(co, "DUMP", f):
            doc = co.build()
        self.assertEqual(doc["chain_green_on"], ["3.10"])
        self.assertEqual(doc["chain_red_on"], ["3.11"])
        self.assertEqual(doc["other_red"], ["codeql"])

    def test_unfinished_runs_are_not_called_green(self) -> None:
        runs = [{"name": "trust-chain (3.10)", "id": "1", "status": "in_progress", "conclusion": None}]
        raw = {"sha": "abc", "full_sha": "abc", "source": "s", "count": 1, "check_runs": runs}
        f = Path(self.id().replace(".", "_") + ".json")
        f.write_text(json.dumps(raw), encoding="utf-8")
        self.addCleanup(f.unlink)
        with mock.patch.object(co, "DUMP", f):
            doc = co.build()
        self.assertEqual(doc["chain_green_on"], [])
        self.assertEqual(doc["chain_red_on"], ["3.10"])
        self.assertEqual(doc["pending"], ["trust-chain (3.10)"])

    def test_a_stale_dump_is_refused_when_the_head_is_named(self) -> None:
        # The reading must not silently stand in for a newer head. Measured as a problem
        # when the first reading was left in place after the branch had moved on.
        with mock.patch.object(sys, "argv", ["ci_observed.py", "--check", "--at", "deadbee"]):
            self.assertEqual(co.main(), 1)
        with mock.patch.object(sys, "argv", ["ci_observed.py", "--check", "--at", _dump_sha()]):
            self.assertEqual(co.main(), 0)

    def test_the_reading_tracks_the_dump_and_not_a_number_in_the_code(self) -> None:
        with mock.patch.object(co, "READING", Path("/tmp/does-not-exist.json")):
            a = co.build()
            self.assertEqual(a["sha"], _dump_sha())
            runs = [{"name": "trust-chain (3.12)", "id": "9", "status": "completed", "conclusion": "success"}]
            raw = {"sha": "beef123", "full_sha": "beef123" * 6, "source": "s", "count": 1, "check_runs": runs}
            f = Path("/tmp/ci-tracks-dump.json")
            f.write_text(json.dumps(raw), encoding="utf-8")
            self.addCleanup(f.unlink)
            with mock.patch.object(co, "DUMP", f):
                b = co.build()
        self.assertEqual(b["sha"], "beef123")
        self.assertEqual(b["chain_green_on"], ["3.12"])

    def test_all_prints_and_never_fails_on_a_green_reading(self) -> None:
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["ci_observed.py", "--all"]), \
                mock.patch.object(sys, "stdout", out):
            rc = co.main()
        self.assertEqual(rc, 0)
        self.assertIn("green on 4 of 4 versions", out.getvalue())


if __name__ == "__main__":
    unittest.main()
