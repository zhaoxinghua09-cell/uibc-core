"""Tests for uibc_core.receipt_only — the product entry for detached-signature receipts.

Half of these run the foreign corpus (so the entry earns its keep on bytes we did
not write); the other half synthesise receipts with our own Ed25519, because the
gates that matter most - key binding, payload/body divergence, duplicate members,
a padded payload - cannot be produced by re-reading their four files.
"""

import base64
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from uibc_core import ed25519  # noqa: E402
from uibc_core.canonical import canonicalize  # noqa: E402
from uibc_core.receipt_only import (  # noqa: E402
    ENVELOPE_UNPARSEABLE,
    INVALID_SIGNATURE,
    KEY_BINDING_MISMATCH,
    MISSING_SIGNATURE,
    NO_PAYLOAD_MEMBER,
    OK_SELF_DECLARED_KEY,
    PAYLOAD_NOT_BODY,
    PAYLOAD_UNPARSEABLE,
    verify_detached_receipt,
)

VENDOR = ROOT / "docs" / "foreign-vectors" / "ccs-detached-sig-v1"
DER_PREFIX = bytes.fromhex("302a300506032b6570032100")


def der_of(raw_key: bytes) -> bytes:
    return DER_PREFIX + raw_key


def pem_of(raw_key: bytes) -> str:
    b64 = base64.b64encode(der_of(raw_key)).decode()
    lines = [b64[i : i + 64] for i in range(0, len(b64), 64)]
    return "-----BEGIN PUBLIC KEY-----\n" + "\n".join(lines) + "\n-----END PUBLIC KEY-----\n"


def mint(tmp: Path, body: dict, seed: bytes, *, pad: bool = False, sign_over=None, fp_override=None):
    """Write a receipt + sidecar signed by a key we choose. Returns (receipt, sidecar).

    The payload is the receipt *minus* its signed_payload member - the body
    argument plus the verification block - because that is the contract these
    receipts follow: the payload has to be the receipt, not a separate document.
    """
    raw = ed25519.publickey(seed)
    receipt = dict(body)
    receipt["verification"] = {
        "algorithm": "Ed25519",
        "public_key": pem_of(raw),
        "public_key_fingerprint": fp_override
        or ("sha256:" + __import__("hashlib").sha256(der_of(raw)).hexdigest()[:32]),
    }
    payload_text = json.dumps(receipt, sort_keys=True, separators=(",", ":"))
    if pad:
        payload_text = payload_text + " "
    receipt = dict(receipt)
    receipt["signed_payload"] = payload_text
    rp = tmp / "receipt.json"
    rp.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    message = payload_text.encode() if sign_over is None else sign_over
    (tmp / "receipt.json.sig").write_text(base64.b64encode(ed25519.sign(seed, message)).decode(), encoding="utf-8")
    return rp, tmp / "receipt.json.sig"


class TestForeignCorpus(unittest.TestCase):
    def test_their_valid_receipt_passes_but_is_not_vouched(self) -> None:
        report = verify_detached_receipt(VENDOR / "detached-allow.json")
        self.assertEqual(report["verdict"], OK_SELF_DECLARED_KEY)
        self.assertFalse(report["provenance"])
        self.assertEqual(report["key_authenticated_by"], "public key embedded in the receipt")
        self.assertFalse(report["not_judged"])

    def test_four_outcomes_four_verdicts(self) -> None:
        verdicts = {
            verify_detached_receipt(VENDOR / name)["verdict"]
            for name in (
                "detached-allow.json",
                "detached-payload-tamper.json",
                "detached-sig-tamper.json",
                "detached-missing-sig.json",
            )
        }
        self.assertEqual(
            verdicts,
            {OK_SELF_DECLARED_KEY, PAYLOAD_UNPARSEABLE, INVALID_SIGNATURE, MISSING_SIGNATURE},
        )

    def test_error_is_marked_not_judged(self) -> None:
        self.assertTrue(verify_detached_receipt(VENDOR / "detached-missing-sig.json")["not_judged"])
        self.assertFalse(verify_detached_receipt(VENDOR / "detached-sig-tamper.json")["not_judged"])

    def test_envelope_canonicality_is_observed_not_enforced(self) -> None:
        report = verify_detached_receipt(VENDOR / "detached-allow.json")
        self.assertFalse(report["observations"]["envelope_is_canonical"])
        self.assertTrue(report["observations"]["payload_is_canonical"])
        self.assertEqual(report["verdict"], OK_SELF_DECLARED_KEY)

    def test_entry_is_read_only(self) -> None:
        import hashlib

        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in VENDOR.iterdir() if p.is_file()}
        for name in ("detached-allow.json", "detached-missing-sig.json"):
            verify_detached_receipt(VENDOR / name)
        after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in VENDOR.iterdir() if p.is_file()}
        self.assertEqual(before, after)


