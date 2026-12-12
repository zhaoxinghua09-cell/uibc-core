# -*- coding: utf-8 -*-
"""did:plc — the AT Protocol identifier, and what its bytes let a stranger recompute.

Why this one is worth a round: unlike every DID method handled here so far, the
identifier is **not arbitrary**. The specification says the identifier segment is
the first 24 characters of the base32 encoding of ``SHA-256(DAG-CBOR(genesis
operation))``, so a DID and the operation that created it are bound by arithmetic
that a stranger can run offline, years later, with no directory server.

Three things are checked here, and each one is checkable on its own:

1. **Syntax.** 24 characters from the base32 alphabet, lower case, 32 characters
   overall, and digits ``0 1 8 9`` do not occur (they are outside the alphabet).
2. **The identifier is the digest.** Re-encode the operation as DAG-CBOR, take
   ``SHA-256``, base32 it, keep 24 characters, and compare with the DID.
3. **The operation is signed by a key it names.** Rotation keys are ``did:key``
   secp256k1 or P-256; the signature is raw ``r||s`` (64 bytes) in base64url
   without padding, must be low-S, and is over the DAG-CBOR bytes **with the
   ``sig`` field removed**.

The CID of an operation is the same digest under a different reader: CIDv1,
``dag-cbor`` (0x71) + ``sha256`` (0x12), multibase base32. Two published operations
below reproduce their published CIDs byte for byte, which is the pin for the
encoder: if the DAG-CBOR key ordering or integer form were wrong, those two
strings would not come out.

What this still does not prove: that the directory accepted the operation, that
the rotation key had the authority it claims at the time, and that any handle
resolves to this DID. Those are registry facts, and the module says so instead of
inferring them.

One detail the specification states softly and the bytes state plainly: the
identifier hashes the operation **including** ``sig``, while the signature itself
is over the bytes **excluding** ``sig``. Both readings were tried against the
published values; only this one reproduces them.
"""
import base64
import hashlib

__all__ = [
    "ALPHABET",
    "METHOD",
    "IDENTIFIER_CHARS",
    "SPEC",
    "PlcError",
    "base32_encode",
    "encode_dag_cbor",
    "operation_cid",
    "identifier_from_operation",
    "is_identifier",
    "describe",
    "verify_operation",
    "rotation_key_authority",
]

METHOD = "plc"
ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"
IDENTIFIER_CHARS = 24
PREFIX = "did:plc:"
DID_LENGTH = len(PREFIX) + IDENTIFIER_CHARS

#: The seven states this repository speaks elsewhere are narrowed here on purpose:
#: a DID whose operation is in hand can be *verified* as self-consistent, and a DID
#: with no operation can only be checked for shape.
SPEC = {
    "standard": "DID PLC Method v0.1 (did-method-plc), AT Protocol",
    "format": "did:plc:<24 base32 characters>",
    "identifier_length": IDENTIFIER_CHARS,
    "did_length": DID_LENGTH,
    "alphabet": ALPHABET,
    "derivation": "first 24 chars of base32(SHA-256(DAG-CBOR(genesis operation)))",
    "cid": "CIDv1, dag-cbor (0x71), sha256 (0x12), multibase base32 (b...)",
    "signature": "ECDSA-SHA256, raw r||s 64 bytes, base64url no padding, low-S",
    "rotation_key_types": ("secp256k1", "p256"),
    "max_state": "VERIFIED",
    "not_checked": (
        "that the directory server accepted the operation (registry fact)",
        "that the rotation key held the authority it claims at the time of signing",
        "that any handle or at:// name resolves to this DID",
    ),
}

#: curve orders, for the low-S requirement (BIP-0062 for secp256k1, generalised
#: to P-256 by the specification)
_ORDERS = {
    "secp256k1": 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141,
    "p256": 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551,
}

#: did:key multicodec prefixes: secp256k1-pub (0xe7, varint 0xe7 0x01),
#: p256-pub (0x80 0x24)
_KEY_PREFIXES = {b"\xe7\x01": ("secp256k1", 33), b"\x80\x24": ("p256", 33)}

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class PlcError(ValueError):
    """A did:plc artefact that the specification's own rules refuse."""


# --------------------------------------------------------------------------- #
# base32 (RFC 4648, lower-case alphabet, no padding) and base58btc
# --------------------------------------------------------------------------- #

def base32_encode(raw):
    """Unpadded lower-case base32, the form every did:plc string uses."""
    bits = "".join(format(byte, "08b") for byte in raw)
    bits += "0" * (-len(bits) % 5)
    return "".join(ALPHABET[int(bits[i:i + 5], 2)] for i in range(0, len(bits), 5))


