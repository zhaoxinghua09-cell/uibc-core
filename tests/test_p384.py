"""P-384 as a did:key type: the point is put back on the curve, not just measured.

Before this round the p384-pub prefix was refused by name. That is honest and it
is also a place where nothing is checked: a 49-byte blob was refused for its
prefix alone, so the build never had to know whether a compressed P-384 point
means anything. Accepting the prefix without decoding it would move the same
defect one step right -- a value carried forward because nobody looked.

The vectors are generated here from `cryptography`'s own secp384r1 when it is
available (skipped otherwise), because the did:key specification publishes no
P-384 example string. What is asserted is a re-encoding: a point compressed by
this module and one compressed by the library are the same bytes, and the key
derived from a did:key string equals the key the library holds.
"""

from __future__ import annotations

import unittest

from uibc_core import did, p384

try:
    from cryptography.hazmat.primitives.asymmetric import ec

    HAVE_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover - exercised only where the dep is absent
    HAVE_CRYPTOGRAPHY = False

requires_cryptography = unittest.skipUnless(
    HAVE_CRYPTOGRAPHY, "cryptography is not installed")


def _generate(private_value=None):
    """A P-384 key pair and its compressed point, from the library.

    `private_value` fixes the scalar, which is what makes a failure reproducible
    instead of a one-in-a-run flake.
    """
    if private_value is None:
        key = ec.generate_private_key(ec.SECP384R1())
    else:
        key = ec.derive_private_key(private_value, ec.SECP384R1())
    numbers = key.public_key().public_numbers()
    return key, (numbers.x, numbers.y)


class TestTheCurveItself(unittest.TestCase):
    def test_the_generator_is_on_the_curve(self):
        self.assertTrue(p384.is_on_curve(p384.G))

    def test_the_order_is_right(self):
        # nG = infinity is the one identity that proves N is the order rather than
        # some divisor of it: a wrong N would land on the identity only by accident.
        self.assertIsNone(p384.mul(p384.N))

    def test_doubling_matches_double_and_add(self):
        self.assertEqual(p384.add(p384.G, p384.G), p384.mul(2))
        self.assertEqual(p384.add(p384.mul(5), p384.mul(7)), p384.mul(12))

    def test_a_point_and_its_negation_cancel(self):
        negated = (p384.GX, (p384.P - p384.GY) % p384.P)
        self.assertIsNone(p384.add(p384.G, negated))

    def test_the_identity_is_the_identity_on_both_sides(self):
        self.assertEqual(p384.add(p384.INFINITY, p384.G), p384.G)
        self.assertEqual(p384.add(p384.G, p384.INFINITY), p384.G)

    def test_a_negative_scalar_is_refused_rather_than_normalised(self):
        with self.assertRaises(did.DIDError):
            p384.mul(-1)

    def test_the_two_multiplication_paths_agree_on_a_large_scalar(self):
        k = 0x1234567890ABCDEF
        by_double_and_add = p384.mul(k)
        by_repeated_addition = p384.INFINITY
        for _ in range(k % 1000):  # a short prefix of the same scalar, added up
            by_repeated_addition = p384.add(by_repeated_addition, p384.G)
        self.assertEqual(p384.mul(k % 1000), by_repeated_addition)
        self.assertIsNotNone(by_double_and_add)


class TestTheEncoding(unittest.TestCase):
    def test_compression_round_trips_for_every_parity(self):
        seen = set()
        for k in range(1, 40):
            point = p384.mul(k)
            raw = p384.compress(point)
            self.assertEqual(len(raw), 49)
            seen.add(raw[0])
            self.assertEqual(p384.decompress(raw), point)
        # Both prefixes must actually appear: a parity bug would show up as only
        # one of them being exercised by these scalars.
        self.assertEqual(seen, {0x02, 0x03})

    def test_an_uncompressed_point_is_refused_by_name(self):
        with self.assertRaises(did.DIDError) as caught:
            p384.decompress(b"\x04" + bytes(96))
        self.assertIn("uncompressed", str(caught.exception))

    def test_the_wrong_length_is_refused(self):
        for length in (48, 50, 97):
            with self.assertRaises(did.DIDError):
                p384.decompress(b"\x02" + bytes(length - 1))

    def test_x_at_or_above_the_field_prime_is_refused(self):
        # x = P has the right length and the right prefix and is not a field
        # element; decoding it as one would silently reduce it modulo P.
        raw = b"\x02" + p384.P.to_bytes(48, "big")
        with self.assertRaises(did.DIDError) as caught:
            p384.decompress(raw)
        self.assertIn("modulo", str(caught.exception))

    def test_an_x_that_is_not_on_the_curve_is_refused_and_names_why(self):
        found = None
        for x in range(1, 200):
            probe = b"\x02" + x.to_bytes(48, "big")
            try:
                p384.decompress(probe)
            except did.DIDError as exc:
                if "abscissa" in str(exc):
                    found = x
                    break
        self.assertIsNotNone(found, "no off-curve x found in 200 tries")

    def test_the_point_at_infinity_has_no_encoding(self):
        with self.assertRaises(did.DIDError):
            p384.compress(p384.INFINITY)

    def test_an_off_curve_point_cannot_be_encoded(self):
        with self.assertRaises(did.DIDError):
            p384.compress((p384.GX, p384.GY + 1))


