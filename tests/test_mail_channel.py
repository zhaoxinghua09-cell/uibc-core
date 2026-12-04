"""Two doors into the same directory, printed apart on purpose."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import mail_channel  # noqa: E402


class TestTheChannelSplit(unittest.TestCase):
    def test_committed_reading_equals_a_fresh_build(self) -> None:
        fresh = json.dumps(mail_channel.build(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        self.assertEqual((ROOT / "docs" / "mail-channel.json").read_text(encoding="utf-8"), fresh)

    def test_committed_page_equals_a_fresh_render(self) -> None:
        self.assertEqual((ROOT / "docs" / "MAIL-CHANNEL.md").read_text(encoding="utf-8"),
                         mail_channel.render_md(mail_channel.build()))

    def test_the_two_numbers_come_from_the_slot_not_from_here(self) -> None:
        slot = json.loads((ROOT / "docs" / "independent-run-slot.json").read_text(encoding="utf-8"))
        doc = mail_channel.build()
        self.assertEqual(doc["totals"]["bracketed"], slot.get("receipts_bracketed", 0))
        self.assertEqual(doc["totals"]["unbracketed"], slot.get("receipts_unbracketed", 0))
        self.assertEqual(doc["totals"]["accepted"], slot.get("receipts_accepted", 0))

    def test_the_two_channels_add_up_to_accepted_and_nothing_else(self) -> None:
        doc = mail_channel.build()
        self.assertTrue(doc["check"].endswith("True"))
        self.assertEqual(doc["totals"]["bracketed"] + doc["totals"]["unbracketed"],
                         doc["totals"]["accepted"])

    def test_the_page_never_shows_a_single_accepted_total_without_the_split(self) -> None:
        page = (ROOT / "docs" / "MAIL-CHANNEL.md").read_text(encoding="utf-8")
        self.assertIn("| pull request |", page)
        self.assertIn("| mail |", page)
        self.assertIn("are never added", page)

    def test_the_standing_page_prints_both_numbers(self) -> None:
        page = (ROOT / "docs" / "OUR-STANDING.md").read_text(encoding="utf-8")
        self.assertIn("two doors, two numbers", page)


if __name__ == "__main__":
    unittest.main()
