"""A JWK's `x`/`y` are a claim about a point; this module is where the claim is checked.

The gap this closes was found by an existing test: `test_did_jwk.py` built a
P-256 JWK from the same 32 bytes used twice, and the build produced a
JsonWebKey2020 verification method for it. Round 67 had just spent itself learning
that a 49-byte p384 blob is not a key until the point lands on the curve; the
same claim arrives at did:jwk through `crv` and two coordinates, and nothing was
looking.

Lengths here are asserted on the decoded bytes, not on the base64url string:
padding variants and truncated encodings make string length a poor proxy for the
thing the curve actually fixes.
"""

from __future__ import annotations

import base64
import json

import pytest

from uibc_core import did, jwk_curves

try:
    from cryptography.hazmat.primitives.asymmetric import ec

    HAVE_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover
    HAVE_CRYPTOGRAPHY = False

requires_cryptography = pytest.mark.skipif(
    not HAVE_CRYPTOGRAPHY, reason="cryptography is not installed")


def _b64(value, width=32):
    return base64.urlsafe_b64encode(value.to_bytes(width, "big")).decode().rstrip("=")


P256_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
          0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _ec(crv, x, y, width=32):
    return {"kty": "EC", "crv": crv, "x": _b64(x, width), "y": _b64(y, width)}


def _did_of(jwk):
    blob = json.dumps(jwk, separators=(",", ":")).encode()
    return "did:jwk:" + base64.urlsafe_b64encode(blob).decode().rstrip("=")


class TestThePointIsAPoint:
    def test_the_p256_generator_validates(self):
        crv, x, y = jwk_curves.validate_ec(_ec("P-256", *P256_G))
        self_check = (x, y) == P256_G
        assert crv == "P-256" and self_check

    def test_a_p384_point_validates(self):
        from uibc_core import p384
        point = p384.mul(9)
        width = p384.FIELD_BYTES
        jwk = {"kty": "EC", "crv": "P-384",
               "x": _b64(point[0], width), "y": _b64(point[1], width)}
        assert jwk_curves.validate(jwk) == "EC/P-384 point on curve"

    def test_a_secp256k1_point_validates(self):
        from uibc_core import eth_sig
        jwk = _ec("secp256k1", eth_sig.GX, eth_sig.GY)
        assert jwk_curves.validate(jwk) == "EC/secp256k1 point on curve"

    def test_the_same_bytes_twice_is_refused_for_p256(self):
        # The old test's "key". This is the whole round in one assertion.
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(_ec("P-256", P256_G[0], P256_G[0]))
        assert "not a point" in str(caught.value)

    def test_a_tampered_y_is_refused(self):
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(_ec("P-256", P256_G[0], P256_G[1] + 1))
        assert "not a point" in str(caught.value)

    def test_x_equal_to_the_prime_is_refused_as_unreduced(self):
        jwk = {"kty": "EC", "crv": "P-256",
               "x": _b64(jwk_curves.P256_P), "y": _b64(P256_G[1])}
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "reduced" in str(caught.value)

    def test_y_equal_to_the_prime_is_refused_as_unreduced(self):
        jwk = {"kty": "EC", "crv": "P-256",
               "x": _b64(P256_G[0]), "y": _b64(jwk_curves.P256_P)}
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "reduced" in str(caught.value)


class TestTheWidths:
    def test_a_31_byte_x_is_refused_even_when_it_would_decode(self):
        jwk = {"kty": "EC", "crv": "P-256",
               "x": _b64(P256_G[0] & ((1 << 248) - 1), 31), "y": _b64(P256_G[1])}
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "31 bytes" in str(caught.value)

    def test_a_48_byte_coordinate_in_p256_is_refused(self):
        jwk = {"kty": "EC", "crv": "P-256",
               "x": _b64(P256_G[0], 48), "y": _b64(P256_G[1], 48)}
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "P-256 needs 32" in str(caught.value)

    def test_a_32_byte_coordinate_in_p384_is_refused(self):
        jwk = _ec("P-384", *P256_G)
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "P-384 needs 48" in str(caught.value)

    def test_ed25519_needs_exactly_32_bytes(self):
        assert jwk_curves.validate({"kty": "OKP", "crv": "Ed25519", "x": _b64(1)}) \
            == "OKP/Ed25519 x 32 bytes"
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate({"kty": "OKP", "crv": "Ed25519", "x": _b64(1, 33)})
        assert "33 bytes" in str(caught.value)

    def test_ed448_needs_57_bytes(self):
        assert jwk_curves.validate({"kty": "OKP", "crv": "Ed448", "x": _b64(1, 57)}) \
            == "OKP/Ed448 x 57 bytes"
        with pytest.raises(did.DIDError):
            jwk_curves.validate({"kty": "OKP", "crv": "Ed448", "x": _b64(1, 32)})


