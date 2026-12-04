"""A bundle that names another file must not read as coverage."""

from __future__ import annotations

import base64
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import provenance_binds as pb  # noqa: E402

A = "a" * 64
B = "b" * 64


def prov(subject_digest: str, name: str = "x-1.0-py3-none-any.whl") -> dict:
    stmt = {"_type": "https://in-toto.io/Statement/v1",
            "subject": [{"name": name, "digest": {"sha256": subject_digest}}],
            "predicateType": "https://docs.pypi.org/attestations/publish/v1"}
    return {"attestation_bundles": [{"attestations": [
        {"envelope": {"statement": base64.b64encode(json.dumps(stmt).encode()).decode()}}]}]}


class TestProvenanceBinds(unittest.TestCase):
    def test_matching_digest_binds(self) -> None:
        self.assertEqual(pb.judge(A, pb.subject_digests(prov(A)))["verdict"], pb.BINDS)

    def test_other_file_does_not_bind(self) -> None:
        self.assertEqual(pb.judge(B, pb.subject_digests(prov(A)))["verdict"], pb.DOES_NOT_BIND)

    def test_no_subject_is_not_a_bind(self) -> None:
        self.assertEqual(pb.judge(A, [])["verdict"], pb.NO_SUBJECT)

    def test_unhashed_file_cannot_be_judged(self) -> None:
        self.assertEqual(pb.judge(None, [A])["verdict"], pb.UNCHECKED)

    def test_digests_are_lowercased_and_deduped(self) -> None:
        got = pb.subject_digests(prov(A.upper()))
        self.assertEqual(got, [A])

    def test_page_distinguishes_presence_from_coverage(self) -> None:
        page = pb.render([{"project": "p", "filename": "f", "bytes": 1,
                           "index_sha256_agrees": True, "attestation_present": True,
                           "verdict": pb.BINDS}], "2026-12-04T00:00:00Z")
        self.assertIn("Presence of a bundle is a claim", page)
        self.assertIn("What this would miss", page)


if __name__ == "__main__":
    unittest.main()
