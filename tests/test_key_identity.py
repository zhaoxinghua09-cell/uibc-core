"""One key under two names: did:key and did:jwk must be compared as material.

Two encodings of one key are the normal case -- did:key carries a compressed
point, did:jwk carries x and y -- and a pinning check that compares JSON text
would call them two keys. The mirror failure is worse: Ed25519 and X25519 public
keys are both 32 bytes, and a pair can be byte-identical while authorising
completely different things (`authentication` vs `keyAgreement`).

So the comparison is on (kty, crv, material), with EC normalised through
decompression.
"""

from __future__ import annotations

import base64
import json

import pytest

from uibc_core import did, ed25519, key_identity, p384

try:
    from cryptography.hazmat.primitives.asymmetric import ec

    HAVE_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover
    HAVE_CRYPTOGRAPHY = False

requires_cryptography = pytest.mark.skipif(
    not HAVE_CRYPTOGRAPHY, reason="cryptography is not installed")


def _b64(value, width):
    return base64.urlsafe_b64encode(value.to_bytes(width, "big")).decode().rstrip("=")


def _jwk_did(jwk):
    blob = json.dumps(jwk, separators=(",", ":")).encode()
    return "did:jwk:" + base64.urlsafe_b64encode(blob).decode().rstrip("=")


def _key_did_p384(k):
    point = p384.mul(k)
    return "did:key:z" + did._b58encode(did._P384_MULTICODEC + p384.compress(point))


def _jwk_p384(k):
    x, y = p384.mul(k)
    return _jwk_did({"kty": "EC", "crv": "P-384", "x": _b64(x, 48), "y": _b64(y, 48)})


class TestTheSameKeyUnderTwoNames:
    def test_p384_key_and_jwk_agree(self):
        for k in (1, 5, 0xDEADBEEF):
            assert key_identity.same_key(_key_did_p384(k), _jwk_p384(k))

    def test_the_fingerprints_are_the_same_string_for_both_encodings(self):
        assert key_identity.fingerprint(_key_did_p384(7)) \
            == key_identity.fingerprint(_jwk_p384(7))

    def test_the_fingerprint_is_stable_across_calls(self):
        first = key_identity.fingerprint(_key_did_p384(11))
        assert first == key_identity.fingerprint(_key_did_p384(11))
        assert first.startswith("sha256:") and len(first) == len("sha256:") + 64

    def test_a_different_scalar_is_a_different_key(self):
        assert not key_identity.same_key(_key_did_p384(2), _jwk_p384(3))

    def test_ed25519_key_and_jwk_agree(self):
        raw = bytes(range(32))
        key = "did:key:z" + did._b58encode(b"\xed\x01" + raw)
        jwk = _jwk_did({"kty": "OKP", "crv": "Ed25519",
                        "x": base64.urlsafe_b64encode(raw).decode().rstrip("=")})
        assert key_identity.same_key(key, jwk)


class TestTheTrap:
    def test_ed25519_and_x25519_with_identical_bytes_are_not_the_same_key(self):
        # Same bytes, different crv. This is the assertion a byte-length check
        # cannot make, and it is why the curve name is part of the material.
        raw = bytes(range(32))
        ed = "did:key:z" + did._b58encode(b"\xed\x01" + raw)
        x = "did:key:z" + did._b58encode(b"\xec\x01" + raw)
        assert not key_identity.same_key(ed, x)
        assert key_identity.fingerprint(ed) != key_identity.fingerprint(x)

    def test_x25519_and_ed25519_jwk_differ_too(self):
        raw = bytes(range(32))
        token = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        ed = _jwk_did({"kty": "OKP", "crv": "Ed25519", "x": token})
        x = _jwk_did({"kty": "OKP", "crv": "X25519", "x": token})
        assert not key_identity.same_key(ed, x)

    def test_the_same_point_under_two_curve_names_differs(self):
        # P-384 point 5 written as a P-256 claim: refused by width first, but
        # even if it were expressible, the crv is part of the material.
        jwk = {"kty": "EC", "crv": "P-256", "x": _b64(p384.mul(5)[0], 48),
               "y": _b64(p384.mul(5)[1], 48)}
        with pytest.raises(did.DIDError) as caught:
            key_identity.canonical(_jwk_did(jwk))
        assert "P-256 needs 32" in str(caught.value)


