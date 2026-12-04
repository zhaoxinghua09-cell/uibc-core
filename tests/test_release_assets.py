"""A release page that cannot install must not be able to look complete."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import release_assets as ra  # noqa: E402


class TestReleaseAssets(unittest.TestCase):
    def test_wheel_and_sdist_installable(self) -> None:
        r = ra.judge(["x-1.0-py3-none-any.whl", "x-1.0.tar.gz"])
        self.assertEqual(r["verdict"], ra.INSTALLABLE)
        self.assertEqual(r["missing"], [])

    def test_our_v058_shape_is_not_installable(self) -> None:
        # the nine assets actually on v0.5.8, in short.
        r = ra.judge(["ANCHORS.json", "receipt.json", "CORPUS-DIGESTS.txt",
                      "CORPUS-DIGESTS.txt.ots", "anchor_freetsa.tsr",
                      "uibc-conformance-0.5.8.zip", "uibc-lab-bundle-0.5.8.json"])
        self.assertEqual(r["verdict"], ra.NOT_INSTALLABLE)
        self.assertEqual(r["missing"], ["wheel", "sdist"])
        self.assertIn("uibc-conformance-0.5.8.zip", r["others"])

    def test_a_zip_is_not_a_wheel(self) -> None:
        r = ra.judge(["uibc-conformance-0.5.9.zip", "x-1.0.tar.gz"])
        self.assertIn("wheel", r["missing"])

    def test_attestations_are_counted_but_do_not_make_it_installable(self) -> None:
        r = ra.judge(["x-1.0-py3-none-any.whl", "x-1.0.tar.gz", "x-1.0-py3-none-any.whl.attestation"])
        self.assertEqual(len(r["attestations"]), 1)
        self.assertEqual(r["verdict"], ra.INSTALLABLE)

    def test_the_page_says_what_it_cannot_see(self) -> None:
        page = ra.render(ra.judge(["x-1.0-py3-none-any.whl", "x-1.0.tar.gz"]), "v1")
        self.assertIn("Would miss", page)
        self.assertIn("needs a second machine and a stranger", page)

    def test_an_empty_asset_list_is_not_a_pass(self) -> None:
        self.assertEqual(ra.judge([])["verdict"], ra.NOT_INSTALLABLE)


if __name__ == "__main__":
    unittest.main()
