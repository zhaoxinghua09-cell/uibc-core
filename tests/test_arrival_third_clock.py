"""The arrival log is our sentence; a pull request's window is not."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import arrival_third_clock as clock  # noqa: E402


def _doc() -> dict:
    return json.loads((ROOT / "docs" / "arrival-third-clock.json").read_text(encoding="utf-8"))


class TestTheThirdClock(unittest.TestCase):
    def test_committed_reading_equals_a_fresh_build(self) -> None:
        fresh = json.dumps(clock.build(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        self.assertEqual((ROOT / "docs" / "arrival-third-clock.json").read_text(encoding="utf-8"),
                         fresh)

    def test_committed_page_equals_a_fresh_render(self) -> None:
        doc = clock.build()
        self.assertEqual((ROOT / "docs" / "ARRIVAL-THIRD-CLOCK.md").read_text(encoding="utf-8"),
                         clock.render_md(doc))

    def test_the_provider_log_keeps_the_api_values(self) -> None:
        ev = _doc()["events"]
        pr = ev["pull_requests"]["636"]
        # dates exactly as the API returned them, not rounded to a date
        self.assertEqual(pr["created_at"], "2026-12-02T15:26:40Z")
        self.assertEqual(pr["updated_at"], "2026-12-03T11:26:00Z")
        self.assertIsNone(pr["merged_at"])  # still open: no merge time to use as a bound
        self.assertEqual(ev["captured_via"],
                         "https://api.github.com/repos/zhaoxinghua09-cell/uibc-core/pulls/636")

    def test_an_arrival_outside_the_window_is_named_not_passed(self) -> None:
        events = {"pull_requests": {"9001": {"created_at": "2026-12-04T10:00:00Z",
                                             "updated_at": "2026-12-06T10:00:00Z",
                                             "merged_at": None}}}
        inside = clock.judge({"a.json": {"arrived_utc": "2026-12-05T00:00:00Z", "pr": 9001}},
                             events, "a.json")
        early = clock.judge({"a.json": {"arrived_utc": "2026-12-01T00:00:00Z", "pr": 9001}},
                            events, "a.json")
        late = clock.judge({"a.json": {"arrived_utc": "2026-12-09T00:00:00Z", "pr": 9001}},
                           events, "a.json")
        self.assertEqual(inside["status"], "inside")
        self.assertEqual(early["status"], "before_the_pull_request")
        self.assertEqual(late["status"], "after_the_pull_request_closed")

    def test_a_merged_pull_request_bounds_with_the_merge_time(self) -> None:
        events = {"pull_requests": {"9002": {"created_at": "2026-12-04T10:00:00Z",
                                             "updated_at": "2026-12-10T10:00:00Z",
                                             "merged_at": "2026-12-06T10:00:00Z"}}}
        row = clock.judge({"a.json": {"arrived_utc": "2026-12-09T00:00:00Z", "pr": 9002}},
                          events, "a.json")
        self.assertEqual(row["status"], "after_the_pull_request_closed")

    def test_a_receipt_without_a_pull_request_is_unbracketed(self) -> None:
        row = clock.judge({"a.json": {"arrived_utc": "2026-12-10T00:00:00Z"}}, {"pull_requests": {}},
                          "a.json")
        self.assertEqual(row["status"], "unbracketed")
        self.assertIn("no pull request", row["why"])

    def test_an_unfetched_pull_request_is_not_silently_trusted(self) -> None:
        row = clock.judge({"a.json": {"arrived_utc": "2026-12-10T00:00:00Z", "pr": 9003}},
                          {"pull_requests": {}}, "a.json")
        self.assertEqual(row["status"], "unbracketed")
        self.assertIn("fetch it", row["why"])

    def test_the_four_probes_land_where_the_page_says(self) -> None:
        probes = _doc()["probes"]
        self.assertEqual([p["status"] for p in probes],
                         ["inside", "before_the_pull_request",
                          "after_the_pull_request_closed", "unbracketed"])


if __name__ == "__main__":
    unittest.main()
