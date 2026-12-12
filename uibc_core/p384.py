"""P-384 (secp384r1) point arithmetic, so a did:key p384 key is checked, not waved through.

Round 64 handled four did:key types and refused p384-pub (0x1201) *by name*. A
named refusal is honest, but it is also a statement that this build knows what
p384 is and has decided not to look. The moment we accept the prefix, the only
thing standing between a 49-byte blob and a verification method is whether that
blob is a point on the curve -- and a compressed point is just a claim about
`x`, with `y` derived. Accepting it without checking would be the round-64
multicodec lesson in a different costume: a value that looks right, carried
forward because nothing looked.

So this module does the look. Nothing here signs or verifies: it decodes the
compressed point, puts it back on the curve, and refuses when it does not land.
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


SPEC = {
    "curve": "secp384r1",
    "encodings_accepted": ["compressed (0x02/0x03 || x, 49 bytes)"],
    "encodings_refused": ["uncompressed (0x04 || x || y)", "hybrid (0x06/0x07)"],
    "not_checked": ["whether the point has small order (cofactor is 1, so every "
                    "on-curve point is in the group)"],
}
