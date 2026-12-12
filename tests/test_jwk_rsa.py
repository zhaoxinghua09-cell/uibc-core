"""RSA public JWK shape: what a `did:jwk` may carry under `kty: RSA`.

Round 68 refused RSA outright, which is honest and shallow: the refusal named a
kty nobody was looking at. This round looks, and the interesting part is what it
does *not* say.

Two rules here are spec rules, not taste:

* RFC 7518 6.3.1.1: `n` and `e` are unsigned big-endian **without leading zero
  octets**. A leading 0x00 encodes the same number non-canonically, so two
  different identifiers would name one key -- and anything keyed on the
  identifier (pinning, deduplication) would see two.
* An even exponent has no inverse modulo an even-totient group, and e = 1 makes
  the signature *be* the message: every check passes. Neither is "a weak key",
  they are "not RSA at all".

What it does not say: anything about modulus size. A 4-bit modulus passes the
shape check and the return value says so. That is deliberate -- a size floor is
a policy, and this repository keeps policy floors where they can be named and
audited rather than inside the component whose job is to report.
"""

from __future__ import annotations

import base64
import json

import pytest

from uibc_core import did, jwk_curves

try:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    HAVE_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover
    HAVE_CRYPTOGRAPHY = False

requires_cryptography = pytest.mark.skipif(
    not HAVE_CRYPTOGRAPHY, reason="cryptography is not installed")

E_65537 = 65537