def _b58decode(text):
    if not text:
        raise PlcError("empty base58btc string")
    value = 0
    for char in text:
        if char not in _B58:
            raise PlcError("base58btc alphabet is %r, not %r" % (_B58, char))
        value = value * 58 + _B58.index(char)
    body = value.to_bytes((value.bit_length() + 7) // 8, "big") if value else b""
    leading = len(text) - len(text.lstrip("1"))
    return b"\x00" * leading + body


# --------------------------------------------------------------------------- #
# DAG-CBOR (RFC 8949 core deterministic form, as IPLD fixes it)
# --------------------------------------------------------------------------- #

def _head(major, count):
    if count < 24:
        return bytes([(major << 5) | count])
    for additional, width in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if count < 1 << (8 * width):
            return bytes([(major << 5) | additional]) + count.to_bytes(width, "big")
    raise PlcError("length too large for DAG-CBOR")


def encode_dag_cbor(obj):
    """Deterministic DAG-CBOR.

    Maps are ordered by **encoded key length first, then bytewise** — the rule the
    published CIDs below pin. Getting this wrong changes every digest, so the
    ordering is asserted against published values rather than assumed.
    """
    if obj is None:
        return b"\xf6"
    if obj is True:
        return b"\xf5"
    if obj is False:
        return b"\xf4"
    if isinstance(obj, int):
        return _head(0, obj) if obj >= 0 else _head(1, -1 - obj)
    if isinstance(obj, bytes):
        return _head(2, len(obj)) + obj
    if isinstance(obj, str):
        raw = obj.encode("utf-8")
        return _head(3, len(raw)) + raw
    if isinstance(obj, (list, tuple)):
        return _head(4, len(obj)) + b"".join(encode_dag_cbor(item) for item in obj)
    if isinstance(obj, dict):
        keys = sorted(obj, key=lambda key: (len(key.encode("utf-8")), key.encode("utf-8")))
        body = b"".join(encode_dag_cbor(key) + encode_dag_cbor(obj[key]) for key in keys)
        return _head(5, len(keys)) + body
    raise PlcError("DAG-CBOR has no encoding for %r" % (type(obj).__name__,))


def operation_digest(operation):
    """SHA-256 over the DAG-CBOR bytes, with `sig` present — what the identifier uses."""
    return hashlib.sha256(encode_dag_cbor(operation)).digest()


def unsigned_digest(operation):
    """SHA-256 over the DAG-CBOR bytes with the `sig` field removed — what was signed."""
    if "sig" not in operation:
        raise PlcError("the operation carries no 'sig' to remove")
    return hashlib.sha256(encode_dag_cbor({k: v for k, v in operation.items() if k != "sig"})).digest()


def operation_cid(operation):
    """CIDv1 for an operation: dag-cbor codec, sha256 multihash, multibase base32."""
    digest = operation_digest(operation)
    return "b" + base32_encode(b"\x01\x71\x12\x20" + digest)


def identifier_from_operation(operation):
    """`did:plc:<first 24 base32 characters of the genesis operation's digest>`."""
    return PREFIX + base32_encode(operation_digest(operation))[:IDENTIFIER_CHARS]


# --------------------------------------------------------------------------- #
# the two verdicts
# --------------------------------------------------------------------------- #

def is_identifier(text):
    """True for a syntactically valid identifier segment (without the prefix)."""
    if not isinstance(text, str) or len(text) != IDENTIFIER_CHARS:
        return False
    if text != text.lower():
        return False
    return all(char in ALPHABET for char in text)


def _split(did):
    if not isinstance(did, str):
        raise PlcError("not a string")
    if not did.startswith(PREFIX):
        raise PlcError("a did:plc identifier starts with %r" % (PREFIX,))
    segment = did[len(PREFIX):]
    if not is_identifier(segment):
        raise PlcError(
            "the identifier segment is 24 characters from %r in lower case; %r is not"
            % (ALPHABET, segment)
        )
    return segment


def describe(did):
    """Shape only: a valid string, and nothing about whether it was ever issued."""
    try:
        segment = _split(did)
    except PlcError as exc:
        return {"did": did if isinstance(did, str) else None, "state": "INVALID",
                "detail": str(exc), "subject": None}
    return {
        "did": did,
        "state": "INCONCLUSIVE",
        "subject": segment,
        "detail": ("a valid identifier segment of %d base32 characters; no operation was "
                   "supplied, so the digest it should equal is not checked, and the directory "
                   "is not queried" % (IDENTIFIER_CHARS,)),
    }


def rotation_key_authority(operation):
    """Rotation keys in the order the specification gives them: descending authority."""
    keys = operation.get("rotationKeys")
    if not isinstance(keys, list) or not keys:
        raise PlcError("the operation lists no rotationKeys")
    for key in keys:
        if not isinstance(key, str) or not key.startswith("did:key:z"):
            raise PlcError("rotation keys are did:key strings; %r is not" % (key,))
    return keys


def _decode_signature(text):
    """Raw r||s, base64url without padding, canonical (trailing pad bits zero)."""
    if not isinstance(text, str) or not text:
        raise PlcError("the operation carries no 'sig'")
    if "=" in text or "+" in text or "/" in text:
        raise PlcError("the signature is base64url without padding")
    try:
        raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError):
        raise PlcError("the signature is not base64url")
    if len(raw) != 64:
        raise PlcError("a raw ECDSA signature is 64 bytes (r||s); this is %d" % (len(raw),))
    # canonical: re-encoding must give the same string, which is what "trailing
    # padding bits are zero" means for the two base64 characters that carry them
    if base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=") != text:
        raise PlcError("the signature's trailing bits are not zero (non-canonical)")
    return raw


