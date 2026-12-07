"""S7 has two scopes, and the difference is the D-002 defect.

UIBC/vectors filed D-002 on 2026-11-24: rewriting `evidence_id`, `media_type` or
`created_at` in `evidence/index.json` left S7 at PASS. Content hashes stayed
honest; the record's identity and time did not.

These tests hold the fix from both ends:

* a package sealed now is answered with the v1.2 scope, and rewriting any of the
  three fields moves S7 to FAIL;
* a package sealed before the change still verifies, but S7 says INFO and names
  the three unbound fields instead of claiming PASS;
* a digest matching neither scope still FAILs.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import uibc_core.cli as ucli  # noqa: E402
from uibc_core.canonical import (INDEX_DIGEST_V12_ONLY, checkpoint_head,
                                 index_metadata_digest, lifecycle_head)  # noqa: E402
from uibc_core.verify import verify  # noqa: E402


def _a(**kw):
    return type("A", (), kw)()


class IndexDigestScopeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="idx-scope-")
        self.pkg = os.path.join(self.tmp, "p.uibc")
        ucli.cmd_init(_a(path=self.pkg))
        ucli.cmd_register(_a(path=self.pkg, agent_id="idx-agent", owner="owner",
                             agent_type="software-agent", version="1"))
        src = os.path.join(self.tmp, "ev.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write("evidence body\n")
        ucli.cmd_evidence(_a(path=self.pkg, type="ACTION", file=src,
                             media_type="text/plain", note="note v1"))
        ucli.cmd_submit(_a(path=self.pkg, key=None))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- helpers -------------------------------------------------------------
    def _paths(self):
        return (os.path.join(self.pkg, "manifest.json"),
                os.path.join(self.pkg, "evidence", "index.json"))

    def _s7(self, report):
        return {c["id"]: c for c in report["checks"]}["S7"]

    def _reseal_at(self, scope):
        """Rewrite the manifest to carry `scope`'s digest, keeping it coherent.

        Nothing is re-signed: these packages are unsigned, and this test is
        about what S7 says, not about provenance.
        """
        man_path, idx_path = self._paths()
        man = json.load(open(man_path, encoding="utf-8"))
        idx = json.load(open(idx_path, encoding="utf-8"))
        man["evidence_index_digest"] = index_metadata_digest(idx, scope)
        man["checkpoint_head"] = checkpoint_head(
            man["lifecycle_head"], man["evidence_root"],
            man["evidence_index_digest"], len(idx["entries"]))
        json.dump(man, open(man_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        return man

    def _rewrite_index(self, field, value):
        _, idx_path = self._paths()
        idx = json.load(open(idx_path, encoding="utf-8"))
        idx["entries"][0][field] = value
        json.dump(idx, open(idx_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    # -- the three claims ----------------------------------------------------
    def test_a_fresh_seal_passes_under_the_v12_scope(self):
        r = verify(self.pkg)
        self.assertEqual(self._s7(r)["result"], "PASS")
        self.assertIn("v1.2", self._s7(r)["detail"])

    def test_b_each_of_the_three_fields_moves_s7_to_fail(self):
        new_values = {
            "evidence_id": "00000000-0000-4000-8000-000000000000",
            "media_type": "application/octet-stream",
            "created_at": "2020-01-01T00:00:00Z",
        }
        for field in INDEX_DIGEST_V12_ONLY:
            with self.subTest(field=field):
                self.tearDown()
                self.setUp()
                self._rewrite_index(field, new_values[field])
                r = verify(self.pkg)
                self.assertEqual(self._s7(r)["result"], "FAIL",
                                 "%s rewritten and S7 still passed" % field)
                self.assertEqual(r["result"], "FAIL")

    def test_c_a_v11_seal_is_info_and_names_the_unbound_fields(self):
        self._reseal_at("v1.1")
        r = verify(self.pkg)
        s7 = self._s7(r)
        self.assertEqual(s7["result"], "INFO")
        for field in INDEX_DIGEST_V12_ONLY:
            self.assertIn(field, s7["detail"])
        # INFO is not a failure: an older package is not retroactively wrong.
        self.assertNotEqual(r["result"], "FAIL")

    def test_d_a_v11_seal_with_a_rewritten_field_is_not_hidden(self):
        """The point of INFO: the gap is labelled, not turned into a pass."""
        self._reseal_at("v1.1")
        self.assertEqual(self._s7(verify(self.pkg))["result"], "INFO")
        self._rewrite_index("evidence_id", "00000000-0000-4000-8000-000000000000")
        r = verify(self.pkg)
        # Not bound either way, so S7 stays INFO - and says so. What must not
        # happen is a PASS that implies the field was checked.
        self.assertEqual(self._s7(r)["result"], "INFO")
        self.assertNotEqual(self._s7(r)["result"], "PASS")

    def test_e_a_digest_matching_neither_scope_fails(self):
        man_path, _ = self._paths()
        man = json.load(open(man_path, encoding="utf-8"))
        man["evidence_index_digest"] = "sha256:" + "00" * 32
        json.dump(man, open(man_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        r = verify(self.pkg)
        self.assertEqual(self._s7(r)["result"], "FAIL")
        self.assertIn("either", self._s7(r)["detail"])

    def test_f_the_two_scopes_actually_differ(self):
        _, idx_path = self._paths()
        idx = json.load(open(idx_path, encoding="utf-8"))
        self.assertNotEqual(index_metadata_digest(idx, "v1.2"),
                            index_metadata_digest(idx, "v1.1"))
        with self.assertRaises(ValueError):
            index_metadata_digest(idx, "v1.0")


if __name__ == "__main__":
    unittest.main()