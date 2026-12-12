# -*- coding: utf-8 -*-
"""secp256k1 public-key recovery, and the did:ethr signature check it enables.

Round 65 got `did:ethr` as far as "the identifier is checkable offline". This
round closes the other half of that sentence: `EcdsaSecp256k1RecoveryMethod2020`
is the verification type every `did:ethr` document uses, and it is called
*recovery* for a reason — the document carries no public key, only an address,
so a signature has to be turned back into a key, and the key into an address,
before anything can be compared. That is a different operation from
verification, and no amount of `cryptography.verify()` substitutes for it:
verify takes a public key you already have.

The arithmetic from `did:ethr` is reused, not copied — `SECP256K1_P` and
`checksum_address` come from that module, because two copies of a curve
constant drift exactly the way two copies of a multicodec table did.

What is deliberately strict, and why:

* `r` and `s` must be in `[1, n-1]`. Zero is not a scalar; out of range is not
  a signature.
* recovery id 2 or 3 means "x = r + n", which requires `r < p - n` — a window
  about 2^-127 wide. Refused by name instead of silently computed, because a
  signature carrying 2 or 3 is not a signature Ethereum produces, and quietly
  honouring it would make a malformed v work.
* EIP-155 `v` (35 and up) encodes the chain id it was signed for. When a
  signature says chain 1 and the DID says `0x89`, the two are not the same
  identity context; that is reported, not smoothed over.
* high-`s` is **flagged, not refused**. EIP-2 bans it in transactions; for
  `personal_sign` messages it is a valid ECDSA signature and plenty of
  libraries emit it. Refusing would break real messages; staying silent would
  hide a malleability detail, so it lands in the result as `high_s`.

What this does not do: no transaction decoding (`v` is read, not derived from
an unsigned transaction), no chain query, no key rotation history.
"""

from .did_ethr import SECP256K1_P, checksum_address
from .keccak import keccak_256

SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8

INFINITY = None

SPEC = {
    "source": "https://www.secp256k1.org / SEC 2 v2, and EIP-191 / EIP-155 for the two wrappers",
    "checked": [
        "signature scalars in range and the curve equation",
        "public-key recovery from (hash, r, s, recovery id)",
        "address comparison against a did:ethr identifier",
        "EIP-191 personal_sign prefix and length",
        "EIP-155 chain id carried by v",
    ],
    "not_checked": [
        "that the chain named by the signature actually has that state",
        "transaction payload decoding (v is read, not derived)",
        "anything about the ERC-1056 registry",
    ],
}


class SignatureError(ValueError):
    """Not a signature this build can use."""


def _inv(value, modulus):
    if value % modulus == 0:
        raise SignatureError("no inverse: the value is zero modulo the field")
    return pow(value, -1, modulus)


def _is_on_curve(point):
    x, y = point
    return (y * y - (x * x * x + 7)) % SECP256K1_P == 0


def add(p1, p2):
    """Elliptic addition on secp256k1; None is the point at infinity."""
    if p1 is INFINITY:
        return p2
    if p2 is INFINITY:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % SECP256K1_P == 0:
            return INFINITY
        lam = (3 * x1 * x1) * _inv(2 * y1, SECP256K1_P) % SECP256K1_P
    else:
        lam = (y2 - y1) * _inv(x2 - x1, SECP256K1_P) % SECP256K1_P
    x3 = (lam * lam - x1 - x2) % SECP256K1_P
    y3 = (lam * (x1 - x3) - y1) % SECP256K1_P
    return (x3, y3)


def mul(k, point):
    """Scalar multiplication, double-and-add; negative k is refused."""
    if k % SECP256K1_N == 0 or point is INFINITY:
        return INFINITY
    if k < 0:
        raise SignatureError("scalar must be non-negative")
    result = INFINITY
    addend = point
    while k:
        if k & 1:
            result = add(result, addend)
        addend = add(addend, addend)
        k >>= 1
    return result


G = (GX, GY)


