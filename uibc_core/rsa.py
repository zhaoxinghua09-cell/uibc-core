"""RSA verification: a key that is only checked for shape is not a key that verifies.

Rounds 69 and 70 looked at the RSA JWK and said what it would not judge -- shape
of n and e, modulus size reported rather than floored. That leaves a gap that
reads as a capability: a resolver could carry an RSA JWK into a document and a
caller would have no way to learn that nothing in this repository ever verifies
a signature under it.

So this module verifies. The scheme is named because there are two and they are
not interchangeable: RSASSA-PKCS1-v1_5 (RFC 8017 8.2), which is what this does,
and RSASSA-PSS (RFC 8017 8.1), which is not implemented here and is refused by
name rather than answered False -- "this signature is not by that key" and
"this signature is a scheme nobody here reads" are different facts.

The padding check is done on the whole block, not on a substring: a verifier
that scans for the digest and ignores what precedes it accepts a block with
fewer than eight 0xFF bytes, which is exactly the BERserk-class forgive.
"""

from .did import DIDError

# DigestInfo OIDs, RFC 8017 9.2 note 1.
DIGEST_OIDS = {
    "sha1": bytes.fromhex("2b0e03021a"),
    "sha256": bytes.fromhex("608648016503040201"),
    "sha384": bytes.fromhex("608648016503040202"),
    "sha512": bytes.fromhex("608648016503040203"),
}

OID_TO_NAME = {value: name for name, value in DIGEST_OIDS.items()}

MIN_PADDING_BYTES = 8


def digest_info(hash_name, digest):
    """DER DigestInfo for one digest, byte for byte as RFC 8017 9.2 defines it."""
    oid = DIGEST_OIDS[hash_name]
    # AlgorithmIdentifier: SEQUENCE { OID digestAlgorithm, NULL }
    algorithm = b"\x06" + bytes([len(oid)]) + oid + b"\x05\x00"
    algorithm = b"\x30" + bytes([len(algorithm)]) + algorithm
    octets = b"\x04" + bytes([len(digest)]) + digest
    body = algorithm + octets
    return b"\x30" + bytes([len(body)]) + body


def decode_digest_info(raw):
    """(hash_name, digest) from a DigestInfo, refusing anything non-canonical.

    Lengths here are all short-form by construction: the longest OID is 9 bytes
    and the longest digest 64, so a long-form length is a second encoding of
    something this function would also accept -- refused for the same reason
    round 68 refused two encodings of one key.
    """
    if len(raw) < 4 or raw[0] != 0x30:
        raise DIDError("DigestInfo must be a SEQUENCE")
    if len(raw) != 2 + raw[1]:
        raise DIDError("DigestInfo length says " + str(raw[1]) + " bytes, got "
                       + str(len(raw) - 2))
    rest = raw[2:]
    if len(rest) < 2 or rest[0] != 0x30:
        raise DIDError("DigestInfo must start with an AlgorithmIdentifier")
    algorithm_length = rest[1]
    algorithm, rest = rest[2:2 + algorithm_length], rest[2 + algorithm_length:]
    if len(algorithm) < 3 or algorithm[0] != 0x06:
        raise DIDError("AlgorithmIdentifier must start with an OID")
    oid_length = algorithm[1]
    oid = algorithm[2:2 + oid_length]
    tail = algorithm[2 + oid_length:]
    if tail and tail not in (b"\x05\x00",):
        raise DIDError("AlgorithmIdentifier carries parameters " + repr(tail)
                       + "; RFC 8017 9.2 allows only NULL (or absent)")
    if not rest or rest[0] != 0x04:
        raise DIDError("DigestInfo must end with an OCTET STRING")
    if len(rest) != 2 + rest[1]:
        raise DIDError("digest length says " + str(rest[1]) + " bytes, got "
                       + str(len(rest) - 2))
    name = OID_TO_NAME.get(oid)
    if name is None:
        raise DIDError("unrecognised digest OID " + oid.hex()
                       + "; this module knows sha1, sha256, sha384, sha512")
    return name, rest[2:]


def _block_length(n):
    return (n.bit_length() + 7) // 8


def verify_pkcs1_v15(n, e, message, signature, hash_name="sha256", digest=None):
    """True only if `signature` is RSASSA-PKCS1-v1_5 over `message` under (n, e).

    Refusals, and why they are refusals rather than False:

    * a signature whose length is not the modulus length, or whose value is not
      below n: not a signature about this key at all;
    * a block that does not begin 00 01: another scheme (RSASSA-PSS is the
      likely one), and this module does not read it;
    * a DigestInfo whose OID names a different hash: the signature is over a
      digest this call did not ask for, which is a fact about the signature, not
      about the message.

    False is reserved for exactly one case: a well-formed v1.5 block with the
    requested digest algorithm whose digest does not match.
    """
    if hash_name not in DIGEST_OIDS:
        raise DIDError("unknown hash name " + repr(hash_name)
                       + "; this module knows " + ", ".join(sorted(DIGEST_OIDS)))
    if not isinstance(n, int) or not isinstance(e, int) or n < 3 or e < 3:
        raise DIDError("RSA verification needs n >= 3 and e >= 3")
    if not isinstance(signature, (bytes, bytearray)):
        raise DIDError("a signature is bytes")
    length = _block_length(n)
    if len(signature) != length:
        raise DIDError("signature is " + str(len(signature))
                       + " bytes; this modulus takes " + str(length))
    value = int.from_bytes(signature, "big")
    if value >= n:
        raise DIDError("signature value is not below the modulus")
    if digest is None:
        import hashlib
        if not isinstance(message, (bytes, bytearray)):
            raise DIDError("message must be bytes")
        digest = hashlib.new(hash_name, bytes(message)).digest()
    expected = digest_info(hash_name, digest)
    block = pow(value, e, n).to_bytes(length, "big")
    if block[0] != 0x00 or block[1] != 0x01:
        raise DIDError("block does not start 00 01; this is not an "
                       "RSASSA-PKCS1-v1_5 signature (RSASSA-PSS is not read here)")
    index = 2
    while index < length and block[index] == 0xFF:
        index += 1
    if index == length or block[index] != 0x00:
        raise DIDError("padding is not a run of 0xFF ending in a 0x00 separator")
    padding_bytes = index - 2
    if padding_bytes < MIN_PADDING_BYTES:
        raise DIDError("padding is " + str(padding_bytes) + " bytes; RFC 8017 "
                       "requires at least " + str(MIN_PADDING_BYTES))
    payload = block[index + 1:]
    if payload != expected:
        # A well-formed block of the right shape but a different digest: either
        # the message differs or the key does. Distinguishing those two needs
        # the private key, so the answer is False and stays there.
        try:
            found_name, found_digest = decode_digest_info(payload)
        except DIDError:
            return False
        if found_name != hash_name:
            raise DIDError("signature carries a " + found_name + " DigestInfo; "
                           "this call asked for " + hash_name)
        return False
    return True


SPEC = {
    "schemes_verified": ["RSASSA-PKCS1-v1_5 (RFC 8017 8.2)"],
    "schemes_refused": ["RSASSA-PSS (RFC 8017 8.1): refused by name, not answered False"],
    "digests": sorted(DIGEST_OIDS),
    "padding": "checked as a whole block: 00 01, at least 8 0xFF, 0x00, DigestInfo",
    "not_checked": [
        "modulus size (reported by jwk_curves, not floored here)",
        "whether n is a product of two primes: no primality work in this module",
        "signature creation: signing needs a private exponent and a blinding "
        "decision, neither of which belongs in a resolver",
    ],
}