def _b64_int(value, pad=0):
    raw = value.to_bytes((value.bit_length() + 7) // 8 or 1, "big")
    if pad:
        raw = b"\x00" * pad + raw
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _rsa_jwk(n, e):
    return {"kty": "RSA", "n": _b64_int(n), "e": _b64_int(e)}


def _did_of(jwk):
    blob = json.dumps(jwk, separators=(",", ":")).encode()
    return "did:jwk:" + base64.urlsafe_b64encode(blob).decode().rstrip("=")


# A 4-bit modulus: 15 = 3 * 5. Shape-valid, useless. It is here to prove the
# check reports rather than judges.
TINY_N = 323  # 17 * 19


class TestTheShapeRules:
    def test_a_well_formed_pair_validates(self):
        bits, exponent = jwk_curves.validate_rsa(_rsa_jwk(0xDEADBEEF * 2 + 1, E_65537))
        assert exponent == E_65537
        assert bits >= 32

    def test_the_default_exponent_is_the_one_everyone_uses(self):
        report = jwk_curves.validate(_rsa_jwk(TINY_N, E_65537))
        assert report == "RSA/9-bit modulus, e=65537 (size not judged)"

    def test_a_leading_zero_octet_in_n_is_refused(self):
        jwk = {"kty": "RSA", "n": _b64_int(TINY_N, pad=1), "e": _b64_int(E_65537)}
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "leading zeros" in str(caught.value) or "zero octet" in str(caught.value)

    def test_a_leading_zero_octet_in_e_is_refused(self):
        jwk = {"kty": "RSA", "n": _b64_int(TINY_N), "e": _b64_int(E_65537, pad=2)}
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(jwk)
        assert "zero octet" in str(caught.value)

    def test_an_even_modulus_is_refused(self):
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(_rsa_jwk(TINY_N + 1, E_65537))
        assert "even" in str(caught.value)

    def test_an_even_exponent_is_refused(self):
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(_rsa_jwk(TINY_N, 4))
        assert "even" in str(caught.value)

    def test_an_exponent_of_one_is_refused(self):
        # With e = 1 the signature is the message; a verifier that accepts it
        # accepts everything, which is indistinguishable from accepting nothing.
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(_rsa_jwk(TINY_N, 1))
        assert "e = 1" in str(caught.value)

    def test_an_exponent_beyond_the_bound_is_refused(self):
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate(_rsa_jwk(TINY_N, 2 ** 32 + 1))
        assert "outside" in str(caught.value)

    def test_a_missing_member_is_refused_and_named(self):
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate({"kty": "RSA", "n": _b64_int(TINY_N)})
        assert "'e'" in str(caught.value)
        # The refusal used to say "EC JWK", whatever the kty was.
        assert str(caught.value).startswith("RSA JWK")

    def test_a_missing_modulus_names_rsa_not_a_curve(self):
        with pytest.raises(did.DIDError) as caught:
            jwk_curves.validate({"kty": "RSA", "e": _b64_int(E_65537)})
        assert "RSA JWK has no 'n'" in str(caught.value)

    def test_a_modulus_below_three_is_refused(self):
        # No policy floor here: 3 is 11 in binary and already odd; below that
        # there is no odd factor at all, so the value cannot be a modulus.
        for n in (1, 2):
            with pytest.raises(did.DIDError) as caught:
                jwk_curves.validate(_rsa_jwk(n, E_65537))
            assert "below 3" in str(caught.value) or "has an odd factor" in str(caught.value)


class TestWhatItDeliberatelyDoesNotJudge:
    def test_a_tiny_modulus_is_reported_not_refused(self):
        # The point of this test is the absence of a refusal. A resolver that
        # silently drops a 1024-bit key has made a policy decision inside the
        # component that is supposed to report; the floor belongs somewhere it
        # can be named.
        report = jwk_curves.validate(_rsa_jwk(TINY_N, E_65537))
        assert "9-bit" in report
        assert "not judged" in report

    def test_a_1024_bit_modulus_also_passes_the_shape_check(self):
        n = (1 << 1023) + 1  # odd, 1024 bits
        report = jwk_curves.validate(_rsa_jwk(n, E_65537))
        assert "1024-bit" in report

    def test_primality_of_the_modulus_is_out_of_scope(self):
        # 323 is 17*19 and passes; 21 is 3*7 and passes; neither is "checked".
        for n in (TINY_N, 21, 33):
            assert "not judged" in jwk_curves.validate(_rsa_jwk(n, E_65537))


class TestThroughDidJwk:
    def test_a_well_formed_rsa_jwk_resolves(self):
        document = did.resolve(_did_of(_rsa_jwk(TINY_N, E_65537)))
        jwk = document["verificationMethod"][0]["publicKeyJwk"]
        assert jwk["kty"] == "RSA"
        assert document["id"].startswith("did:jwk:")

    def test_an_even_exponent_reaches_no_document(self):
        with pytest.raises(did.DIDError) as caught:
            did.resolve(_did_of(_rsa_jwk(TINY_N, 2)))
        assert "even" in str(caught.value)

    def test_private_members_are_still_refused_before_the_shape_check(self):
        # `d` belongs to the private key; did:jwk refuses it regardless of kty,
        # and this ordering keeps the leak refusal the first word a caller hears.
        with pytest.raises(did.DIDError) as caught:
            did.resolve(_did_of({"kty": "RSA", "n": _b64_int(TINY_N),
                                 "e": _b64_int(E_65537), "d": _b64_int(3)}))
        assert "private key members" in str(caught.value)


@requires_cryptography
class TestAgainstTheLibrary:
    def test_a_generated_2048_bit_key_validates_and_really_signs(self):
        key = rsa.generate_private_key(public_exponent=E_65537, key_size=2048)
        numbers = key.public_key().public_numbers()
        report = jwk_curves.validate(_rsa_jwk(numbers.n, numbers.e))
        assert report.startswith("RSA/2048-bit modulus, e=65537")
        signature = key.sign(b"shape is not enough", padding.PKCS1v15(), hashes.SHA256())
        key.public_key().verify(signature, b"shape is not enough",
                                padding.PKCS1v15(), hashes.SHA256())

    def test_a_generated_key_that_was_tampered_with_is_refused(self):
        key = rsa.generate_private_key(public_exponent=E_65537, key_size=2048)
        numbers = key.public_key().public_numbers()
        with pytest.raises(did.DIDError):
            jwk_curves.validate(_rsa_jwk(numbers.n + 1, numbers.e))  # even modulus
        with pytest.raises(did.DIDError):
            jwk_curves.validate(_rsa_jwk(numbers.n, numbers.e + 1))  # even exponent

    def test_the_library_and_this_module_agree_on_the_exponent_bound(self):
        with pytest.raises(ValueError):
            rsa.RSAPublicNumbers(2, 0xDEADBEEF * 2 + 1).public_key()
        with pytest.raises(did.DIDError):
            jwk_curves.validate(_rsa_jwk(TINY_N, 0xDEADBEEF * 2))
