"""did:key beyond Ed25519: secp256k1, P-256, and the relationship each key earns.

The README of this repository said "only ed25519-pub" for two rounds after
did:plc rotation keys (secp256k1) and atproto signing keys made that sentence
false in the wild. This module's table now carries the four prefixes the method
specification lists, with the byte length each one fixes, and refuses p384-pub by
name instead of by accident. Since round 67 p384 is handled too, and the refusal
that remains is a different one: 49 bytes that are not a point on secp384r1.

The strings used here as vectors are published ones: `zQ3shpKnbd…` is a rotation
key of the public atproto log in `tests/fixtures/plc_log.json`, `zDnaej28…` is the
same identity's P-256 key as the directory's own document renders it, and
`z6MkpTHR8…` is the Ed25519 example the did:key specification prints. A string
that decodes and re-encodes to itself is the check; no claim is made about who
holds any of them.
"""

from __future__ import annotations

import json
import os
import sys
import unittest

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from uibc_core import did  # noqa: E402
from uibc_core import did_plc as plc  # noqa: E402

ED25519 = "did:key:z6MkpTHR8VNsBxYAAWhut2Geadd9jSwuBV8xRoAnwWsdvktH"
SECP256K1 = ("did:key:zQ3shpKnbdPx3g3CmPf5cRVTPe1HtSwVn5ish3wSnDPQCbLJK")
P256 = "did:key:zDnaej28VnfLR54y1x1HgS3zLK2Q8YdbwcSuoYKxR3G8peE5L"
BARE_SECP256K1 = SECP256K1[len("did:key:"):]