def recover(hash32, r, s, recid):
    """Public key (x, y) for a signature; the step verification cannot do."""
    if not isinstance(hash32, (bytes, bytearray)) or len(hash32) != 32:
        raise SignatureError("the signed digest is 32 bytes, got " + repr(len(hash32) if hasattr(hash32, "__len__") else hash32))
    if not 1 <= r < SECP256K1_N:
        raise SignatureError("r must be in [1, n-1]")
    if not 1 <= s < SECP256K1_N:
        raise SignatureError("s must be in [1, n-1]")
    if recid not in (0, 1, 2, 3):
        raise SignatureError("recovery id must be 0..3, got " + repr(recid))
    if recid in (2, 3):
        # x = r + n needs r < p - n; that window is ~2^-127 and Ethereum never
        # emits these. Refusing beats honouring a v that no tool produces.
        raise SignatureError("recovery id 2/3 (x = r + n) is not a signature Ethereum produces")

    x = r
    if x >= SECP256K1_P:
        raise SignatureError("r is not a field element")
    rhs = (pow(x, 3, SECP256K1_P) + 7) % SECP256K1_P
    y = pow(rhs, (SECP256K1_P + 1) // 4, SECP256K1_P)
    if (y * y) % SECP256K1_P != rhs:
        raise SignatureError("r does not lie on the curve: no point with that x")
    if (y % 2) != (recid & 1):
        y = SECP256K1_P - y

    point_r = (x, y)
    if not _is_on_curve(point_r):
        raise SignatureError("recovered R is not on the curve")

    z = int.from_bytes(hash32, "big") % SECP256K1_N
    r_inv = _inv(r, SECP256K1_N)
    u1 = (-z * r_inv) % SECP256K1_N
    u2 = (s * r_inv) % SECP256K1_N
    q = add(mul(u1, G), mul(u2, point_r))
    if q is INFINITY:
        raise SignatureError("recovery produced the point at infinity; no key")
    return q


def address_of(point):
    x, y = point
    body = x.to_bytes(32, "big") + y.to_bytes(32, "big")
    return checksum_address(keccak_256(body).hex()[-40:])


def recover_address(hash32, r, s, recid):
    return address_of(recover(hash32, r, s, recid))


def parse_signature(signature):
    """65 bytes r||s||v, or 64 bytes r||s with the recovery id supplied separately."""
    if isinstance(signature, str):
        text = signature[2:] if signature[:2] in ("0x", "0X") else signature
        try:
            raw = bytes.fromhex(text)
        except ValueError:
            raise SignatureError("signature is not hex") from None
    elif isinstance(signature, (bytes, bytearray)):
        raw = bytes(signature)
    else:
        raise SignatureError("signature must be bytes or a hex string")
    if len(raw) == 64:
        raise SignatureError("64-byte signature carries no recovery id; pass the v separately")
    if len(raw) != 65:
        raise SignatureError("an Ethereum signature is 65 bytes (r||s||v), got " + str(len(raw)))
    r = int.from_bytes(raw[0:32], "big")
    s = int.from_bytes(raw[32:64], "big")
    v = raw[64]
    chain_id = None
    if v in (0, 1):
        recid = v
    elif v in (27, 28):
        recid = v - 27
    elif v >= 35:
        # EIP-155: v = chainId * 2 + 35 + recoveryId
        chain_id = (v - 35) // 2
        recid = (v - 35) % 2
    else:
        raise SignatureError("v is 0, 1, 27, 28 or >= 35 (EIP-155); got " + str(v))
    return {"r": r, "s": s, "v": v, "recovery_id": recid, "chain_id": chain_id}


def personal_message_hash(message):
    """EIP-191 personal_sign: hash of the 0x19 prefix, the length, then the message."""
    if isinstance(message, str):
        message = message.encode("utf-8")
    prefix = b"\x19Ethereum Signed Message:\n" + str(len(message)).encode("ascii")
    return keccak_256(prefix + message)


def is_high_s(s):
    return s > SECP256K1_N // 2


def verify(did, message, signature, personal=True):
    """Check that `signature` over `message` was made by the did:ethr controller.

    Returns a dict: `ok`, plus what was compared and what was not. Refusals that
    mean "this is not a signature" raise; a signature that is well formed but
    recovers a different address returns `ok=False` with `recovered`.

    `personal=True` applies the EIP-191 prefix (the thing wallets sign);
    `personal=False` treats `message` as the 32-byte digest to sign.
    """
    from . import did_ethr  # local import: did_ethr is the one that owns the id rules

    info = did_ethr.parse(did)
    parsed = parse_signature(signature)
    if personal:
        if isinstance(message, bytes) and len(message) == 32:
            # A caller handing a digest to personal_sign usually means "sign this
            # digest", which is what personal=False is for. Say so instead of
            # hashing a hash and comparing against something nobody signed.
            raise SignatureError("pass personal=False when the message is already a 32-byte digest")
        digest = personal_message_hash(message)
    else:
        if not isinstance(message, bytes) or len(message) != 32:
            raise SignatureError("with personal=False the message must be a 32-byte digest")
        digest = bytes(message)

    if parsed["chain_id"] is not None and parsed["chain_id"] != info["chain_id"]:
        raise SignatureError(
            f"the signature carries chain id {parsed['chain_id']} (EIP-155 v) but the identifier names {info['chain_id']}")

    recovered = recover_address(digest, parsed["r"], parsed["s"], parsed["recovery_id"])
    expected = info["address"]
    return {
        "ok": recovered.lower() == expected.lower(),
        "expected": expected,
        "recovered": recovered,
        "chain_id": info["chain_id"],
        "recovery_id": parsed["recovery_id"],
        "v": parsed["v"],
        "high_s": is_high_s(parsed["s"]),
        "digest": digest.hex(),
        "checked": "signature recovers to the address the identifier names",
        "not_checked": "chain state, key rotation, registry",
    }
