"""RSA verification: what it accepts, and the four things it refuses by name."""

import hashlib
import unittest

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa as crypto_rsa
    HAVE_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover - the CI image installs it
    HAVE_CRYPTOGRAPHY = False

from uibc_core import rsa as R
from uibc_core.did import DIDError


@unittest.skipUnless(HAVE_CRYPTOGRAPHY, "cryptography is not installed")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = crypto_rsa.generate_private_key(public_exponent=65537, key_size=2048)
        numbers = cls.key.public_key().public_numbers()
        cls.n, cls.e = numbers.n, numbers.e
        cls.d = cls.key.private_numbers().d

    def sign(self, message, hash_alg=hashes.SHA256(), scheme=None):
        return self.key.sign(message, scheme or padding.PKCS1v15(), hash_alg)

    def craft(self, block):
        """Sign an arbitrary block with the private exponent: a forger with the key.

        This is how the padding floor gets tested honestly -- a verifier that
        accepts a made-up block cannot be probed from the outside otherwise.
        """
        length = (self.n.bit_length() + 7) // 8
        self.assertEqual(len(block), length, "crafted block must be modulus length")
        return pow(int.from_bytes(block, "big"), self.d, self.n).to_bytes(length, "big")


class TestVerifies(Base):
    def test_a_real_signature_verifies(self):
        signature = self.sign(b"a message")
        self.assertTrue(R.verify_pkcs1_v15(self.n, self.e, b"a message", signature))

    def test_each_digest_the_module_names(self):
        for name, algorithm in (("sha256", hashes.SHA256()),
                                ("sha384", hashes.SHA384()),
                                ("sha512", hashes.SHA512())):
            signature = self.sign(b"a message", algorithm)
            self.assertTrue(
                R.verify_pkcs1_v15(self.n, self.e, b"a message", signature, hash_name=name),
                name + " did not verify")

    def test_a_precomputed_digest_is_accepted_too(self):
        signature = self.sign(b"a message", hashes.SHA256())
        digest = hashlib.sha256(b"a message").digest()
        self.assertTrue(R.verify_pkcs1_v15(self.n, self.e, None, signature, digest=digest))

    def test_an_empty_message_signs_and_verifies(self):
        signature = self.sign(b"")
        self.assertTrue(R.verify_pkcs1_v15(self.n, self.e, b"", signature))


class TestAnswersFalse(Base):
    def test_a_different_message_does_not_verify(self):
        signature = self.sign(b"a message")
        self.assertFalse(R.verify_pkcs1_v15(self.n, self.e, b"another message", signature))

    def test_a_different_key_does_not_verify(self):
        other = crypto_rsa.generate_private_key(public_exponent=65537, key_size=2048)
        numbers = other.public_key().public_numbers()
        signature = self.sign(b"a message")
        try:
            result = R.verify_pkcs1_v15(numbers.n, numbers.e, b"a message", signature)
        except DIDError:
            # A block under the wrong modulus usually decomposes to garbage and
            # is refused as "not a v1.5 block"; the assertion is that it never
            # comes back True.
            return
        self.assertFalse(result)


