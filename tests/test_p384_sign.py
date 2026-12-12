"""P-384 signing: the library and this module have to agree in both directions."""

import unittest

try:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    HAVE_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover - the CI image installs it
    HAVE_CRYPTOGRAPHY = False

from uibc_core import p384
from uibc_core.did import DIDError

D = 0x0C1D2E3F4A5B6C7D8E9F00112233445566778899AABBCCDDEEFF10203040506


class TestSignAndVerify(unittest.TestCase):
    def test_a_signature_verifies_under_the_key_that_made_it(self):
        point = p384.public_key(D)
        signature = p384.sign(D, b"a message")
        self.assertEqual(len(signature), p384.SIGNATURE_BYTES)
        self.assertTrue(p384.verify(point, b"a message", signature))

    def test_a_different_message_does_not_verify(self):
        point = p384.public_key(D)
        signature = p384.sign(D, b"a message")
        self.assertFalse(p384.verify(point, b"a messagf", signature))

    def test_a_different_key_does_not_verify(self):
        signature = p384.sign(D, b"a message")
        self.assertFalse(p384.verify(p384.public_key(D + 1), b"a message", signature))

    def test_every_byte_of_the_signature_matters(self):
        point = p384.public_key(D)
        signature = p384.sign(D, b"a message")
        for index in (0, 47, 48, 95):
            flipped = bytearray(signature)
            flipped[index] ^= 0x01
            self.assertFalse(p384.verify(point, b"a message", bytes(flipped)),
                             "a one-bit change at byte " + str(index) + " still verified")

    def test_signing_the_same_message_twice_gives_the_same_bytes(self):
        # RFC 6979: determinism is the point. A random nonce here would make this
        # test flaky and would leave the key exposed to a weak random source.
        self.assertEqual(p384.sign(D, b"a message"), p384.sign(D, b"a message"))

    def test_different_messages_get_different_nonces(self):
        first = p384.sign(D, b"one")
        second = p384.sign(D, b"two")
        self.assertNotEqual(first[:48], second[:48])

    def test_a_caller_supplied_nonce_is_used_and_refused_out_of_range(self):
        point = p384.public_key(D)
        signature = p384.sign(D, b"a message", nonce=7)
        self.assertTrue(p384.verify(point, b"a message", signature))
        for bad in (0, p384.N, -1):
            with self.assertRaises(DIDError):
                p384.sign(D, b"a message", nonce=bad)


class TestAgainstAGoldenRfc6979Vector(unittest.TestCase):
    def test_the_nonce_is_rfc6979_and_not_merely_deterministic(self):
        # A nonce that is deterministic but not RFC 6979 would still sign and
        # verify; it would just not be the algorithm this module claims. The
        # fixture was produced by the independent `ecdsa` 0.19.2 package
        # (sign_deterministic, sha384, NIST384p), not by this code.
        import json
        import os
        path = os.path.join("tests", "fixtures", "p384-rfc6979.json")
        with open(path, encoding="utf-8") as handle:
            fixture = json.load(handle)
        d = int(fixture["d"], 16)
        signature = p384.sign(d, fixture["message"].encode("ascii"))
        self.assertEqual(signature.hex(), fixture["signature_hex"])
        self.assertTrue(p384.verify(p384.public_key(d),
                                    fixture["message"].encode("ascii"), signature))


class TestRefusals(unittest.TestCase):
    def test_a_private_scalar_outside_the_range_is_refused(self):
        for bad in (0, p384.N, p384.N + 1, -5):
            with self.assertRaises(DIDError):
                p384.public_key(bad)

    def test_r_or_s_outside_the_range_is_refused_not_answered_false(self):
        # False would read as "wrong key"; the truth is the bytes are not a
        # signature at all.
        point = p384.public_key(D)
        good = p384.sign(D, b"a message")
        for r, s in ((0, int.from_bytes(good[48:], "big")),
                     (int.from_bytes(good[:48], "big"), 0),
                     (p384.N, 1),
                     (1, p384.N)):
            raw = r.to_bytes(48, "big") + s.to_bytes(48, "big")
            with self.assertRaises(DIDError):
                p384.verify(point, b"a message", raw)

    def test_a_point_off_the_curve_is_refused(self):
        with self.assertRaises(DIDError):
            p384.verify((1, 1), b"a message", p384.sign(D, b"a message"))

    def test_the_message_must_be_bytes(self):
        with self.assertRaises(DIDError):
            p384.sign(D, "a string")


class TestDer(unittest.TestCase):
    def test_der_round_trips(self):
        signature = p384.sign(D, b"a message")
        der = p384.encode_der(signature)
        self.assertEqual(p384.decode_der(der), p384.split_signature(signature))

    def test_der_is_accepted_by_verify(self):
        point = p384.public_key(D)
        signature = p384.sign(D, b"a message")
        self.assertTrue(p384.verify(point, b"a message", p384.encode_der(signature)))

    def test_a_non_canonical_der_integer_is_refused(self):
        # 0x00 0x7f encodes the same number as 0x7f; two encodings of one
        # signature are the round-68 lesson in a different costume.
        body = b"\x02\x02\x00\x7f" + b"\x02\x01\x01"
        der = b"\x30" + bytes([len(body)]) + body
        with self.assertRaises(DIDError):
            p384.decode_der(der)

    def test_trailing_bytes_after_the_integers_are_refused(self):
        good = p384.encode_der(p384.sign(D, b"a message"))
        with self.assertRaises(DIDError):
            p384.decode_der(good + b"\x00")

    def test_a_der_integer_with_a_wrong_length_byte_is_refused(self):
        body = b"\x02\x05\x01" + b"\x02\x01\x01"
        der = b"\x30" + bytes([len(body)]) + body
        with self.assertRaises(DIDError):
            p384.decode_der(der)


@unittest.skipUnless(HAVE_CRYPTOGRAPHY, "cryptography is not installed")
class TestAgainstTheLibrary(unittest.TestCase):
    def setUp(self):
        self.library = ec.derive_private_key(D, ec.SECP384R1())
        self.point = p384.public_key(D)
        library_point = self.library.public_key().public_numbers()
        self.assertEqual(
            (library_point.x, library_point.y), self.point,
            "the library and this module disagree about the public point for one scalar")

    def test_the_library_accepts_what_this_module_signs(self):
        der = p384.encode_der(p384.sign(D, b"a message"))
        self.library.public_key().verify(der, b"a message", ec.ECDSA(hashes.SHA384()))

    def test_this_module_accepts_what_the_library_signs(self):
        der = self.library.sign(b"a message", ec.ECDSA(hashes.SHA384()))
        r, s = decode_dss_signature(der)
        raw = r.to_bytes(48, "big") + s.to_bytes(48, "big")
        self.assertTrue(p384.verify(self.point, b"a message", raw))

    def test_the_library_rejects_a_tampered_message_signature(self):
        der = p384.encode_der(p384.sign(D, b"a message"))
        with self.assertRaises(Exception):
            self.library.public_key().verify(der, b"another message", ec.ECDSA(hashes.SHA384()))


class TestTheSpecSaysWhatItCarries(unittest.TestCase):
    def test_the_spec_names_the_digest_and_the_wire_form(self):
        self.assertEqual(p384.SPEC["signs"]["digest"], "sha384")
        self.assertIn("r || s", p384.SPEC["signs"]["wire_form"])

    def test_the_low_s_question_is_named_as_unchecked(self):
        self.assertTrue(any("low-S" in line for line in p384.SPEC["not_checked"]))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
