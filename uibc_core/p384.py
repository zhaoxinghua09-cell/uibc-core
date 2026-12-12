"""P-384 (secp384r1) point arithmetic, so a did:key p384 key is checked, not waved through.

Round 64 handled four did:key types and refused p384-pub (0x1201) *by name*. A
named refusal is honest, but it is also a statement that this build knows what
p384 is and has decided not to look. The moment we accept the prefix, the only
thing standing between a 49-byte blob and a verification method is whether that
blob is a point on the curve -- and a compressed point is just a claim about
`x`, with `y` derived. Accepting it without checking would be the round-64
multicodec lesson in a different costume: a value that looks right, carried
forward because nothing looked.

So this module does the look: it decodes the compressed point, puts it back on
the curve, and refuses when it does not land.

Round 71 adds signing and verification, because "this curve is here" and "this
curve can sign" are different claims and only the first one was true. The
encoding decisions that a curve module usually leaves to its caller are made
here and named: sha384 as the digest, r||s (48 bytes each, 96 total) as the
canonical wire form, DER only as an interoperability door, and RFC 6979 so that
signing the same message twice does not silently leak the key.
"""

from .did import DIDError

# SEC 2 / FIPS 186-4 domain parameters for secp384r1.
P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFFFF0000000000000000FFFFFFFF
A = P - 3
B = 0xB3312FA7E23EE7E4988E056BE3F82D19181D9C6EFE8141120314088F5013875AC656398D8A2ED19D2A85C8EDD3EC2AEF
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFC7634D81F4372DDF581A0DB248B0A77AECEC196ACCC52973
GX = 0xAA87CA22BE8B05378EB1C71EF320AD746E1D3B628BA79B9859F741E082542A385502F25DBF55296C3A545E3872760AB7
GY = 0x3617DE4A96262C6F5D9E98BF9292DC29F8F41DBD289A147CE9DA3113B5F0B8C00A60B1CE1D7E819D7A431D7C90EA0E5F
G = (GX, GY)
INFINITY = None

FIELD_BYTES = 48
COMPRESSED_BYTES = 49  # 0x02/0x03 prefix plus 48 bytes of x


def _b64url_encode(raw):
    """base64url without padding, the JWK convention."""
    import base64
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _inv(a):
    return pow(a % P, P - 2, P)


def _inv_n(a):
    """Inverse modulo the group order; the signature equations live there, not mod P."""
    return pow(a % N, N - 2, N)


def is_on_curve(point):
    """True if `point` is (x, y) on secp384r1; the curve identity is not a point."""
    if point is INFINITY:
        return False
    x, y = point
    return (y * y) % P == (x * x % P * x - 3 * x + B) % P


def add(p1, p2):
    """Group addition on secp384r1; INFINITY is the identity."""
    if p1 is INFINITY:
        return p2
    if p2 is INFINITY:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2 and (y1 + y2) % P == 0:
        return INFINITY
    if p1 == p2:
        lam = (3 * x1 * x1 + A) * _inv(2 * y1) % P
    else:
        lam = (y2 - y1) * _inv(x2 - x1) % P
    x3 = (lam * lam - x1 - x2) % P
    return (x3, (lam * (x1 - x3) - y1) % P)


def mul(k, point=G):
    """Scalar multiplication. `k % N == 0` yields INFINITY; a negative scalar is refused."""
    if not isinstance(k, int):
        raise DIDError("scalar must be an integer")
    if k < 0:
        # Refusing rather than computing -k * G and negating: a negative scalar in
        # a key or signature is not a value any of these formats can express, and
        # quietly normalising it hides where it came from.
        raise DIDError("negative scalar")
    k %= N
    result, base = INFINITY, point
    while k:
        if k & 1:
            result = add(result, base)
        base = add(base, base)
        k >>= 1
    return result