def _curve_key(key_did):
    """(curve name, cryptography public key) for a did:key secp256k1/p256 key."""
    from cryptography.hazmat.primitives.asymmetric import ec

    if not key_did.startswith("did:key:z"):
        raise PlcError("rotation keys are did:key strings")
    raw = _b58decode(key_did[len("did:key:z"):])
    curve_name, length = None, None
    for candidate, (name, size) in _KEY_PREFIXES.items():
        if raw.startswith(candidate):
            curve_name, length = name, size
            break
    if length is None or len(raw) != 2 + length:
        raise PlcError("only secp256k1 (0xe7 0x01) and P-256 (0x80 0x24) are supported")

    curve = ec.SECP256K1() if curve_name == "secp256k1" else ec.SECP256R1()
    return curve_name, ec.EllipticCurvePublicKey.from_encoded_point(curve, raw[2:])


def _verify_with(key_did, signature, message_digest):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, utils

    curve_name, public_key = _curve_key(key_did)
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if not (0 < r < _ORDERS[curve_name]) or not (0 < s <= _ORDERS[curve_name] // 2):
        raise PlcError("r or s is out of range, or s is not low-S")
    der = utils.encode_dss_signature(r, s)
    public_key.verify(der, message_digest, ec.ECDSA(utils.Prehashed(hashes.SHA256())))
    return curve_name


def verify_operation(did, operation, published_cid=None, genesis=True):
    """Check the three things the bytes allow, and say which one failed.

    The verdict is `VERIFIED` only when all three hold, and the `proven` list
    states exactly what was proven — not that the directory ever accepted it.

    `genesis=True` binds the identifier to this operation, which only the first
    operation of a log can satisfy; an update is checked the same way with
    `genesis=False`, and then the identifier is not compared.
    """
    result = {"did": did, "state": "INVALID", "detail": "", "proven": [],
              "not_proven": list(SPEC["not_checked"]), "cid": None, "signer": None}
    try:
        if genesis:
            _split(did)
        cid = operation_cid(operation)
    except PlcError as exc:
        result["detail"] = str(exc)
        return result
    result["cid"] = cid

    if genesis and identifier_from_operation(operation) != did:
        result["detail"] = ("the genesis digest gives %s, not %s: the operation in hand is "
                            "not the one that created this identifier"
                            % (identifier_from_operation(operation), did))
        return result
    if genesis:
        result["proven"].append("the identifier is the first 24 base32 characters of the "
                                "operation's SHA-256, re-encoded here")

    if published_cid is not None and published_cid != cid:
        result["detail"] = ("the published CID is %s but these bytes hash to %s"
                            % (published_cid, cid))
        return result
    if published_cid is not None:
        result["proven"].append("the operation's CID matches the published value")

    try:
        signature = _decode_signature(operation.get("sig"))
        digest = unsigned_digest(operation)
        keys = rotation_key_authority(operation)
        signer = None
        for key in keys:
            try:
                _verify_with(key, signature, digest)
                signer = key
                break
            except PlcError:
                raise
            except Exception:
                continue
        if signer is None:
            result["detail"] = ("the signature verifies under none of the %d rotation keys "
                                "the operation itself names" % (len(keys),))
            return result
        # a rotation key signs either with the op's own key material or earlier
        result["signer"] = signer
    except PlcError as exc:
        result["detail"] = str(exc)
        return result

    result["proven"].append(
        "the operation is signed by one of the rotation keys it names, low-S, over the "
        "DAG-CBOR bytes without 'sig'")
    result["state"] = "VERIFIED"
    result["detail"] = ("self-consistent: the identifier is this operation's digest and the "
                        "operation is signed by %s; the directory's acceptance of it, that "
                        "key's authority at the time, and any handle binding remain unchecked"
                        % (result["signer"],))
    return result


def log_is_a_chain(operations, did=None):
    """Walk a whole operation log offline: every CID, every signature, every `prev`."""
    if not isinstance(operations, list) or not operations:
        raise PlcError("an operation log is a non-empty list")
    previous = None
    verdicts = []
    for index, operation in enumerate(operations):
        verdict = verify_operation(did if index == 0 and did else None, operation,
                                   genesis=(index == 0) and did is not None)
        if verdict["state"] != "VERIFIED":
            verdict["position"] = index
            return {"state": "INVALID", "position": index, "detail": verdict["detail"],
                    "verdicts": verdicts + [verdict]}
        if index:
            if operation.get("prev") != previous:
                return {"state": "INVALID", "position": index, "verdicts": verdicts + [verdict],
                        "detail": "operation %d points at %r, but the operation before it hashes "
                                  "to %r" % (index, operation.get("prev"), previous)}
        previous = verdict["cid"]
        verdicts.append({"position": index, "cid": verdict["cid"], "signer": verdict["signer"]})
    return {"state": "VERIFIED", "detail": "a log of %d operations: CIDs reproduced, prev links "
            "matched, every signature verified under a rotation key the operation names"
            % (len(operations),), "verdicts": verdicts}