class TestTheRefusals:
    def test_a_method_that_does_not_carry_its_key_is_not_comparable(self):
        # Answering False here would be a claim about keys this module never read.
        with pytest.raises(key_identity.NotComparable) as caught:
            key_identity.same_key("did:web:example.com", _key_did_p384(1))
        assert "did:web" in str(caught.value)

    def test_an_unknown_multicodec_is_not_comparable(self):
        unknown = "did:key:z" + did._b58encode(b"\x99\x01" + bytes(32))
        with pytest.raises(key_identity.NotComparable):
            key_identity.canonical(unknown)

    def test_an_off_curve_jwk_fails_in_the_validation_not_in_the_comparison(self):
        bogus = {"kty": "EC", "crv": "P-384",
                 "x": _b64(p384.mul(5)[0], 48), "y": _b64(p384.mul(5)[0], 48)}
        with pytest.raises(did.DIDError) as caught:
            key_identity.canonical(_jwk_did(bogus))
        assert "not a point" in str(caught.value)

    def test_an_invalid_key_string_fails_on_decompression(self):
        # A prefix of 0x04 is not a compressed point; the comparison refuses to
        # invent a y for it.
        raw = b"\x04" + bytes(48)
        with pytest.raises(did.DIDError) as caught:
            key_identity.canonical("did:key:z" + did._b58encode(did._P384_MULTICODEC + raw))
        assert "compressed point" in str(caught.value)

    def test_a_point_off_the_curve_is_refused_by_name(self):
        # x = 1 on P-384: 1 + a*1 + b may or may not be a residue; skip if it is.
        from uibc_core import jwk_curves
        prime, a, b, _w = jwk_curves.EC_CURVES["P-384"]
        rhs = (1 + a + b) % prime
        root = pow(rhs, (prime + 1) // 4, prime)
        if (root * root) % prime == rhs:
            pytest.skip("x = 1 is on P-384; nothing to refuse")
        with pytest.raises(did.DIDError):
            key_identity.canonical("did:key:z"
                                   + did._b58encode(did._P384_MULTICODEC + b"\x02" + (1).to_bytes(48, "big")))


class TestRSA:
    def test_two_rsa_identifiers_with_the_same_numbers_agree(self):
        jwk = {"kty": "RSA", "n": _b64(323, 2), "e": _b64(65537, 3)}
        assert key_identity.same_key(_jwk_did(jwk), _jwk_did(jwk))

    def test_an_rsa_key_and_an_ec_key_are_not_the_same_key(self):
        rsa = _jwk_did({"kty": "RSA", "n": _b64(323, 2), "e": _b64(65537, 3)})
        assert not key_identity.same_key(rsa, _key_did_p384(1))

    def test_a_different_exponent_is_a_different_key(self):
        a = _jwk_did({"kty": "RSA", "n": _b64(323, 2), "e": _b64(65537, 3)})
        b = _jwk_did({"kty": "RSA", "n": _b64(323, 2), "e": _b64(3, 1)})
        assert not key_identity.same_key(a, b)


@requires_cryptography
class TestAgainstTheLibrary:
    def test_a_generated_p256_key_matches_across_both_encodings(self):
        key = ec.derive_private_key(0xC0FFEE, ec.SECP256R1())
        numbers = key.public_key().public_numbers()
        der = key.public_key().public_bytes(
            encoding=__import__("cryptography.hazmat.primitives.serialization",
                                fromlist=["Encoding"]).Encoding.X962,
            format=__import__("cryptography.hazmat.primitives.serialization",
                              fromlist=["PublicFormat"]).PublicFormat.CompressedPoint)
        did_key = "did:key:z" + did._b58encode(did._P256_MULTICODEC + der)
        did_jwk = _jwk_did({"kty": "EC", "crv": "P-256",
                            "x": _b64(numbers.x, 32), "y": _b64(numbers.y, 32)})
        assert key_identity.same_key(did_key, did_jwk)

    def test_a_generated_secp256k1_key_matches_across_both_encodings(self):
        key = ec.derive_private_key(0xBEEF, ec.SECP256K1())
        numbers = key.public_key().public_numbers()
        der = key.public_key().public_bytes(
            encoding=__import__("cryptography.hazmat.primitives.serialization",
                                fromlist=["Encoding"]).Encoding.X962,
            format=__import__("cryptography.hazmat.primitives.serialization",
                              fromlist=["PublicFormat"]).PublicFormat.CompressedPoint)
        did_key = "did:key:z" + did._b58encode(did._SECP256K1_MULTICODEC + der)
        did_jwk = _jwk_did({"kty": "EC", "crv": "secp256k1",
                            "x": _b64(numbers.x, 32), "y": _b64(numbers.y, 32)})
        assert key_identity.same_key(did_key, did_jwk)

    def test_an_ed25519_public_key_round_trips_through_the_repository_own_derivation(self):
        # ed25519.py is this repository's own implementation; the key here comes
        # from it rather than from a literal, so the comparison is over material
        # this build produced.
        public = ed25519.publickey(bytes(range(32)))
        key = "did:key:z" + did._b58encode(b"\xed\x01" + public)
        jwk = _jwk_did({"kty": "OKP", "crv": "Ed25519",
                        "x": base64.urlsafe_b64encode(public).decode().rstrip("=")})
        assert key_identity.same_key(key, jwk)


class TestTheSpec:
    def test_the_spec_says_what_is_not_checked(self):
        assert key_identity.SPEC["methods_compared"] == ["did:key", "did:jwk"]
        assert any("who controls" in item for item in key_identity.SPEC["not_checked"])
        assert "compressed" in key_identity.SPEC["why_decompress"]