class TestSynthesisedReceipts(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.body = {"spec": "test/1.0", "subject": {"n": 1}}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_receipt_minted_by_anyone_still_only_says_self_declared(self) -> None:
        # This is the whole point of the verdict vocabulary: minting is free.
        seed = bytes(range(32))
        rp, _ = mint(self.tmp, self.body, seed)
        report = verify_detached_receipt(rp)
        self.assertEqual(report["verdict"], OK_SELF_DECLARED_KEY)
        self.assertFalse(report["provenance"])
        self.assertIn("self-declared", report["detail"])

    def test_declared_fingerprint_that_does_not_prefix_the_key_is_refused(self) -> None:
        # A liar declares a different key's fingerprint and signs a consistent
        # receipt with its own key: the payload matches the body, so the binding
        # gate is the only thing between that receipt and SELF_DECLARED_KEY_MATCHES.
        seed = bytes(range(32))
        rp, _ = mint(self.tmp, self.body, seed, fp_override="sha256:" + "00" * 16)
        report = verify_detached_receipt(rp)
        self.assertEqual(report["verdict"], KEY_BINDING_MISMATCH)
        self.assertTrue(report["not_judged"])

    def test_body_edited_after_signing_breaks_payload_identity(self) -> None:
        seed = bytes(range(32))
        rp, _ = mint(self.tmp, self.body, seed)
        receipt = json.loads(rp.read_text(encoding="utf-8"))
        receipt["subject"]["n"] = 2
        rp.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        report = verify_detached_receipt(rp)
        self.assertEqual(report["verdict"], PAYLOAD_NOT_BODY)
        self.assertFalse(report["not_judged"])

    def test_padded_payload_signed_over_its_canonical_form_is_rejected(self) -> None:
        # Our own trap: if we re-canonicalised before verifying we would accept
        # this. We sign the canonical bytes and store a padded string.
        seed = bytes(range(32))
        body = {"a": 1, "b": 2}
        canonical = canonicalize(body)
        rp, _ = mint(self.tmp, body, seed, pad=True, sign_over=canonical)
        report = verify_detached_receipt(rp)
        self.assertEqual(report["verdict"], INVALID_SIGNATURE)
        self.assertFalse(report["observations"]["payload_is_canonical"])

    def test_duplicate_member_in_envelope_is_unparseable(self) -> None:
        seed = bytes(range(32))
        rp, _ = mint(self.tmp, self.body, seed)
        text = rp.read_text(encoding="utf-8")
        text = text.replace('"spec": "test/1.0",', '"spec": "test/1.0", "spec": "other",', 1)
        rp.write_text(text, encoding="utf-8")
        self.assertEqual(verify_detached_receipt(rp)["verdict"], ENVELOPE_UNPARSEABLE)

    def test_receipt_without_payload_member(self) -> None:
        seed = bytes(range(32))
        rp, sig = mint(self.tmp, self.body, seed)
        receipt = json.loads(rp.read_text(encoding="utf-8"))
        del receipt["signed_payload"]
        rp.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        report = verify_detached_receipt(rp, sig)
        self.assertEqual(report["verdict"], NO_PAYLOAD_MEMBER)

    def test_sidecar_missing_is_not_judged(self) -> None:
        seed = bytes(range(32))
        rp, sig = mint(self.tmp, self.body, seed)
        sig.unlink()
        report = verify_detached_receipt(rp)
        self.assertEqual(report["verdict"], MISSING_SIGNATURE)
        self.assertTrue(report["not_judged"])

    def test_short_signature_is_invalid_not_missing(self) -> None:
        seed = bytes(range(32))
        rp, sig = mint(self.tmp, self.body, seed)
        good = base64.b64decode(sig.read_text().strip())
        sig.write_text(base64.b64encode(good[:32]).decode(), encoding="utf-8")
        report = verify_detached_receipt(rp)
        self.assertEqual(report["verdict"], INVALID_SIGNATURE)
        self.assertFalse(report["not_judged"])


class TestEntryTool(unittest.TestCase):
    def test_tool_reading_matches(self) -> None:
        import ccs_detached_sig_entry as tool

        result = tool.run(VENDOR)
        self.assertEqual(result["shape_matches"], "4/4")
        self.assertEqual(result["verdicts_total"], 4)
        self.assertTrue(result["read_only"])
        self.assertTrue(result["provenance_false_everywhere"])
        self.assertEqual(result["not_judged_is_machine_readable"], ["detached-missing-sig.json"])


if __name__ == "__main__":
    unittest.main()