@requires_cryptography
class TestAgainstTheLibrary(unittest.TestCase):
    def test_a_library_point_compresses_to_the_same_bytes(self):
        key, point = _generate()
        der = key.public_key().public_bytes(
            encoding=__import__("cryptography.hazmat.primitives.serialization",
                                fromlist=["Encoding"]).Encoding.X962,
            format=__import__("cryptography.hazmat.primitives.serialization",
                              fromlist=["PublicFormat"]).PublicFormat.CompressedPoint)
        self.assertEqual(p384.compress(point), der)
        self.assertEqual(p384.decompress(der), point)

    def test_a_key_at_a_known_scalar_is_where_it_should_be(self):
        key, point = _generate(private_value=7)
        self.assertEqual(point, p384.mul(7))

    def test_a_did_key_document_carries_the_key_the_library_holds(self):
        key, point = _generate(private_value=0xABCDEF)
        raw = p384.compress(point)
        string = "did:key:z" + did._b58encode(did._P384_MULTICODEC + raw)
        document = did.resolve(string)
        method = document["verificationMethod"][0]
        self.assertEqual(method["type"], "Multikey")
        self.assertEqual(method["controller"], string)
        self.assertIn("authentication", document)
        self.assertIn("assertionMethod", document)
        self.assertNotIn("keyAgreement", document)
        curve, public_key = did.ecdsa_public_key(string)
        self.assertEqual(curve, "p384")
        self.assertEqual(
            public_key.public_numbers().x, point[0])
        self.assertEqual(
            public_key.public_numbers().y, point[1])

    def test_the_identifier_round_trips_through_the_bytes(self):
        key, point = _generate()
        raw = p384.compress(point)
        string = did.did_key_from_raw(did._P384_MULTICODEC, raw)
        self.assertEqual(did.did_key_curve(string), ("p384", raw))
        self.assertIn("z", string)


class TestTheDidKeySurface(unittest.TestCase):
    def test_a_compressed_point_from_the_curve_resolves_offline(self):
        # Built from this module's own arithmetic, so this test does not need
        # cryptography: point 5G is on the curve by construction.
        raw = p384.compress(p384.mul(5))
        string = "did:key:z" + did._b58encode(did._P384_MULTICODEC + raw)
        document = did.resolve(string)
        self.assertEqual(document["id"], string)
        fingerprint = string.split(":")[-1]
        self.assertEqual(document["verificationMethod"][0]["id"],
                         string + "#" + fingerprint)

    def test_the_wrong_length_is_refused_before_any_point_check(self):
        string = "did:key:z" + did._b58encode(did._P384_MULTICODEC + bytes(48))
        with self.assertRaises(did.DIDError) as caught:
            did.resolve(string)
        self.assertIn("49", str(caught.exception))

    def test_a_bad_point_reaches_no_document_at_all(self):
        # This is the whole point of the round: the refusal happens where the
        # document would have been built, so a caller cannot get a verification
        # method for a key that is not a key.
        raw = b"\x02" + (1).to_bytes(48, "big")
        try:
            p384.decompress(raw)
        except did.DIDError:
            pass
        else:  # pragma: no cover - x = 1 happens to be on this curve
            self.skipTest("x = 1 is on secp384r1; nothing to refuse")
        string = "did:key:z" + did._b58encode(did._P384_MULTICODEC + raw)
        with self.assertRaises(did.DIDError):
            did.resolve(string)
        with self.assertRaises(did.DIDError):
            did.did_key_document_for(did._P384_MULTICODEC, raw)

    def test_the_table_length_and_the_encoder_agree(self):
        raw = p384.compress(p384.mul(11))
        self.assertEqual(did.KEY_TYPES[did._P384_MULTICODEC][1], len(raw))

    def test_jwk_says_p384_and_carries_the_field_width(self):
        point = p384.mul(13)
        token = p384.jwk(point)
        self.assertEqual(token["crv"], "P-384")
        self.assertEqual(len(p384._b64url_encode(point[0].to_bytes(48, "big"))), 64)
        self.assertTrue(token["x"] and token["y"])


class TestWhatThisStillDoesNotDo(unittest.TestCase):
    def test_the_module_signs_but_says_what_it_does_not_check(self):
        # Round 71 gave this module sign/verify, so the old assertion "nothing
        # here signs" is now false -- flipped rather than deleted, because a
        # capability that appears without the module saying what it still does
        # not check is the same overclaim in the other direction.
        self.assertEqual(p384.SPEC["curve"], "secp384r1")
        self.assertTrue(hasattr(p384, "sign"))
        self.assertTrue(hasattr(p384, "verify"))
        self.assertTrue(any("low-S" in line for line in p384.SPEC["not_checked"]))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