class TestRefuses(Base):
    def test_a_pss_signature_is_refused_by_name(self):
        signature = self.sign(
            b"a message",
            scheme=padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32))
        with self.assertRaises(DIDError) as caught:
            R.verify_pkcs1_v15(self.n, self.e, b"a message", signature)
        self.assertIn("PSS", str(caught.exception))

    def test_a_signature_of_the_wrong_length_is_refused(self):
        signature = self.sign(b"a message")
        with self.assertRaises(DIDError):
            R.verify_pkcs1_v15(self.n, self.e, b"a message", signature[:-1])

    def test_a_value_at_or_above_the_modulus_is_refused(self):
        length = (self.n.bit_length() + 7) // 8
        with self.assertRaises(DIDError):
            R.verify_pkcs1_v15(self.n, self.e, b"a message", self.n.to_bytes(length, "big"))

    def test_a_block_with_a_short_run_of_padding_is_refused(self):
        # The BERserk lesson: a verifier that only looks for the DigestInfo accepts
        # this. Seven 0xFF bytes instead of at least eight is not a legal block,
        # and it is signed correctly, so nothing but the padding floor stops it.
        length = (self.n.bit_length() + 7) // 8
        info = R.digest_info("sha256", hashlib.sha256(b"a message").digest())
        block = b"\x00\x01" + b"\xff" * 7 + b"\x00" + info
        block = block + b"\x00" * (length - len(block))
        forged = self.craft(block)
        with self.assertRaises(DIDError) as caught:
            R.verify_pkcs1_v15(self.n, self.e, b"a message", forged)
        self.assertIn("padding", str(caught.exception).lower())

    def test_a_block_with_no_separator_is_refused(self):
        length = (self.n.bit_length() + 7) // 8
        forged = self.craft(b"\x00\x01" + b"\xff" * (length - 2))
        with self.assertRaises(DIDError):
            R.verify_pkcs1_v15(self.n, self.e, b"a message", forged)

    def test_a_signature_over_another_digest_algorithm_is_refused_by_name(self):
        signature = self.sign(b"a message", hashes.SHA1())
        with self.assertRaises(DIDError) as caught:
            R.verify_pkcs1_v15(self.n, self.e, b"a message", signature, hash_name="sha256")
        self.assertIn("sha1", str(caught.exception))

    def test_an_unknown_hash_name_is_refused(self):
        with self.assertRaises(DIDError):
            R.verify_pkcs1_v15(self.n, self.e, b"a message", self.sign(b"a message"),
                               hash_name="md5")

    def test_a_weak_exponent_is_refused_before_any_arithmetic(self):
        for e in (1, 2):
            with self.assertRaises(DIDError):
                R.verify_pkcs1_v15(self.n, e, b"a message", b"\x00" * 256)


class TestDigestInfo(unittest.TestCase):
    def test_the_der_round_trips(self):
        digest = hashlib.sha256(b"a message").digest()
        self.assertEqual(R.decode_digest_info(R.digest_info("sha256", digest)),
                         ("sha256", digest))

    def test_the_known_sha256_digest_info_matches_the_rfc_bytes(self):
        # RFC 8017 9.2 note 1, checked against published constants rather than
        # against this module's own encoder.
        digest = bytes(range(32))
        encoded = R.digest_info("sha256", digest)
        self.assertEqual(encoded[:19].hex(), "3031300d060960864801650304020105000420")
        self.assertEqual(len(encoded), 51)

    def test_a_long_form_length_is_refused(self):
        with self.assertRaises(DIDError):
            R.decode_digest_info(b"\x30\x81\x31" + b"\x00" * 49)

    def test_parameters_other_than_null_are_refused(self):
        inner = b"\x06\x09" + R.DIGEST_OIDS["sha256"] + b"\x05\x00"
        with self.assertRaises(DIDError):
            R.decode_digest_info(b"\x30" + bytes([len(inner)]) + inner)


@unittest.skipUnless(HAVE_CRYPTOGRAPHY, "cryptography is not installed")
class TestEndToEndThroughADid(Base):
    def test_a_signature_verifies_against_the_rsa_key_inside_a_did_jwk(self):
        from uibc_core import did

        numbers = self.key.public_key().public_numbers()

        def b64url(value):
            import base64
            raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
            return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

        jwk = {"kty": "RSA", "n": b64url(numbers.n), "e": b64url(numbers.e)}
        import base64
        import json
        token = base64.urlsafe_b64encode(json.dumps(jwk).encode()).decode().rstrip("=")
        identifier = "did:jwk:" + token
        document = did.resolve(identifier)
        exported = document["verificationMethod"][0]["publicKeyJwk"]
        n = int.from_bytes(base64.urlsafe_b64decode(exported["n"] + "=="), "big")
        e = int.from_bytes(base64.urlsafe_b64decode(exported["e"] + "=="), "big")
        signature = self.sign(b"a message")
        self.assertTrue(R.verify_pkcs1_v15(n, e, b"a message", signature))


class TestSpec(unittest.TestCase):
    def test_pss_is_named_as_refused_not_as_unimplemented_silence(self):
        self.assertTrue(any("PSS" in line for line in R.SPEC["schemes_refused"]))

    def test_signing_is_named_as_absent(self):
        self.assertTrue(any("signature creation" in line for line in R.SPEC["not_checked"]))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
