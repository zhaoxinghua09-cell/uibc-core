"""One key, several identifiers: compare the key material, not the strings.

`did:key` and `did:jwk` both put a public key inside the identifier, and both
resolve offline, so the same key can be named twice and nothing in this
repository could tell whether the two names agree. A pinning or rotation check
comparing resolved documents would compare JSON text -- `publicKeyMultibase`
against `publicKeyJwk` -- and two encodings of one key would look like two keys,
while the same *bytes* under a different curve (Ed25519 and X25519 share a
32-byte format) would look like one.

So this module canonicalises both to the same shape and compares that:

* EC -- the curve name plus the affine point (x, y). did:key carries a
  *compressed* point; did:jwk carries x and y separately. Decompressing the
  first means the two encodings land in the same representation, which is the
  whole point: the encoding differs, the key does not.
* OKP -- the curve name plus the raw bytes. The curve name is not decoration: a
  32-byte Ed25519 key and a 32-byte X25519 key can be byte-identical and are not
  the same key, and they authorise different things (`authentication` vs
  `keyAgreement`).
* RSA -- n and e as integers.

Nothing here fetches, and nothing here decides who controls a key; it decides
whether two identifiers name the same key material.
"""

from __future__ import annotations

import hashlib

from .did import DIDError

MULTICODEC_TO_KIND = {
    b"\xed\x01": ("OKP", "Ed25519"),
    b"\xec\x01": ("OKP", "X25519"),
    b"\xe7\x01": ("EC", "secp256k1"),
    b"\x80\x24": ("EC", "P-256"),
    b"\x81\x24": ("EC", "P-384"),
}


class NotComparable(DIDError):
    """The identifier's method is not one this comparison can read.

    Distinct from "different key": an answer of `same=False` for a method this
    module cannot read would be a claim it is in no position to make.
    """


def _sqrt_mod(value, prime, label):
    """Square root modulo a prime with p % 4 == 3 -- one exponentiation."""
    if prime % 4 != 3:
        raise DIDError("%s's prime is not 3 mod 4; this sqrt does not apply" % label)
    root = pow(value % prime, (prime + 1) // 4, prime)
    return root if (root * root) % prime == value % prime else None


def _curve(name):
    from . import jwk_curves
    prime, a, b, width = jwk_curves.EC_CURVES[name]
    return prime, a, b, width


def _decompress(curve, raw):
    """Compressed point bytes -> (x, y), refusing anything that is not a point."""
    from .did import DIDError as _Err
    prime, a, b, width = _curve(curve)
    if len(raw) != width + 1 or raw[0] not in (0x02, 0x03):
        raise _Err("%s key is not a compressed point: %d bytes, prefix 0x%02x"
                   % (curve, len(raw), raw[0]))
    x = int.from_bytes(raw[1:], "big")
    if x >= prime:
        raise _Err("%s x is not reduced modulo the field prime" % curve)
    y = _sqrt_mod((x * x % prime * x + a * x + b) % prime, prime, curve)
    if y is None:
        raise _Err("%s x is the abscissa of no point on the curve" % curve)
    if (y & 1) != (raw[0] & 1):
        y = prime - y
    return x, y


def canonical(did):
    """Return the key material of a did:key or did:jwk as a comparable dict."""
    from . import did as did_mod
    method, ident = did_mod.parse(did)
    if method == "key":
        prefix, raw = did_mod._multibase_decode(ident)
        if prefix not in MULTICODEC_TO_KIND:
            raise NotComparable("did:key multicodec %s is not one this comparison knows"
                                % prefix.hex())
        kty, crv = MULTICODEC_TO_KIND[prefix]
        if kty == "OKP":
            return {"kty": "OKP", "crv": crv, "x": bytes(raw)}
        x, y = _decompress(crv, bytes(raw))
        return {"kty": "EC", "crv": crv, "x": x, "y": y}
    if method == "jwk":
        document = did_mod.did_jwk_document(did)
        jwk = document["verificationMethod"][0]["publicKeyJwk"]
        kty = jwk["kty"]
        if kty == "OKP":
            return {"kty": "OKP", "crv": jwk["crv"],
                    "x": did_mod._b64url_decode(jwk["x"])}
        if kty == "EC":
            from . import jwk_curves  # local import: jwk_curves imports did
            crv, x, y = jwk_curves.validate_ec(jwk)
            return {"kty": "EC", "crv": crv, "x": x, "y": y}
        if kty == "RSA":
            n = int.from_bytes(did_mod._b64url_decode(jwk["n"]), "big")
            e = int.from_bytes(did_mod._b64url_decode(jwk["e"]), "big")
            return {"kty": "RSA", "n": n, "e": e}
        raise NotComparable("kty %r is not comparable here" % (kty,))
    raise NotComparable("did:%s is not an identifier that carries its key; "
                        "this comparison reads did:key and did:jwk" % method)


def _normalised(material):
    """A stable string form, so nothing depends on dict order or ints vs bytes."""
    parts = [material["kty"], material.get("crv", "")]
    for member in ("x", "y", "n", "e"):
        if member in material:
            value = material[member]
            if isinstance(value, int):
                parts.append("%s=%d" % (member, value))
            else:
                parts.append("%s=%s" % (member, value.hex()))
    return "|".join(parts)


def fingerprint(did):
    """A stable fingerprint of the key, so two encodings of one key match."""
    text = _normalised(canonical(did))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def same_key(first, second):
    """True if the two identifiers name the same key material.

    Refuses (raises NotComparable) rather than answering False for a method this
    module cannot read: False is a statement about the keys, and a method nobody
    parsed is not evidence of one.
    """
    left = canonical(first)
    right = canonical(second)
    return _normalised(left) == _normalised(right)


SPEC = {
    "methods_compared": ["did:key", "did:jwk"],
    "normalised_to": ["EC: (crv, x, y)", "OKP: (crv, x)", "RSA: (n, e)"],
    "not_checked": [
        "who controls the key; this compares material, not authority",
        "whether the two identifiers belong to the same document or controller",
    ],
    "why_decompress": "did:key carries compressed points, did:jwk carries x and y; "
                      "comparing strings would call one key two",
}