def fixture_entries():
    path = os.path.join(_REPO, "tests", "fixtures", "plc_log.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class TestTheDocuments(unittest.TestCase):
    def test_ed25519_keeps_the_form_it_always_had(self):
        document = did.resolve(ED25519)
        method = document["verificationMethod"][0]
        self.assertEqual(method["type"], "Ed25519VerificationKey2020")
        self.assertEqual(method["publicKeyMultibase"], ED25519[len("did:key:"):])
        self.assertEqual(document["authentication"], [ED25519 + "#" + ED25519.split(":")[-1]])

    def test_secp256k1_becomes_a_multikey_and_round_trips(self):
        document = did.resolve(SECP256K1)
        method = document["verificationMethod"][0]
        self.assertEqual(method["type"], "Multikey")
        self.assertEqual(method["publicKeyMultibase"], BARE_SECP256K1)
        self.assertIn("multikey/v1", document["@context"][1])
        self.assertEqual(document["assertionMethod"], document["authentication"])

    def test_p256_round_trips_to_the_same_string(self):
        document = did.resolve(P256)
        method = document["verificationMethod"][0]
        self.assertEqual(method["type"], "Multikey")
        self.assertEqual(method["publicKeyMultibase"], P256[len("did:key:"):])
        self.assertEqual(did.did_key_curve(P256)[0], "p256")

    def test_the_fragment_is_the_multibase_fingerprint(self):
        for string in (ED25519, SECP256K1, P256):
            document = did.resolve(string)
            self.assertEqual(document["verificationMethod"][0]["id"],
                             string + "#" + string.split(":")[-1])

    def test_x25519_is_a_key_agreement_key_and_claims_nothing_else(self):
        raw = bytes(range(32))
        string = did.did_key_from_raw(did._X25519_MULTICODEC, raw)
        document = did.resolve(string)
        self.assertEqual(document["verificationMethod"][0]["type"], "Multikey")
        self.assertEqual(document["keyAgreement"],
                         [string + "#" + string.split(":")[-1]])
        self.assertNotIn("authentication", document)
        self.assertNotIn("assertionMethod", document)


class TestTheRefusals(unittest.TestCase):
    def test_p384_bytes_that_are_not_a_point_are_refused(self):
        # 49 raw zeros are the right length and carry the right multicodec prefix.
        # The old refusal here was by name; the one that matters is this one.
        string = "did:key:z" + did._b58encode(did._P384_MULTICODEC + bytes(49))
        with self.assertRaises(did.DIDError) as caught:
            did.resolve(string)
        self.assertIn("prefix", str(caught.exception))

    def test_an_unknown_prefix_is_refused_with_its_bytes(self):
        string = "did:key:z" + did._b58encode(b"\x99\x01" + bytes(32))
        with self.assertRaises(did.DIDError) as caught:
            did.resolve(string)
        self.assertIn("9901", str(caught.exception))

    def test_the_wrong_length_for_the_type_is_refused(self):
        for prefix, length in ((did._SECP256K1_MULTICODEC, 33),
                               (did._P256_MULTICODEC, 33),
                               (did._ED25519_MULTICODEC, 32),
                               (did._X25519_MULTICODEC, 32)):
            string = "did:key:z" + did._b58encode(prefix + bytes(length - 1))
            with self.assertRaises(did.DIDError) as caught:
                did.resolve(string)
            self.assertIn("carries", str(caught.exception))
            self.assertIn("got", str(caught.exception))

    def test_a_supplied_did_that_the_bytes_do_not_give_is_refused(self):
        with self.assertRaises(did.DIDError) as caught:
            did.did_key_document_for(did._SECP256K1_MULTICODEC,
                                     did._multibase_decode(BARE_SECP256K1)[1],
                                     "did:key:z6MkpTHR8VNsBxYAAWhut2Geadd9jSwuBV8xRoAnwWsdvktH")
        self.assertIn("not the supplied", str(caught.exception))

    def test_only_one_multicodec_table_exists(self):
        """did:plc used to keep its own copy of the prefix table; two copies drift."""
        with open(os.path.join(_REPO, "uibc_core", "did_plc.py"), encoding="utf-8") as handle:
            source = handle.read()
        for literal in ("\\xe7\\x01", "\\x80\\x24", "_KEY_PREFIXES"):
            self.assertNotIn(literal, source)

    def test_a_non_key_did_is_not_a_key(self):
        with self.assertRaises(did.DIDError):
            did.did_key_curve("did:web:example.com")


class TestOneTableForTwoReaders(unittest.TestCase):
    def test_the_same_key_decodes_whether_it_arrives_as_a_did_or_as_a_multibase(self):
        a = did.ecdsa_public_key(SECP256K1)
        b = did.ecdsa_public_key(BARE_SECP256K1)
        self.assertEqual(a[0], "secp256k1")
        self.assertEqual(a[1].public_numbers(), b[1].public_numbers())

    def test_a_published_operation_signature_verifies_through_the_did_key_path(self):
        """The plc round verified four operations with its own decoder. This round
        removed that decoder; the same fixture must still verify, through did:key."""
        index = 0
        data = fixture_entries()
        entry = data["entries"][index]
        operation = entry["operation"]
        signature = plc._decode_signature(operation["sig"])
        digest = plc.unsigned_digest(operation)
        rotation = operation["rotationKeys"]
        verified = []
        for key in rotation:
            curve, public_key = did.ecdsa_public_key(key)
            r = int.from_bytes(signature[:32], "big")
            s = int.from_bytes(signature[32:], "big")
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import ec, utils
            try:
                public_key.verify(utils.encode_dss_signature(r, s), digest,
                                  ec.ECDSA(utils.Prehashed(hashes.SHA256())))
                verified.append((key, curve))
            except Exception:
                continue
        self.assertEqual(len(verified), 1)
        self.assertEqual(verified[0][1], "secp256k1")
        self.assertEqual(verified[0][0], rotation[1])
        self.assertEqual(plc.verify_operation(data["did"], operation, entry["cid"])["state"],
                         "VERIFIED")


class TestSignaturesOnBothCurves(unittest.TestCase):
    def _round_trip(self, curve_factory, prefix, expected_curve):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec, utils

        private = ec.generate_private_key(curve_factory())
        compressed = private.public_key().public_bytes(
            encoding=__import__("cryptography.hazmat.primitives.serialization",
                                fromlist=["Encoding"]).Encoding.X962,
            format=__import__("cryptography.hazmat.primitives.serialization",
                              fromlist=["PublicFormat"]).PublicFormat.CompressedPoint)
        string = did.did_key_from_raw(prefix, compressed)
        curve, public_key = did.ecdsa_public_key(string)
        self.assertEqual(curve, expected_curve)
        message = b"uibc-core did:key round trip"
        signature = private.sign(message, ec.ECDSA(hashes.SHA256()))
        public_key.verify(signature, message, ec.ECDSA(hashes.SHA256()))
        # and a raw r||s form round trips to the same DER
        r, s = utils.decode_dss_signature(signature)
        raw = r.to_bytes(len(compressed) - 1, "big") + s.to_bytes(len(compressed) - 1, "big")
        self.assertEqual(len(raw), 2 * (len(compressed) - 1))
        public_key.verify(utils.encode_dss_signature(
            int.from_bytes(raw[:len(raw) // 2], "big"),
            int.from_bytes(raw[len(raw) // 2:], "big")), message, ec.ECDSA(hashes.SHA256()))

    def test_secp256k1(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        self._round_trip(ec.SECP256K1, did._SECP256K1_MULTICODEC, "secp256k1")

    def test_p256(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        self._round_trip(ec.SECP256R1, did._P256_MULTICODEC, "p256")


if __name__ == "__main__":
    unittest.main()
