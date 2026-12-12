"""The members a JWK must satisfy before it becomes a verification method.

`did:jwk` keeps the key inside the identifier, so resolving it is decoding. What
that decoding used to check was: is there a `kty`, and is there any private
member. It did not check that `x` and `y` are coordinates *of a point* -- and
round 67 spent a whole round learning that a coordinate pair is a claim, not a
point. The same claim arrives here by a different road.

The test that made this concrete: `{"kty":"EC","crv":"P-256","x":<32 bytes>,
"y":<same 32 bytes>}` resolved into a JsonWebKey2020 verification method and the
adapter answered INCONCLUSIVE ("the document arrived, the key could not be
extracted") for a key that does not exist. The correct answer is to not build the
document.

Checked here, per key type:

* EC -- `crv` is one of the three this build knows (P-256, P-384, secp256k1);
  `x` and `y` are present, decode to exactly the field width, are less than the
  prime, and the pair lies on the curve. A missing `y` is refused rather than
  compressed-point-decoded: JWK has no compressed form for EC.
* OKP -- `crv` is one of Ed25519, Ed448, X25519, X448; `x` decodes to 32 bytes
  for the 25519 pair and 57 for the 448 pair.
* RSA -- `n` and `e` present, canonical (no leading zero octet, RFC 7518 6.3.1.1),
  `n` odd, `e` odd and within 3..2^32-1. The modulus size is reported and
  deliberately not judged.
* anything else -- refused by name, not passed through. An unknown `kty` cannot be
  "provisionally fine": a resolver that shrugs is the component that decides.
"""

from .did import DIDError

# (prime, a, b, field bytes). The `a` column is the one that had to be added:
# P-256 and P-384 have a = -3 while secp256k1 has a = 0, and a single hard-coded
# -3 rejected the secp256k1 generator outright. The table carries it rather than
# the formula assuming it.
P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B

OKP_WIDTHS = {
    "Ed25519": 32,
    "Ed448": 57,
    "X25519": 32,
    "X448": 57,
}


def _secp256k1():
    from . import did_ethr  # local import: keeps the module graph one-way
    return did_ethr.SECP256K1_P, 0, 7, 32


def _p384():
    from . import p384
    return p384.P, p384.A, p384.B, p384.FIELD_BYTES


EC_CURVES = {
    "P-256": (P256_P, P256_P - 3, P256_B, 32),
    "P-384": None,   # filled in below, from the module that owns those parameters
    "secp256k1": None,
}

# Filled at import time so the table is one object with three entries and no
# reader has to know which curve lives in which module.
EC_CURVES["P-384"] = _p384()
EC_CURVES["secp256k1"] = _secp256k1()


def _field_bytes(name):
    return EC_CURVES[name][3]


def _decode_member(jwk, member):
    """Decode one member, naming the kty in the refusal.

    The message used to read "EC JWK has no %r member" regardless of kty, which
    an RSA JWK without `n` was reported through: the reader is told about a curve
    problem for a key that has no curve.
    """
    from .did import _b64url_decode
    value = jwk.get(member)
    if not isinstance(value, str) or not value:
        raise DIDError("%s JWK has no %r member" % (jwk.get("kty"), member))
    return _b64url_decode(value)


def _on_curve(name, x, y):
    """y^2 = x^3 + a*x + b, with `a` read from the table rather than assumed."""
    prime, a, b, _width = EC_CURVES[name]
    return (y * y) % prime == (x * x % prime * x + a * x + b) % prime


def validate_ec(jwk):
    """Refuse an EC JWK whose coordinates are not a point; return (crv, x, y)."""
    crv = jwk.get("crv")
    if not isinstance(crv, str) or not crv:
        raise DIDError("EC JWK has no 'crv' member")
    if crv not in EC_CURVES:
        raise DIDError("EC curve %r is not one this build can check; known: %s"
                       % (crv, ", ".join(sorted(EC_CURVES))))
    width = _field_bytes(crv)
    prime, _a, _b, _width = EC_CURVES[crv]
    x = int.from_bytes(_decode_member(jwk, "x"), "big")
    y = int.from_bytes(_decode_member(jwk, "y"), "big")
    # The length is checked on the decoded bytes, not on the base64url string:
    # base64url has several spellings for one byte string (padding, and for
    # some encoders a length that only decodes within a byte), and a string
    # length check would refuse valid keys while accepting some invalid ones.
    for member, value in (("x", x), ("y", y)):
        raw_len = len(_decode_member(jwk, member))
        if raw_len != width:
            raise DIDError("%s JWK %r is %d bytes, %s needs %d"
                           % (crv, member, raw_len, crv, width))
        if value >= prime:
            raise DIDError("%s JWK %r is not reduced modulo the field prime"
                           % (crv, member))
    if not _on_curve(crv, x, y):
        raise DIDError("the %s coordinates in this JWK are not a point on the curve "
                       "(x, y did not satisfy y^2 = x^3 + ax + b)" % crv)
    return crv, x, y


