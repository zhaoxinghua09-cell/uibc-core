"""The package's own statement of what it is must be judged, on both sides.

Measured 2026-12-04 with `tools/cross_lang_mutant_sweep.py`: blanking
`manifest.schema` in case 01 produced `FAIL` from the JS verifier (check S1) and
`INCONCLUSIVE` from the Python one. Nothing on the Python side ever read the field,
so the two implementations disagreed about the same package, and the stricter of
them was the one that did not ship in the wheel.

The sweep only proves the two agree *now*. This test pins the rule itself: a
manifest that does not name a `uibc-core/` schema is refused, and an untouched
package is not.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from uibc_core.verify import verify  # noqa: E402

CASE = os.path.join(REPO, "conformance", "cases", "01-the-shipped-package-untouched")


def _copy():
    tmp = tempfile.mkdtemp(prefix="uibc-schema-")
    dst = os.path.join(tmp, "p")
    shutil.copytree(CASE, dst)
    return tmp, dst


def _set_schema(pkg, value):
    path = os.path.join(pkg, "manifest.json")
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    doc["schema"] = value
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _s1(result):
    for c in result["checks"]:
        if c["id"] == "S1":
            return c
    return None


class TestManifestSchemaIsJudged(unittest.TestCase):

    def test_the_untouched_package_still_passes(self):
        tmp, pkg = _copy()
        try:
            r = verify(pkg)
            self.assertNotEqual(r["result"], "FAIL")
            self.assertEqual(_s1(r)["result"], "PASS")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_blank_schema_is_refused_at_s1(self):
        tmp, pkg = _copy()
        try:
            _set_schema(pkg, "")
            r = verify(pkg)
            self.assertEqual(r["result"], "FAIL")
            self.assertEqual(_s1(r)["result"], "FAIL")
            self.assertIn("not a uibc-core schema", _s1(r)["detail"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_a_foreign_schema_is_refused_too(self):
        tmp, pkg = _copy()
        try:
            _set_schema(pkg, "some-other-format/1")
            r = verify(pkg)
            self.assertEqual(r["result"], "FAIL")
            self.assertEqual(_s1(r)["result"], "FAIL")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_field_being_absent_is_refused_the_same_way(self):
        """The JS side refused a missing schema too; parity means both do."""
        tmp, pkg = _copy()
        try:
            path = os.path.join(pkg, "manifest.json")
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            doc.pop("schema", None)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(doc, f, ensure_ascii=False, indent=2)
                f.write("\n")
            r = verify(pkg)
            self.assertEqual(r["result"], "FAIL")
            self.assertEqual(_s1(r)["result"], "FAIL")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
