"""S1 reads the schema name instead of ignoring it.

The manifest says which schema its layout was written under. The Python verifier
never read that field, so a package whose `schema` had been blanked still got
S1 PASS while the JavaScript verifier failed it on the same bytes. The
cross-language mutant sweep found that on all three sampled cases (blank-string
mutant: js S1 FAIL, py S1 PASS), which is why this exists: a field a checker
ignores is a field a package can lie in.

Node is optional here. The Python half always runs; the parity half is skipped
on a machine without it.
"""

from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core.verify import verify as python_verify  # noqa: E402

_CASES = os.path.join(_REPO, "conformance", "cases")
_CASE = os.path.join(_CASES, "01-the-shipped-package-untouched")
_JS = os.path.join(_REPO, "tools", "verify-js", "verify.mjs")
NODE = shutil.which("node")


def _s1(report):
    for check in report["checks"]:
        if check["id"] == "S1":
            return check
    raise AssertionError("no S1 in the report")


_TMP = []


def _drop_tmp():
    # Bounded clean-up: this repository once exhausted the machine's inode table
    # by leaking extracted case directories (see tests/test_verify_js.py), so
    # every copy made here is registered and removed at exit.
    for path in _TMP:
        shutil.rmtree(path, ignore_errors=True)


atexit.register(_drop_tmp)


def _with_manifest(mutator):
    """A copy of the shipped case whose manifest was changed by `mutator`."""
    tmp = tempfile.mkdtemp(prefix="uibc-schema-")
    _TMP.append(tmp)
    copy = os.path.join(tmp, "pkg")
    shutil.copytree(_CASE, copy)
    path = os.path.join(copy, "manifest.json")
    with open(path, encoding="utf-8") as f:
        manifest = json.load(f)
    mutator(manifest)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f)
    return copy


class TestTheSchemaNameIsRead(unittest.TestCase):
    def test_the_shipped_schema_still_passes(self):
        report = python_verify(_CASE)
        self.assertEqual(_s1(report)["result"], "PASS")

    def test_a_blank_schema_fails_and_says_so(self):
        pkg = _with_manifest(lambda m: m.__setitem__("schema", ""))
        check = _s1(python_verify(pkg))
        self.assertEqual(check["result"], "FAIL")
        self.assertIn("schema", check["detail"])

    def test_a_missing_schema_fails(self):
        pkg = _with_manifest(lambda m: m.pop("schema", None))
        self.assertEqual(_s1(python_verify(pkg))["result"], "FAIL")

    def test_a_schema_this_verifier_does_not_implement_fails(self):
        pkg = _with_manifest(lambda m: m.__setitem__("schema", "someone-else/1"))
        check = _s1(python_verify(pkg))
        self.assertEqual(check["result"], "FAIL")
        self.assertIn("someone-else/1", check["detail"])

    def test_the_attestation_family_is_read_as_known(self):
        # tools/attest.py writes uibc.attestation/1. S1 judges the layout name,
        # not the payload, so a sibling family this repository itself writes is
        # a name it implements rather than a name it rejects.
        pkg = _with_manifest(lambda m: m.__setitem__("schema", "uibc.attestation/1"))
        self.assertEqual(_s1(python_verify(pkg))["result"], "PASS")


@unittest.skipUnless(NODE, "node is not installed")
class TestBothVerifiersReadItTheSameWay(unittest.TestCase):
    """The sweep compares verdicts; this pins the one field it caught."""

    def _js_s1(self, pkg):
        out = subprocess.run(["node", _JS, pkg], capture_output=True, text=True)
        return _s1(json.loads(out.stdout))["result"]

    def test_a_blank_schema_fails_in_both(self):
        pkg = _with_manifest(lambda m: m.__setitem__("schema", ""))
        self.assertEqual(_s1(python_verify(pkg))["result"], "FAIL")
        self.assertEqual(self._js_s1(pkg), "FAIL")

    def test_the_shipped_schema_passes_in_both(self):
        self.assertEqual(_s1(python_verify(_CASE))["result"], "PASS")
        self.assertEqual(self._js_s1(_CASE), "PASS")
