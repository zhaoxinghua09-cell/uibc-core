"""A missing run must never be counted as a passing one."""

from __future__ import annotations

import io
import json
import sys
import pathlib
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import push_guard as pg  # noqa: E402

SHA = "0123456789abcdef0123456789abcdef01234567"


def _payload(pr_state="clean", pr_number=636, runs=(), checks=(), sha=SHA, fetched_at=None):
    p = {
        "sha": sha,
        "branch": "fix/p0-02-index-digest-scope",
        "pr_number": pr_number,
        "pr": {"mergeable": pr_state != "dirty", "mergeable_state": pr_state},
        "runs": list(runs),
        "check_runs": {"check_runs": list(checks)},
    }
    if fetched_at:
        p["fetched_at"] = fetched_at
    return p


def _run(name, event="pull_request", conclusion="success", status="completed"):
    return {"name": name, "event": event, "conclusion": conclusion, "status": status}


def _check(name, conclusion="success"):
    return {"name": name, "conclusion": conclusion, "id": "1"}


def _tmp(payload: dict) -> pathlib.Path:
    f = pathlib.Path(tempfile.mkdtemp()) / "p.json"
    f.write_text(json.dumps(payload), encoding="utf-8")
    return f


class TestPushGuard(unittest.TestCase):
    def test_a_dirty_branch_with_no_runs_is_not_green(self) -> None:
        # The measured shape from round 176: four dirty pushes, zero pull_request runs.
        reading = pg.classify(_payload(
            pr_state="dirty",
            runs=[_run("codeql-sast", event="push", status="in_progress", conclusion=None)],
        ))
        self.assertEqual(reading["verdict"], pg.NOT_RUN)
        self.assertEqual(reading["pull_request_runs"], 0)
        self.assertEqual(reading["other_events"], ["push"])
        self.assertIn("no merge ref", reading["why"])
        self.assertEqual(pg.main.__module__, "push_guard")

    def test_a_clean_push_that_was_tested_and_passed_is_green(self) -> None:
        reading = pg.classify(_payload(runs=[_run("CI"), _run("LGD CI")]))
        self.assertEqual(reading["verdict"], pg.GREEN)
        self.assertEqual(reading["pull_request_runs"], 2)

    def test_a_failing_job_is_named_and_never_averaged_away(self) -> None:
        reading = pg.classify(_payload(
            runs=[_run("CI"), _run("test-with-extras", conclusion="failure")],
        ))
        self.assertEqual(reading["verdict"], pg.RED)
        self.assertEqual(reading["failed_jobs"], ["test-with-extras"])

    def test_a_check_still_running_makes_the_reading_unfinished_not_green(self) -> None:
        reading = pg.classify(_payload(runs=[_run("CI", status="in_progress", conclusion=None)]))
        self.assertEqual(reading["verdict"], pg.RUNNING)
        self.assertEqual(reading["running"], ["CI"])
        self.assertNotEqual(reading["verdict"], pg.GREEN)

    def test_a_designed_red_is_printed_but_not_called_a_surprise(self) -> None:
        reading = pg.classify(_payload(
            runs=[_run("CI")],
            checks=[_check("test (3.11)"), _check("trusted-verify", conclusion="failure")],
        ))
        self.assertEqual(reading["verdict"], pg.GREEN)
        self.assertEqual(reading["designed_red"], ["trusted-verify"])
        self.assertEqual(reading["failed_jobs"], [])

    def test_a_push_run_cannot_stand_in_for_a_pull_request_run(self) -> None:
        # Pushing to a branch and pushing to main both produce push events; only
        # pull_request runs test the merge. Counting either as "tested" is the bug.
        reading = pg.classify(_payload(runs=[_run("CI", event="push")]))
        self.assertEqual(reading["verdict"], pg.NOT_RUN)
        self.assertEqual(reading["other_runs"], 1)

    def test_the_page_says_the_absence_out_loud(self) -> None:
        page = pg.render(pg.classify(_payload(pr_state="dirty")))
        self.assertIn("nothing ran here", page)
        self.assertIn("not a shade of green", page)

    def test_a_green_run_on_a_head_whose_base_moved_is_not_called_green(self) -> None:
        # Measured: the 14 pull_request runs on 7472d70 were green, and by the time the
        # payload was fetched the base had moved and mergeable_state read "dirty". The
        # tree that would ship had never been tested, so the green is stale, not ours.
        reading = pg.classify(_payload(
            pr_state="dirty",
            runs=[_run("CI"), _run("LGD CI")],
        ))
        self.assertEqual(reading["verdict"], pg.STALE)
        self.assertNotEqual(reading["verdict"], pg.GREEN)
        self.assertIn("base branch has moved", reading["why"])

    def test_the_same_oracle_has_two_spellings_and_both_count_as_designed(self) -> None:
        # check-runs call it "trusted-verify"; the workflow run calls it
        # "Trusted verify (base-owned oracle)". Matching one spelling only turned a
        # red-on-purpose job into "tested and red" on the first live payload.
        reading = pg.classify(_payload(
            runs=[_run("CI"), _run("Trusted verify (base-owned oracle)", conclusion="failure")],
            checks=[_check("trusted-verify", conclusion="failure")],
        ))
        self.assertNotEqual(reading["verdict"], pg.RED)
        self.assertEqual(reading["failed_jobs"], [])
        self.assertEqual(len(reading["designed_red"]), 2)


    def test_the_page_says_when_it_was_read(self) -> None:
        r = pg.classify(_payload(fetched_at="2026-12-04T09:15:00Z"))
        self.assertEqual(r["fetched_at"], "2026-12-04T09:15:00Z")
        self.assertIn("2026-12-04T09:15:00Z", pg.render(r))

    def test_a_payload_without_a_time_says_so_instead_of_going_quiet(self) -> None:
        page = pg.render(pg.classify(_payload()))
        self.assertIn("not recorded", page)

    def test_repro_names_the_bytes_when_two_fetches_disagree(self) -> None:
        a = _payload(fetched_at="2026-12-04T09:15:00Z", checks=[_check("CI")])
        b = _payload(fetched_at="2026-12-04T09:16:30Z", checks=[_check("CI"), _check("codeql")])
        fa, fb = _tmp(a), _tmp(b)
        with redirect_stdout(io.StringIO()):
            self.assertEqual(pg.repro(fa, fb), 1)
            self.assertEqual(pg.repro(fa, fa), 0)

    def test_two_honest_fetches_of_a_quiet_system_reproduce(self) -> None:
        # different stamps, same content: this has to pass or the check is useless.
        a = _payload(fetched_at="2026-12-04T09:15:00Z", checks=[_check("CI")])
        b = _payload(fetched_at="2026-12-04T09:15:04Z", checks=[_check("CI")])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(pg.repro(_tmp(a), _tmp(b)), 0)
        self.assertIn("identical content at two instants", out.getvalue())

    def test_repro_refuses_to_call_agreement_evidence(self) -> None:
        # same verdict, different bytes - the exact thing that happened live.
        a = _payload(fetched_at="2026-12-04T09:15:00Z", checks=[_check("CI")])
        b = _payload(fetched_at="2026-12-04T09:16:30Z", checks=[_check("CI"), _check("codeql")])
        with redirect_stdout(io.StringIO()) as out:
            pg.repro(_tmp(a), _tmp(b))
        self.assertIn("the evidence does not", out.getvalue())


if __name__ == "__main__":
    unittest.main()