def _sqrt(a):
    """Square root modulo P. P % 4 == 3, so one exponentiation suffices."""
    root = pow(a % P, (P + 1) // 4, P)
    return root if (root * root) % P == a % P else None


def decompress(raw):
    """Decode a 49-byte compressed point to (x, y), refusing anything off the curve.

    The two prefixes are the two square roots of x^3 - 3x + B: 0x02 selects the
    even y, 0x03 the odd one. An uncompressed or hybrid form (0x04/0x06/0x07) is
    refused by name -- did:key's table says compressed, and accepting a longer
    form would mean two encodings of one key reaching the same verification
    method with different multibase strings.
    """
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise DIDError("a compressed P-384 point is %d bytes, got %r"
                       % (COMPRESSED_BYTES, len(raw) if raw is not None else 0))
    prefix = raw[0]
    # The prefix verdict comes before the length verdict: an uncompressed point is
    # 97 bytes, and calling that "the wrong length" would leave a reader thinking
    # a 97-byte uncompressed key is acceptable if only it were 49.
    if prefix in (0x04, 0x06, 0x07):
        raise DIDError("uncompressed P-384 points are not a did:key encoding; "
                       "expected 0x02 or 0x03")
    if prefix not in (0x02, 0x03):
        raise DIDError("not a compressed point prefix: 0x%02x" % prefix)
    if len(raw) != COMPRESSED_BYTES:
        raise DIDError("a compressed P-384 point is %d bytes, got %r"
                       % (COMPRESSED_BYTES, len(raw)))
    body = raw[1:]
    x = int.from_bytes(body, "big")
    if x >= P:
        raise DIDError("x is not reduced modulo P (%d bytes, >= P)" % FIELD_BYTES)
    y = _sqrt((x * x % P * x - 3 * x + B) % P)
    if y is None:
        raise DIDError("x is not the abscissa of any point on secp384r1")
    if (y & 1) != (prefix & 1):
        y = P - y
    point = (x, y)
    if not is_on_curve(point):
        raise DIDError("decoded point is not on secp384r1")
    return point


def compress(point):
    """Encode a point as 0x02/0x03 || x, the encoding did:key carries."""
    if point is INFINITY:
        raise DIDError("the point at infinity has no compressed encoding")
    if not is_on_curve(point):
        raise DIDError("cannot encode a point that is not on secp384r1")
    x, y = point
    return (bytes([0x02 | (y & 1)]) + x.to_bytes(FIELD_BYTES, "big"))


def jwk(point):
    """The public JWK for this point, for callers that need one (JsonWebKey2020)."""
    if not is_on_curve(point):
        raise DIDError("cannot express a point that is not on secp384r1")
    return {"kty": "EC", "crv": "P-384",
            "x": _b64url_encode(point[0].to_bytes(FIELD_BYTES, "big")),
            "y": _b64url_encode(point[1].to_bytes(FIELD_BYTES, "big"))}


SIGNATURE_BYTES = 2 * FIELD_BYTES  # r || s, 48 + 48


def public_key(d):
    """The public point for a private scalar, refusing anything outside [1, n-1]."""
    if not isinstance(d, int):
        raise DIDError("a private scalar is an integer")
    if not 0 < d < N:
        raise DIDError("private scalar outside [1, n-1]")
    return mul(d)


def hash_message(message):
    """sha384, the digest this module signs. Named rather than assumed."""
    import hashlib
    if not isinstance(message, (bytes, bytearray)):
        raise DIDError("message must be bytes")
    return hashlib.sha384(bytes(message)).digest()


def _rfc6979_nonce(d, digest):
    """Deterministic nonce, RFC 6979 3.2 with HMAC-SHA384.

    A random nonce with a weak source repeats and reveals the key; a constant
    nonce reveals it outright. Deterministic derivation from (d, digest) neither
    repeats for different messages nor needs a random source.
    """
    import hashlib
    import hmac
    hlen = 48
    key = d.to_bytes(FIELD_BYTES, "big")
    h = (int.from_bytes(digest, "big") % N).to_bytes(FIELD_BYTES, "big")
    v = b"\x01" * hlen
    k = b"\x00" * hlen
    k = hmac.new(k, v + b"\x00" + key + h, hashlib.sha384).digest()
    v = hmac.new(k, v, hashlib.sha384).digest()
    k = hmac.new(k, v + b"\x01" + key + h, hashlib.sha384).digest()
    v = hmac.new(k, v, hashlib.sha384).digest()
    while True:
        v = hmac.new(k, v, hashlib.sha384).digest()
        candidate = int.from_bytes(v, "big")
        if 0 < candidate < N:
            return candidate
        k = hmac.new(k, v + b"\x00", hashlib.sha384).digest()
        v = hmac.new(k, v, hashlib.sha384).digest()


def sign(d, message, nonce=None):
    """Sign with ECDSA over sha384; returns r || s as 96 bytes."""
    if not 0 < d < N:
        raise DIDError("private scalar outside [1, n-1]")
    digest = hash_message(message)
    k = _rfc6979_nonce(d, digest) if nonce is None else nonce
    if not isinstance(k, int) or not 0 < k < N:
        raise DIDError("nonce outside [1, n-1]")
    point = mul(k)
    if point is INFINITY:  # pragma: no cover - k is in range, so this cannot happen
        raise DIDError("nonce produced the point at infinity")
    r = point[0] % N
    e = int.from_bytes(digest, "big")
    s = _inv_n(k) * (e + r * d) % N
    # r or s being zero is not a signature, and retrying silently would hide the
    # input that produced it; refuse by name instead.
    if r == 0 or s == 0:
        raise DIDError("signature component was zero; the nonce is not usable")
    return r.to_bytes(FIELD_BYTES, "big") + s.to_bytes(FIELD_BYTES, "big")


def _der_int(value):
    raw = value.to_bytes((value.bit_length() + 7) // 8 or 1, "big")
    if raw[0] & 0x80:
        raw = b"\x00" + raw
    return b"\x02" + bytes([len(raw)]) + raw


def encode_der(signature):
    """DER, for the many verifiers that speak only that."""
    r, s = split_signature(signature)
    body = _der_int(r) + _der_int(s)
    return b"\x30" + bytes([len(body)]) + body


def _parse_der_int(rest):
    if not rest or rest[0] != 0x02 or len(rest) < 3:
        raise DIDError("expected an INTEGER in the signature DER")
    length = rest[1]
    if len(rest) < 2 + length:
        raise DIDError("signature DER is shorter than its INTEGER length says")
    raw = rest[2:2 + length]
    # A negative integer is not a signature component, and a leading zero byte
    # beyond the one a positive integer needs is a second encoding of one value.
    if raw[0] & 0x80:
        raise DIDError("signature component is negative in DER")
    if len(raw) > 1 and raw[0] == 0x00 and not (raw[1] & 0x80):
        raise DIDError("signature component is not canonically encoded in DER")
    return int.from_bytes(raw, "big"), rest[2 + length:]


def decode_der(der):
    """r, s from DER, refusing trailing bytes and non-canonical integers."""
    if not isinstance(der, (bytes, bytearray)) or not der:
        raise DIDError("DER signature must be bytes")
    if der[0] != 0x30:
        raise DIDError("DER signature must start with a SEQUENCE")
    length = der[1]
    if len(der) != 2 + length:
        raise DIDError("DER signature length says " + str(length) + " bytes, got "
                       + str(len(der) - 2))
    r, rest = _parse_der_int(der[2:])
    s, rest = _parse_der_int(rest)
    if rest:
        raise DIDError("trailing bytes after the two integers")
    return r, s


def split_signature(signature):
    """r, s from either the 96-byte r||s form or DER, refusing anything else."""
    if not isinstance(signature, (bytes, bytearray)) or not signature:
        raise DIDError("a signature is bytes")
    if len(signature) == SIGNATURE_BYTES:
        r = int.from_bytes(signature[:FIELD_BYTES], "big")
        s = int.from_bytes(signature[FIELD_BYTES:], "big")
    else:
        r, s = decode_der(signature)
    if not 0 < r < N or not 0 < s < N:
        raise DIDError("signature component outside [1, n-1]")
    return r, s


def verify(point, message, signature):
    """True only if `signature` verifies over sha384(message) under `point`.

    A malformed signature raises: it is not evidence about the message, and
    answering False for it would let a caller read "wrong key" where the truth is
    "unreadable bytes".
    """
    if not is_on_curve(point):
        raise DIDError("cannot verify under a point that is not on secp384r1")
    r, s = split_signature(signature)
    digest = hash_message(message)
    e = int.from_bytes(digest, "big")
    w = _inv_n(s)
    u1 = e * w % N
    u2 = r * w % N
    candidate = add(mul(u1), mul(u2, point))
    if candidate is INFINITY:
        return False
    return candidate[0] % N == r


SPEC = {
    "curve": "secp384r1",
    "encodings_accepted": ["compressed (0x02/0x03 || x, 49 bytes)"],
    "encodings_refused": ["uncompressed (0x04 || x || y)", "hybrid (0x06/0x07)"],
    "signs": {"digest": "sha384", "wire_form": "r || s, 96 bytes",
              "der": "read and written only for interop",
              "nonce": "RFC 6979 (HMAC-SHA384) unless the caller passes one"},
    "not_checked": ["whether the point has small order (cofactor is 1, so every "
                    "on-curve point is in the group)",
                    "low-S: FIPS 186-4 has no such convention for P-384, so "
                    "neither a signature nor a refusal is invented here"],
}