class TestTheRefusalsByName:
    def test_an_unknown_curve_is_named_not_guessed(self):
        jwk = _ec("P-521", *P256_G)
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "P-521" in str(caught.value) and "can check" in str(caught.value)

    def test_an_unknown_okp_curve_is_named(self):
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate({"kty": "OKP", "crv": "Ed12345", "x": _b64(1)})
        assert "Ed12345" in str(caught.value)

    def test_rsa_is_refused_rather_than_passed_through(self):
        # Passing an unchecked kty through would make the resolver the component
        # that decides, which is the position this project keeps refusing.
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate({"kty": "RSA", "n": _b64(1, 256), "e": "AQAB"})
        assert "RSA" in str(caught.value)

    def test_a_missing_crv_is_refused(self):
        with pytest.raises(did.DIDError):
            jwk_curves.validate({"kty": "EC", "x": _b64(P256_G[0]), "y": _b64(P256_G[1])})

    def test_a_missing_y_is_refused_rather_than_decompressed(self):
        # JWK has no compressed EC form; deriving y from x here would invent an
        # encoding the format does not have.
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate({"kty": "EC", "crv": "P-256", "x": _b64(P256_G[0])})
        assert "'y'" in str(caught.value)

    def test_the_spec_lists_both_kinds_and_says_what_is_not_checked(self):
        assert jwk_curves.SPEC["kty_supported"] == ["EC", "OKP"]
        assert "P-256" in jwk_curves.SPEC["ec_curves"]
        assert any("RSA" in item for item in jwk_curves.SPEC["not_checked"])


class TestThroughDidJwk:
    def test_a_valid_p256_jwk_resolves(self):
        document = did.resolve(_did_of(_ec("P-256", *P256_G)))
        assert document["verificationMethod"][0]["publicKeyJwk"]["crv"] == "P-256"

    def test_an_off_curve_p256_jwk_reaches_no_document(self):
        with pytest.raises(did.DIDError) as caught:
            did.resolve(_did_of(_ec("P-256", P256_G[0], P256_G[0])))
        assert "not a point" in str(caught.value)

    def test_a_p384_jwk_resolves_and_its_public_key_extracts(self):
        if not HAVE_CRYPTOGRAPHY:
            pytest.skip("cryptography is not installed")
        from cryptography.hazmat.primitives.asymmetric import ec
        key = ec.derive_private_key(21, ec.SECP384R1())
        numbers = key.public_key().public_numbers()
        document = did.resolve(_did_of({"kty": "EC", "crv": "P-384",
                                        "x": _b64(numbers.x, 48),
                                        "y": _b64(numbers.y, 48)}))
        assert document["id"].startswith("did:jwk:")


@requires_cryptography
class TestAgainstTheLibrary:
    def test_a_generated_p256_key_validates(self):
        for private_value in (1, 2, 12345, 0xDEADBEEF):
            key = ec.derive_private_key(private_value, ec.SECP256R1())
            numbers = key.public_key().public_numbers()
            jwk = _ec("P-256", numbers.x, numbers.y)
            assert jwk_curves.validate(jwk) == "EC/P-256 point on curve"

    def test_a_generated_p384_key_validates(self):
        key = ec.derive_private_key(7, ec.SECP384R1())
        numbers = key.public_key().public_numbers()
        jwk = {"kty": "EC", "crv": "P-384",
               "x": _b64(numbers.x, 48), "y": _b64(numbers.y, 48)}
        assert jwk_curves.validate(jwk) == "EC/P-384 point on curve"

    def test_the_library_refuses_every_coordinate_this_module_refuses(self):
        # Independent implementation, same verdict. A check that only agrees with
        # itself proves nothing.
        key = ec.derive_private_key(3, ec.SECP256R1())
        numbers = key.public_key().public_numbers()
        for dx, dy in ((0, 0), (1, P256_G[1] + 1), (numbers.x + 1, numbers.y)):
            jwk = {"kty": "EC", "crv": "P-256", "x": _b64(dx), "y": _b64(dy)}
            with pytest.raises(did.DIDError):
                jwk_curves.validate(jwk)
            with pytest.raises(ValueError):
                ec.EllipticCurvePublicNumbers(dx, dy, ec.SECP256R1()) \
                    .public_key()
