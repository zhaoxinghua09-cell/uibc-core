"""Two halves, and neither may borrow the other's credit."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import release_answer as ra  # noqa: E402


def docs(**files):
    d = Path(tempfile.mkdtemp())
    for name, body in files.items():
        (d / name).write_text(json.dumps(body), encoding="utf-8")
    ra.DOCS = d
    return d


GOOD = {
    "index-install.json": {"version": "1.0", "installed": True, "demo_exit_code": 0},
    "release-assets.json": {"tag": "v1.0", "verdict": "installable from the release page"},
    "pypi-provenance.json": {"readings": [{"project": "uibc-core", "version": "1.0", "verdict": "attested"}]},
    "provenance-binding.json": {"files": [{"project": "uibc-core", "version": "1.0", "verdict": "binds"}]},
    "ecosystem-verify.json": {"files": [{"project": "uibc-core", "version": "1.0",
                                         "verdict": "verified by the ecosystem's verifier"}]},
}


class TestReleaseAnswer(unittest.TestCase):
    def test_both_halves_yes(self) -> None:
        docs(**GOOD)
        a = ra.answer("1.0")
        self.assertEqual(a["install"], "yes")
        self.assertEqual(a["check"], "yes")
        self.assertIn("can check where it came from", a["verdict"])

    def test_install_without_check_says_so(self) -> None:
        bad = dict(GOOD)
        bad["pypi-provenance.json"] = {"readings": [{"project": "uibc-core", "version": "1.0", "verdict": "not attested"}]}
        docs(**bad)
        a = ra.answer("1.0")
        self.assertEqual(a["install"], "yes")
        self.assertEqual(a["check"], "no")
        self.assertIn("cannot check where it came from", a["verdict"])

    def test_release_page_alone_is_not_an_install(self) -> None:
        bad = dict(GOOD)
        bad["index-install.json"] = {"version": "1.0", "installed": False, "demo_exit_code": None}
        bad["release-assets.json"] = {"tag": "v1.0", "verdict": "not installable from the release page"}
        docs(**bad)
        self.assertEqual(ra.answer("1.0")["install"], "no")

    def test_readings_for_another_version_are_not_borrowed(self) -> None:
        wrong = dict(GOOD)
        wrong["index-install.json"] = {"version": "0.9", "installed": True, "demo_exit_code": 0}
        docs(**wrong)
        a = ra.answer("1.0")
        self.assertFalse(a["install_from_index"], "a 0.9 install must not answer for 1.0")
        self.assertTrue(a["install_from_release_page"], "the page reading still covers 1.0")
        self.assertEqual(a["install"], "yes")

    def test_too_much_missing_cannot_be_judged(self) -> None:
        docs()
        self.assertEqual(ra.answer("1.0")["verdict"], "cannot judge")

    def test_page_separates_the_two_facts(self) -> None:
        docs(**GOOD)
        page = ra.render(ra.answer("1.0"))
        self.assertIn("Installing is a fact about the artefact", page)
        self.assertIn("What this would miss", page)


if __name__ == "__main__":
    unittest.main()