def validate_okp(jwk):
    """Refuse an OKP JWK whose `x` is the wrong width; return (crv, x bytes)."""
    crv = jwk.get("crv")
    if not isinstance(crv, str) or not crv:
        raise DIDError("OKP JWK has no 'crv' member")
    if crv not in OKP_WIDTHS:
        raise DIDError("OKP curve %r is not one this build knows; known: %s"
                       % (crv, ", ".join(sorted(OKP_WIDTHS))))
    raw = _decode_member(jwk, "x")
    if len(raw) != OKP_WIDTHS[crv]:
        raise DIDError("%s JWK 'x' is %d bytes, %s needs %d"
                       % (crv, len(raw), crv, OKP_WIDTHS[crv]))
    return crv, raw


RSA_MIN_EXPONENT = 3
RSA_MAX_EXPONENT = 2 ** 32 - 1


def validate_rsa(jwk):
    """Check the shape of an RSA public JWK; return (modulus bits, exponent).

    Shape only. The exponent is bounded (odd, 3 <= e <= 2^32-1) because an even
    or unit exponent is not RSA at all: with e = 1 the "signature" is the message
    and every verification passes. The modulus size is *reported*, not judged --
    a resolver that silently drops a 1024-bit key has made a policy decision
    inside the component that is supposed to report, and this repository keeps
    its policy floors where they can be named and audited.
    """
    n_raw = _decode_member(jwk, "n")
    e_raw = _decode_member(jwk, "e")
    if int.from_bytes(n_raw, "big") < 3:
        raise DIDError("RSA JWK 'n' is %d; no modulus below 3 has an odd factor"
                       % int.from_bytes(n_raw, "big"))
    for member, raw in (("n", n_raw), ("e", e_raw)):
        if raw[0] == 0x00:
            raise DIDError("RSA JWK %r starts with a zero octet; RFC 7518 6.3.1.1 "
                           "encodes these unsigned big-endian without leading zeros" % member)
    modulus = int.from_bytes(n_raw, "big")
    exponent = int.from_bytes(e_raw, "big")
    if modulus % 2 == 0:
        raise DIDError("RSA JWK 'n' is even; an RSA modulus is the product of two "
                       "odd primes")
    if exponent % 2 == 0:
        raise DIDError("RSA JWK 'e' is even (%d); no inverse exists for an even exponent "
                       "modulo an even-totient group, so nothing verifies uniquely"
                       % exponent)
    if exponent == 1:
        raise DIDError("RSA JWK 'e' is 1: with e = 1 the signature *is* the message and "
                       "every check passes; that is not a key")
    if not RSA_MIN_EXPONENT <= exponent <= RSA_MAX_EXPONENT:
        raise DIDError("RSA JWK 'e' is %d, outside %d..%d"
                       % (exponent, RSA_MIN_EXPONENT, RSA_MAX_EXPONENT))
    return modulus.bit_length(), exponent


def validate(jwk):
    """Dispatch on `kty`. Returns a short description of what was checked."""
    kty = jwk.get("kty")
    if kty == "EC":
        crv, _x, _y = validate_ec(jwk)
        return "EC/%s point on curve" % crv
    if kty == "OKP":
        crv, raw = validate_okp(jwk)
        return "OKP/%s x %d bytes" % (crv, len(raw))
    if kty == "RSA":
        bits, exponent = validate_rsa(jwk)
        return "RSA/%d-bit modulus, e=%d (size not judged)" % (bits, exponent)
    raise DIDError("kty %r is not one this build can validate; known: EC, OKP, RSA" % (kty,))


SPEC = {
    "kty_supported": ["EC", "OKP", "RSA"],
    "ec_curves": sorted(EC_CURVES),
    "okp_curves": sorted(OKP_WIDTHS),
    "not_checked": [
        "modulus size: reported (RSA/2048-bit, ...) but never refused, because a "
        "size floor is a policy and this repository keeps policy floors where they "
        "can be named and audited, not inside a resolver",
        "whether the modulus is a product of two primes (that is a private-key "
        "question; a public JWK does not carry it)",
        "whether the key is controlled by anyone (did:jwk binds by arithmetic only)",
    ],
}
