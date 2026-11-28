"""The conformance suite has to be able to fail, or it is decoration.

Two things are checked here beyond "the suite runs": that the packages in the
archive are the ones the manifest describes, and that a verifier which refuses
nothing is caught. A suite that a rubber stamp passes is not a suite.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (_REPO, os.path.join(_REPO, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import run_conformance as rc  # noqa: E402

CONF = os.path.join(_REPO, "conformance")
REPO_ROOT = os.path.dirname(CONF)
MANIFEST = os.path.join(CONF, "manifest.json")

def _declared():
    """The version the archive under test carries, read from pyproject.toml."""
    import re
    text = open(os.path.join(REPO_ROOT, "pyproject.toml"), encoding="utf-8").read()
    return re.search(r'version *= *"([^"]+)"', text).group(1)



def load():
    with open(MANIFEST, encoding="utf-8") as f:
        return json.load(f)


class TestConformanceSuite(unittest.TestCase):
    def test_manifest_has_cases_and_no_gaps(self):
        man = load()
        self.assertGreaterEqual(len(man["cases"]), 34)
        # A skipped case is allowed only with a stated reason: silence is the
        # defect this rule exists to catch, an explained skip is not.
        #
        # The rule used to demand one exact string. Measured 2026-11-29: the
        # exporter had grown per-attack reasons (SKIP_REASON in
        # tools/export_conformance.py) while this assertion still expected the
        # generic sentence, so a corpus rebuilt from the committed tool failed a
        # test that the committed corpus passed -- two sources of truth for one
        # field. The fix is to read the vocabulary from where it is defined: a
        # skip reason must be the generic sentence or one the exporter documents
        # for that attack, so a free-text excuse still fails.
        sys.path.insert(0, os.path.join(_REPO, "tools"))
        import export_conformance as ec
        _generic = "no check fired; not exportable as a vector"
        for skip in man.get("skipped", []):
            attack = skip.get("attack")
            reason = (skip.get("reason") or "").strip()
            self.assertTrue(attack, "a skipped case must be named")
            self.assertTrue(reason, "a skipped case must state a reason: %s" % attack)
            documented = ec.SKIP_REASON.get(attack)
            self.assertIn(reason, (documented, _generic),
                          "%s: reason is neither the documented one nor the "
                          "generic sentence: %r" % (attack, reason))
        mutated = [c for c in man["cases"] if c.get("expect") != "accept"]
        positive = [c for c in man["cases"] if c.get("expect") == "accept"]
        self.assertGreaterEqual(len(positive), 5, "the suite needs both halves")
        for case in positive:
            self.assertEqual(case["expected_checks"], [])
        for case in mutated:
            self.assertTrue(case["expected_checks"], case["attack"])
            self.assertIn(case["expected_result"], ("FAIL", "INCONCLUSIVE"))

    def test_every_expected_check_is_a_real_check(self):
        from uibc_core.basis import BASIS
        ids = set(BASIS)
        man = load()
        for case in man["cases"]:
            for cid in case["expected_checks"]:
                self.assertIn(cid, ids, case["attack"])

    def test_archive_matches_manifest_digests(self):
        man = load()
        tmp = tempfile.mkdtemp(prefix="uibc-cc-zip-")
        try:
            name = "uibc-conformance-%s.zip" % _declared()
            with zipfile.ZipFile(os.path.join(CONF, name)) as z:
                z.extractall(tmp)
            for case in man["cases"]:
                pkg = os.path.join(tmp, case["path"])
                self.assertTrue(os.path.isdir(pkg), case["path"])
                self.assertEqual(_digest(pkg), case["sha256"],
                                 "%s: archive drifted from the manifest" % case["path"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_our_verifier_passes_every_case(self):
        res = rc.run_all(rc.our_verifier)
        self.assertEqual(res["passed"], res["cases"])

    def test_a_rubber_stamp_verifier_fails(self):
        """A verifier that refuses nothing must not pass the suite."""
        def always_pass(_pkg):
            return {"result": "PASS", "checks": []}
        man = load()
        n_pos = len([c for c in man["cases"] if c.get("expect") == "accept"])
        res = rc.run_all(always_pass)
        # It clears every positive case by never refusing anything, and fails
        # the mutated ones. Clearing more than the positives means the suite
        # lost its teeth.
        self.assertEqual(res["passed"], n_pos)
        self.assertEqual(res["cases"], len(man["cases"]))

    def test_a_verifier_that_refuses_everything_fails_every_positive(self):
        """The half the suite was missing: blanket refusal must not be rewarded."""
        def always_fail(_pkg):
            return {"result": "FAIL", "checks": [{"id": "S1", "result": "FAIL"}]}
        res = rc.run_all(always_fail)
        self.assertLess(res["passed"], res["cases"])
        positives = [r for r in res["rows"] if not r["expected"]]
        self.assertEqual(len(positives), len([c for c in load()["cases"]
                                              if c.get("expect") == "accept"]))
        for row in positives:
            self.assertFalse(row["ok"], row["attack"])
            self.assertIn("correct", row["note"])

    def test_the_positive_control_is_not_refused(self):
        """Every case is broken; the clean package must still be accepted."""
        got = rc.our_verifier(os.path.join(_REPO, "fixtures", "clean.uibc"))
        self.assertNotEqual(got["result"], "FAIL")


def _digest(pkg):
    import hashlib
    h = hashlib.sha256()
    for root, dirs, files in os.walk(pkg):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, pkg).replace("\\", "/")
            h.update(rel.encode())
            h.update(b"\0")
            with open(full, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


if __name__ == "__main__":
    unittest.main()

