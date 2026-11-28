"""Provenance declaration: the six ways a declaration lies, and what is left unjudged.

This module is not wired into `verify`. These tests therefore assert two
different things, and the second matters more:

  1. Each malformed or self-contradicting declaration is named, not lumped into
     "invalid".
  2. A well-formed declaration that cannot be proven still comes back ok=True
     with the unjudged part listed. A check that turned "I cannot verify this"
     into "this failed" would be the pseudo-precision this design exists to
     avoid.
"""

import json
import os
import tempfile
import unittest

from uibc_core import provenance

_H = "a" * 64
_H2 = "b" * 64


def _entry(**over):
    base = {
        "evidence_id": "e-1",
        "type": "ACTION",
        "path": "files/action.log",
        "content_hash": _H2,
        "created_at": "2026-11-28T13:23:14Z",
        "media_type": "text/plain",
        "note": "n",
        "producer": {"id": "uibc-core/0.5.8", "version": "0.5.8"},
        "subject_digest": [{"algorithm": "sha256", "digest": _H}],
    }
    base.update(over)
    return base


class TestRequiredFields(unittest.TestCase):
    def test_a_full_declaration_passes(self):
        ok, why = provenance.validate_entry(_entry())
        self.assertTrue(ok, why)
        self.assertEqual(why, [])

    def test_a_missing_producer_is_named_not_summarised(self):
        e = _entry()
        del e["producer"]
        ok, why = provenance.validate_entry(e)
        self.assertFalse(ok)
        self.assertTrue(any("producer" in w for w in why), why)

    def test_a_missing_subject_is_named(self):
        e = _entry()
        del e["subject_digest"]
        ok, why = provenance.validate_entry(e)
        self.assertFalse(ok)
        self.assertTrue(any("subject_digest" in w for w in why), why)

    def test_an_empty_producer_id_is_not_a_declaration(self):
        ok, why = provenance.validate_entry(_entry(producer={"id": "  "}))
        self.assertFalse(ok)
        self.assertTrue(any("producer.id" in w for w in why), why)

    def test_an_undeclared_key_is_refused_rather_than_ignored(self):
        """A field we did not define is a field nobody can judge."""
        ok, why = provenance.validate_entry(
            _entry(producer={"id": "x", "version": "1", "trust_score": 9}))
        self.assertFalse(ok)
        self.assertTrue(any("trust_score" in w for w in why), why)


class TestDigestShape(unittest.TestCase):
    def test_uppercase_hex_is_refused(self):
        ok, why = provenance.validate_entry(
            _entry(subject_digest=[{"algorithm": "sha256", "digest": "A" * 64}]))
        self.assertFalse(ok)
        self.assertTrue(any("lowercase hex" in w for w in why), why)

    def test_a_short_digest_is_refused_with_its_length(self):
        ok, why = provenance.validate_entry(
            _entry(subject_digest=[{"algorithm": "sha256", "digest": "a" * 12}]))
        self.assertFalse(ok)
        self.assertTrue(any("64" in w for w in why), why)

    def test_an_unknown_algorithm_is_refused(self):
        ok, why = provenance.validate_entry(
            _entry(subject_digest=[{"algorithm": "md5", "digest": "a" * 32}]))
        self.assertFalse(ok)
        self.assertTrue(any("md5" in w for w in why), why)


class TestBytesInThePackage(unittest.TestCase):
    """The one rule that is more than shape: a dependency that is IN the
    package must match its declared digest, because we can actually look."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.rel = "files/dep.bin"
        full = os.path.join(self.tmp, "files")
        os.makedirs(full, exist_ok=True)
        with open(os.path.join(self.tmp, self.rel), "wb") as f:
            f.write(b"payload")
        self.real = provenance._hash(os.path.join(self.tmp, self.rel), "sha256")

    def test_a_matching_dependency_passes(self):
        e = _entry(resolved_dependencies=[
            {"uri": "mem://dep", "path": self.rel,
             "digest": [{"algorithm": "sha256", "digest": self.real}]}])
        ok, why = provenance.validate_entry(e, self.tmp)
        self.assertTrue(ok, why)

    def test_a_swapped_dependency_is_caught_by_its_bytes(self):
        e = _entry(resolved_dependencies=[
            {"uri": "mem://dep", "path": self.rel,
             "digest": [{"algorithm": "sha256", "digest": _H}]}])
        ok, why = provenance.validate_entry(e, self.tmp)
        self.assertFalse(ok)
        self.assertTrue(any("does not match the bytes" in w for w in why), why)

    def test_a_path_outside_the_package_is_refused(self):
        e = _entry(resolved_dependencies=[
            {"uri": "mem://dep", "path": "../../etc/passwd",
             "digest": [{"algorithm": "sha256", "digest": _H}]}])
        ok, why = provenance.validate_entry(e, self.tmp)
        self.assertFalse(ok)
        self.assertTrue(any("escapes the package" in w for w in why), why)

    def test_without_a_package_dir_the_byte_rule_is_unjudged_not_failed(self):
        """The distinction this whole module is built around."""
        e = _entry(resolved_dependencies=[
            {"uri": "mem://dep", "path": self.rel,
             "digest": [{"algorithm": "sha256", "digest": _H}]}])
        ok, why = provenance.validate_entry(e)
        self.assertTrue(ok, why)
        self.assertTrue(any("no package_dir" in w for w in why), why)


class TestCrossEntry(unittest.TestCase):
    def test_two_entries_disagreeing_about_one_subject_are_caught(self):
        idx = {"entries": [_entry(), _entry(subject_digest=[
            {"algorithm": "sha256", "digest": _H2}], evidence_id="e-2")]}
        ok, why = provenance.validate_index(idx)
        self.assertFalse(ok)
        self.assertTrue(any("different sha256 subject digests" in w for w in why),
                        why)

    def test_index_level_problems_name_the_entry_index(self):
        idx = {"entries": [_entry(), _entry(producer="not-an-object")]}
        ok, why = provenance.validate_index(idx)
        self.assertFalse(ok)
        self.assertTrue(any(w.startswith("entries[1]") for w in why), why)


class TestClock(unittest.TestCase):
    def test_an_observed_at_without_z_is_refused(self):
        ok, why = provenance.validate_entry(
            _entry(observed_at="2026-11-28T13:23:14+08:00"))
        self.assertFalse(ok)
        self.assertTrue(any("not UTC" in w for w in why), why)

    def test_observed_at_may_be_absent(self):
        ok, why = provenance.validate_entry(_entry())
        self.assertTrue(ok, why)


class TestCoverage(unittest.TestCase):
    def test_coverage_is_a_fraction_not_a_score(self):
        entries = [_entry(), _entry(producer=None), {}]
        # producer=None is "declared as null" - malformed, and also not a producer.
        c = provenance.coverage(entries)
        self.assertEqual(c["entries"], 3)
        self.assertEqual(c["with_producer"], 1)
        self.assertNotIn("score", c)
        self.assertNotIn("percent", c)

    def test_an_old_package_declares_nothing(self):
        """v1/v2 entries have neither field. This is exactly why the module is
        not wired: judging them today would fail packages that were never told
        the rule exists."""
        old = [{"evidence_id": "e", "type": "ACTION", "path": "p",
                "content_hash": _H, "created_at": "2026-01-01T00:00:00Z",
                "media_type": "text/plain", "note": "n"}]
        ok, _why = provenance.validate_index({"entries": old})
        self.assertFalse(ok)
        self.assertEqual(provenance.coverage(old)["declares_nothing"], 1)


if __name__ == "__main__":
    unittest.main()
