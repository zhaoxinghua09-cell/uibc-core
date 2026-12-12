# -*- coding: utf-8 -*-
"""did:pkh — the public-key-hash method (W3C CCG did-pkh, Draft).

Why this one is worth a round: like ``did:peer`` and ``did:key``, a did:pkh
document is **derived from the identifier alone** — the identifier is a CAIP-10
account id, and the document is built from it by a table lookup. Nothing is
fetched, so anyone can reproduce it offline, years later. What the method does
*not* give you is a proof that the account exists on chain or is controlled by
whoever presents it; that is a chain query, and this build does not make one.

Two sources disagree, and the disagreement is recorded rather than smoothed
over:

* the prose ("Read (Resolve)") says: one verification method with id
  ``<did>#blockchainAccountId``, listed under ``authentication`` and
  ``assertionMethod`` only;
* the test vectors the same repository ships carry **four** relationships
  (``authentication``, ``assertionMethod``, ``capabilityDelegation``,
  ``capabilityInvocation``), and the Solana and Tezos documents carry a second
  entry — ``#SolanaMethod2021`` / ``#TezosMethod2021`` — so the parameters of
  the account can be described as well as the account itself.

A resolver that picks one of the two silently produces bytes nobody else
produces. This module follows the **vectors**, because they are the artefact a
stranger can diff against, and it says so in ``docs/DID-LANDSCAPE.md``. The
``#blockchainAccountId`` entry is always first, so a caller that wants only the
prose's document can read ``verificationMethod[0]``.

Namespaces implemented here, with the address shape each one is validated
against before a document is emitted (CAIP-10 validity, as the spec requires):

==============  =====================================================
eip155          ``0x`` + 40 hex characters, case-insensitive
bip122          base58check, 25 bytes decoded (20-byte hash + 4 checksum)
solana          base58, decodes to exactly 32 bytes (an Ed25519 public key)
tezos (tz1/2/3) 36 characters, ``tz1``/``tz2``/``tz3`` + 33 base58check chars
arweave         base58, decodes to exactly 32 bytes
==============  =====================================================

Any other CAIP-2 namespace raises ``UnsupportedNamespace`` — not a DIDError and
not NotSelfResolving. The identifier is not malformed and it is derivable in
principle; this build simply has no row for it, which is what UNSUPPORTED is for.

What is verified and what is not: for a Solana account the identifier *is* the
Ed25519 public key, so a signature made by the account can be checked here (see
``signature_key`` and ``verify_signature``). For eip155/bip122/tezos/arweave the
document carries only a hash of the key, and recovering the key from a signature
needs secp256k1 recovery / BLAKE2b address derivation, which this build does not
have — so a signature there is ``INCONCLUSIVE`` and says which primitive is
missing. Guessing would be worse than declining.
"""
import base64
import hashlib

from .did import (
    DIDError,
    _b58decode,
    _b58encode,
)

METHOD = "pkh"

METHODS = (METHOD,)

_CONTEXT_DID = "https://www.w3.org/ns/did/v1"

# Verification method type per CAIP-2 namespace, and whether the address in the
# identifier survives as a usable key (only Solana does: it is the Ed25519 key).
_NAMESPACE_TYPE = {
    "eip155": "EcdsaSecp256k1RecoveryMethod2020",
    "bip122": "EcdsaSecp256k1RecoveryMethod2020",
    "tezos": "Ed25519PublicKeyBLAKE2BDigestSize20Base58CheckEncoded2021",
    "solana": "Ed25519VerificationKey2018",
    "arweave": "RsaVerificationKey2018",
}

# Genesis block hashes from the did:pkh network table, and the address version
# bytes each chain uses for p2pkh/p2sh. A chain outside this table is still
# accepted on shape (checksum + 21 bytes) -- the document does not depend on the
# version byte -- but its version is not judged.
_BIP122_VERSIONS = {
    "000000000019d6689c085ae165831e93": (0x00, 0x05),   # bitcoin mainnet
    "1a91e3dace36e2be3bf030a65679fe82": (0x1e, 0x16),   # dogecoin mainnet
}
_BIP122_NAMES = {
    "000000000019d6689c085ae165831e93": "bitcoin",
    "1a91e3dace36e2be3bf030a65679fe82": "dogecoin",
}

_TEZOS_PREFIX = {"tz1": bytes.fromhex("06a19f"),
                "tz2": bytes.fromhex("06a1a1"),
                "tz3": bytes.fromhex("06a1a4")}

_SECOND_METHOD = {
    "solana": ("SolanaMethod2021", "https://w3id.org/security#SolanaMethod2021"),
    "tezos": ("TezosMethod2021", "https://w3id.org/security#TezosMethod2021"),
}

_CONTEXT_EXTRA = {
    "blockchainAccountId": "https://w3id.org/security#blockchainAccountId",
}

_RELATIONSHIPS = ("authentication", "assertionMethod",
                  "capabilityDelegation", "capabilityInvocation")

_ARWEAVE_ADDRESS = __import__("re").compile(r"[A-Za-z0-9_-]{43}")


