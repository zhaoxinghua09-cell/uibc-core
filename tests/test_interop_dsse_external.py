"""The envelope must pass an implementation that is not ours.

Skipped unless securesystemslib is installed (it lives in the `verify` extra), because a
missing third party must not be mistaken for a passing third party.

Written as a `unittest.TestCase` on purpose. `EVIDENCE-INDEX.md` tells a reader to run
`python -m unittest discover -s tests -p "test_*.py"`; a module that calls
`pytest.importorskip` at import time is reported by unittest as an ERROR, not a SKIP, so
the whole suite exits non-zero on any machine without the optional extra. pytest still
collects this class, so both runners see the same two cases.
"""
import base64
import json
import pathlib
import sys
import tempfile
import unittest

try:  # the two imports `pytest.importorskip` used to guard
    import cryptography  # noqa: F401
    import securesystemslib  # noqa: F401
except ImportError:  # pragma: no cover - exercised on a bare install
    cryptography = None
    securesystemslib = None

ROOT = pathlib.Path(__file__).resolve().parents[1]

if securesystemslib is not None:
    sys.path.insert(0, str(ROOT / "tools" / "interop"))
    import dsse_external_check as ext  # noqa: E402
    import intoto_receipt as ir  # noqa: E402

CASE = (ROOT / "conformance" / "cases" / "02-a-package-with-its-tree-and-chain-appended"
        / "evidence" / "chain.json")


@unittest.skipUnless(
    securesystemslib is not None,
    "securesystemslib/cryptography not installed (the `verify` extra); a missing third "
    "party is skipped, never counted as a passing one",
)
class DsseExternalInteropTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _signed(self):
        out = self.tmp_path / "case.dsse.json"
        self.assertEqual(
            ir.sign(str(CASE), str(out), str(self.tmp_path / "demo.pem")), 0
        )
        return out

    def test_third_party_accepts_our_envelopes(self):
        out = self._signed()
        good, total, failed = ext.check(str(out))
        self.assertEqual((good, total, failed), (2, 2, []))

    def test_third_party_rejects_the_tampered_envelope_only(self):
        out = self._signed()
        doc = json.loads(out.read_text(encoding="utf-8"))
        body = bytearray(base64.b64decode(doc["envelopes"][0]["payload"]))
        i = body.index(b"chain_length") + len(b"chain_length")
        body[i] = ord("7") if body[i] != ord("7") else ord("8")
        doc["envelopes"][0]["payload"] = base64.b64encode(bytes(body)).decode("ascii")
        doc["tampered_index"] = 0
        bad = self.tmp_path / "tampered.json"
        bad.write_text(json.dumps(doc), encoding="utf-8")

        good, total, failed = ext.check(str(bad))
        self.assertEqual(failed, [0], failed)             # the edited envelope must fail
        self.assertEqual(good, total - 1, (good, total))  # the untouched one still passes


if __name__ == "__main__":
    unittest.main()