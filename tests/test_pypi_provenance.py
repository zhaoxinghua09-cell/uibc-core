""""Not attested" must never render as if it were a clean bill."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import pypi_provenance as pp  # noqa: E402


def proj(files, repo="o/r"):
    return pp.judge({"project": "x", "version": "1", "expected_repo": repo, "files": files})


class TestPypiProvenance(unittest.TestCase):
    def test_all_files_attested_is_attested(self) -> None:
        r = proj([{"present": True, "names_source": True, "repo": "o/r", "workflow": "release.yml"},
                  {"present": True, "names_source": True, "repo": "o/r", "workflow": "release.yml"}])
        self.assertEqual(r["verdict"], pp.ATTESTED)
        self.assertEqual(r["attested_and_naming_the_repo"], 2)

    def test_no_files_attested_is_not_attested(self) -> None:
        r = proj([{"filename": "a.whl", "present": False}, {"filename": "a.tar.gz", "present": False}])
        self.assertEqual(r["verdict"], pp.ABSENT)
        self.assertEqual(r["repositories_named"], [])

    def test_some_files_attested_is_partial_not_attested(self) -> None:
        r = proj([{"present": True, "names_source": True, "repo": "o/r"},
                  {"present": False}])
        self.assertEqual(r["verdict"], pp.PARTIAL)

    def test_attested_but_naming_another_repo_is_counted_separately(self) -> None:
        r = proj([{"present": True, "names_source": False, "repo": "someone/fork"}])
        self.assertEqual(r["attested_files"], 1)
        self.assertEqual(r["attested_and_naming_the_repo"], 0)
        self.assertEqual(r["repositories_named"], ["someone/fork"])

    def test_empty_project_cannot_be_judged(self) -> None:
        self.assertEqual(proj([])["verdict"], "cannot judge")

    def test_the_page_says_absence_is_not_tampering(self) -> None:
        page = pp.render([proj([{"present": False}])], "2026-12-04T00:00:00Z")
        self.assertIn("not evidence of tampering", page)
        self.assertIn("What this would miss", page)


if __name__ == "__main__":
    unittest.main()