class UnsupportedNamespace(DIDError):
    """CAIP-2 namespace this build has no row for. Not malformed, not undecidable."""

    def __init__(self, namespace):
        self.namespace = namespace
        super().__init__("did:pkh namespace %r is not implemented here (known: %s)"
                         % (namespace, ", ".join(sorted(_NAMESPACE_TYPE))))


class PKHError(DIDError):
    """The address is not valid for its namespace (CAIP-10 validity)."""


def _base58check(payload):
    return _b58encode(payload + hashlib.sha256(
        hashlib.sha256(payload).digest()).digest()[:4])


def _decode_base58check(text, what):
    raw = _b58decode(text)
    if len(raw) < 5:
        raise PKHError("%s %r is too short to carry a checksum" % (what, text))
    body, checksum = raw[:-4], raw[-4:]
    if hashlib.sha256(hashlib.sha256(body).digest()).digest()[:4] != checksum:
        raise PKHError("%s %r fails its base58check checksum" % (what, text))
    return body


def _validate_address(namespace, chain, address):
    """CAIP-10 validity, per namespace. Returns the address to publish."""
    if namespace == "eip155":
        if not address.startswith("0x") or len(address) != 42:
            raise PKHError("eip155 address %r is not 0x + 40 hex characters" % (address,))
        try:
            int(address[2:], 16)
        except ValueError:
            raise PKHError("eip155 address %r has non-hex characters" % (address,))
        return address
    if namespace == "bip122":
        body = _decode_base58check(address, "bip122 address")
        if len(body) != 21:
            raise PKHError("bip122 address %r does not decode to a 21-byte payload "
                           "(version + 20-byte hash), got %d" % (address, len(body)))
        versions = _BIP122_VERSIONS.get(chain)
        if versions is not None and body[0] not in versions:
            # Known genesis hashes have known version bytes: 0x00/0x05 on
            # Bitcoin mainnet, 0x1e/0x16 on Dogecoin. A mismatch means the
            # address is for another chain than the identifier claims.
            raise PKHError("bip122 address %r has version 0x%02x, which is not a "
                           "mainnet version for %s (0x%02x/0x%02x)"
                           % (address, body[0], _BIP122_NAMES[chain],
                              versions[0], versions[1]))
        return address
    if namespace == "solana":
        raw = _b58decode(address)
        if len(raw) != 32:
            raise PKHError("solana address %r decodes to %d bytes, not an Ed25519 "
                           "public key (32)" % (address, len(raw)))
        return address
    if namespace == "arweave":
        # Arweave addresses are base64url, not base58 (43 characters of "URL-safe"
        # alphabet); a base58 decoder rejects the '-' and '_' they contain, and a
        # length-only check would accept a base58 string that means something else.
        if not _ARWEAVE_ADDRESS.fullmatch(address):
            raise PKHError("arweave address %r is not 43 base64url characters"
                           % (address,))
        raw = base64.urlsafe_b64decode(address + "=")
        if len(raw) != 32:
            raise PKHError("arweave address %r decodes to %d bytes (expected 32)"
                           % (address, len(raw)))
        return address
    if namespace == "tezos":
        if len(address) != 36 or not address.startswith(("tz1", "tz2", "tz3")):
            raise PKHError("tezos address %r is not tz1/tz2/tz3 + 33 base58check "
                           "characters" % (address,))
        body = _decode_base58check(address, "tezos address")
        # tz1/tz2/tz3 carry a three-byte version prefix + 20-byte hash: the
        # prefixes are 06a19f / 06a1a1 / 06a1a4, so a decoded length of 22 means
        # the version was not the one the address string claims.
        if len(body) != 23 or body[:3] != _TEZOS_PREFIX[address[:3]]:
            raise PKHError("tezos address %r does not decode to the %s key hash "
                           "(%d bytes, prefix %s)"
                           % (address, address[:3], len(body),
                              body[:3].hex() if body else ""))
        return address
    raise UnsupportedNamespace(namespace)


def _tezos_type(namespace, address):
    if address.startswith("tz1"):
        return "Ed25519PublicKeyBLAKE2BDigestSize20Base58CheckEncoded2021"
    if address.startswith("tz2"):
        return "EcdsaSecp256k1RecoveryMethod2020"
    return "P256PublicKeyBLAKE2BDigestSize20Base58CheckEncoded2021"


def parse(identifier):
    """Split ``did:pkh:<network>:<chain>:<address>`` into (namespace, chain, address)."""
    if not identifier.startswith("did:pkh:"):
        raise PKHError("not a did:pkh identifier: %r" % (identifier,))
    rest = identifier[len("did:pkh:"):]
    parts = rest.split(":")
    # eip155:1:0x..., bip122:<genesis>:<addr>, solana:<genesis>:<addr>,
    # tezos:<net>:<addr>, arweave:<net>:<addr>. The address is always last, the
    # namespace always first; the middle is the CAIP-2 reference (chain id or
    # genesis block hash), which may itself contain no colons.
    if len(parts) < 3:
        raise PKHError("did:pkh identifier %r has no chain reference and address"
                       % (identifier,))
    namespace = parts[0]
    if namespace not in _NAMESPACE_TYPE:
        raise UnsupportedNamespace(namespace)
    chain = ":".join(parts[1:-1])
    address = parts[-1]
    if not chain:
        raise PKHError("did:pkh identifier %r has an empty chain reference"
                       % (identifier,))
    if not address:
        raise PKHError("did:pkh identifier %r has an empty address" % (identifier,))
    _validate_address(namespace, chain, address)
    return namespace, chain, address


def _jwk_for_solana(address):
    raw = _b58decode(address)
    x = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    return {"kty": "OKP", "crv": "Ed25519", "x": x}


def _vm(did_string, suffix, vm_type, account_id, jwk=None):
    entry = {
        "id": "%s#%s" % (did_string, suffix),
        "type": vm_type,
        "controller": did_string,
        "blockchainAccountId": account_id,
    }
    if jwk is not None:
        entry["publicKeyJwk"] = jwk
    return entry


def document(identifier):
    """Build the DID document from the identifier, per the shipped vectors."""
    namespace, chain, address = parse(identifier)
    account_id = "%s:%s:%s" % (namespace, chain, address)
    if namespace == "tezos":
        vm_type = _tezos_type(namespace, address)
    else:
        vm_type = _NAMESPACE_TYPE[namespace]

    # The vectors name the first Solana entry "#controller" rather than
    # "#blockchainAccountId"; the prose in the same specification says the
    # latter for every namespace. The vectors are what a stranger can diff
    # against, so they win, and the divergence is recorded in DID-LANDSCAPE.
    first_suffix = "controller" if namespace == "solana" else "blockchainAccountId"
    methods = [_vm(identifier, first_suffix, vm_type, account_id)]
    context_extra = dict(_CONTEXT_EXTRA)
    if vm_type == "EcdsaSecp256k1RecoveryMethod2020":
        context_extra[vm_type] = ("https://identity.foundation/"
                                  "EcdsaSecp256k1RecoverySignature2020#"
                                  "EcdsaSecp256k1RecoveryMethod2020")
    elif namespace == "arweave":
        # Arweave's vector still points at the older security-vocab namespace.
        context_extra[vm_type] = ("https://w3c-ccg.github.io/security-vocab/#%s"
                                  % vm_type)
    else:
        context_extra[vm_type] = "https://w3id.org/security#%s" % vm_type
    if namespace == "solana":
        jwk = _jwk_for_solana(address)
        methods[0]["publicKeyJwk"] = jwk
        context_extra["publicKeyJwk"] = {
            "@id": "https://w3id.org/security#publicKeyJwk",
            "@type": "@json",
        }
    second = _SECOND_METHOD.get(namespace)
    if second is not None:
        name, url = second
        methods.append(_vm(identifier, name, name, account_id,
                           _jwk_for_solana(address) if namespace == "solana" else None))
        context_extra[name] = url

    doc = {
        "@context": [_CONTEXT_DID, context_extra],
        "id": identifier,
        "verificationMethod": methods,
    }
    ids = [m["id"] for m in methods]
    for relationship in _RELATIONSHIPS:
        doc[relationship] = ids
    return doc


def resolve(identifier):
    """``did.resolve`` entry point: the document, or the reason there is none."""
    return document(identifier)


def signature_key(identifier):
    """The Ed25519 key a signature from this account can be checked against, or None.

    Only Solana survives as a key: the identifier *is* the public key. Every
    other implemented namespace publishes a hash of the key or a chain-specific
    encoding, and the document carries no key material to check a signature with.
    """
    namespace, _chain, address = parse(identifier)
    if namespace != "solana":
        return None
    return _b58decode(address)


def verify_signature(identifier, message, signature):
    """Check an Ed25519 signature; INCONCLUSIVE-raised when no key survives.

    Returns ``(state, note)`` with state in ``{"VERIFIED", "INVALID"}``; raises
    ``PKHError`` when this namespace cannot be checked here, so the caller can
    report INCONCLUSIVE rather than a boolean that means "not checked".
    """
    key = signature_key(identifier)
    if key is None:
        raise PKHError("did:pkh:%s publishes no Ed25519 key; recovering one from a "
                       "signature needs secp256k1 recovery or BLAKE2b address "
                       "derivation, which this build does not have"
                       % parse(identifier)[0])
    from .ed25519 import verify as ed25519_verify
    try:
        ok = ed25519_verify(key, message, signature)
    except Exception as exc:  # noqa: BLE001 - malformed signature is a verdict, not a crash
        return "INVALID", "signature is not a well-formed Ed25519 signature: %s" % exc
    if ok:
        return "VERIFIED", "Ed25519 signature verified against the Solana account key"
    return "INVALID", "Ed25519 signature does not verify against the Solana account key"


def matrix():
    """One row per namespace this build implements, for the landscape document."""
    rows = []
    for namespace, vm_type in sorted(_NAMESPACE_TYPE.items()):
        rows.append({"namespace": namespace, "vm_type": vm_type,
                     "signature_check": "Ed25519" if namespace == "solana" else None,
                     "second_method": _SECOND_METHOD.get(namespace, (None,))[0]})
    return rows
