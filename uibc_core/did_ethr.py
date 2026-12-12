# -*- coding: utf-8 -*-
"""did:ethr — the identifier half, done offline.

`did:ethr` was on the "cannot be reached" list for a simple reason: its
document is built from ERC-1056 registry events, so resolving it needs an
Ethereum RPC endpoint and this build makes no chain calls. That reason is
correct and stays. What was wrong was the conclusion drawn from it: the
*identifier* is not on chain at all. `did:ethr:0x<40 hex>` names an address,
and `did:ethr:0x<66 hex>` names a compressed secp256k1 key whose address can
be computed. Both are checkable with no network, by anyone, forever.

What the upstream resolver does with the same question, checked rather than
assumed (`decentralized-identity/ethr-did-resolver` @ `6e0bd4770249`):

* `helpers.ts:14` — `identifierMatcher = /^(.*)?(0x[0-9a-fA-F]{40}|0x[0-9a-fA-F]{66})$/`
  accepts any spelling of the address, checksummed or not. The checksum is
  enforced one call later, and only because `helpers.ts:216` happens to call
  ethers' `getAddress(id)`, which throws on a bad mixed-case address. So the
  refusal exists, but it arrives as an exception raised from inside a
  resolution, not as an answer about the identifier.
* Nothing there computes the address from a compressed key without ethers;
  `computeAddress` is ethers' function.

Here the checksum is part of parsing: the refusal names the expected EIP-55
spelling, so the caller sees the difference rather than a throw, and the
address derivation is in this repository (keccak-256 + one square root), no
dependency.

**It derives the address from the key, and compares nothing else.** For the
public-key form the address is `keccak256(uncompressed x||y)[-20:]` — computed
here, not taken from the registry. It is what the registry *would* be keyed by.

What is still not done, and is not pretended otherwise: the registry state
(owner, delegates, attributes, service endpoints) is not read. `verdict()`
therefore returns INCONCLUSIVE with the reason, rather than handing back a
minimal document that looks complete.

Keccak-256 is implemented in `uibc_core.keccak`; `hashlib.sha3_256` is a
different function and would produce a different address for every key.
"""

import base64

from .keccak import keccak_256

NAMESPACE = "did:ethr:"

# The specification's ABNF lists exactly two named networks, plus the
# `0x<chain-id>` form for everything else. `goerli` is shut down but still
# names a chain, so it parses; whether a network answers is a runtime question.
NAMED_NETWORKS = {
    "mainnet": 1,
    "goerli": 5,
}

DEFAULT_CHAIN_ID = 1  # "if no public Ethereum network was specified" -> mainnet

SECP256K1_P = 2 ** 256 - 2 ** 32 - 977

HEX = "0123456789abcdef"

SPEC = {
    "source": "https://github.com/decentralized-identity/ethr-did-resolver/blob/master/doc/did-method-spec.md",
    "checked": [
        "method-specific identifier shape (address / compressed public key)",
        "network part (named networks, 0x chain id, and the mainnet default)",
        "EIP-55 checksum when the identifier is written in mixed case",
        "address derivation from a compressed key (keccak-256)",
    ],
    "not_checked": [
        "ERC-1056 registry state: owner, delegate keys, attributes, services",
        "whether the network named by the identifier is reachable or live",
        "transaction payload decoding (a signature's v is read, not derived)",
    ],
}


class EthrError(ValueError):
    """The identifier is not a did:ethr this build can accept."""


def checksum_address(address_hex, with_prefix=True):
    """EIP-55 mixed-case spelling of a 40-character hex address."""
    if address_hex[:2] in ("0x", "0X"):
        address_hex = address_hex[2:]
    address_hex = address_hex.lower()
    if len(address_hex) != 40 or any(ch not in HEX for ch in address_hex):
        raise EthrError("an Ethereum address is 40 hex characters, got " + repr(address_hex))
    digest = keccak_256(address_hex.encode("ascii")).hex()
    out = []
    for i, ch in enumerate(address_hex):
        if ch in "0123456789":
            out.append(ch)
        elif int(digest[i], 16) >= 8:
            out.append(ch.upper())
        else:
            out.append(ch)
    body = "".join(out)
    return ("0x" + body) if with_prefix else body


def checksum_is_valid(mixed_case):
    """True only if `mixed_case` is already the EIP-55 spelling of itself."""
    body = mixed_case[2:] if mixed_case[:2] in ("0x", "0X") else mixed_case
    return checksum_address(body) == ("0x" + body)


def _is_mixed_case(body):
    return any(ch in "abcdef" for ch in body) and any(ch in "ABCDEF" for ch in body)


def parse_address(text):
    """Return (lower_hex_40, checksum_text), refusing a wrong mixed-case spelling."""
    if not isinstance(text, str):
        raise EthrError("identifier must be a string")
    if text[:2] not in ("0x", "0X"):
        raise EthrError("an Ethereum address starts with 0x, got " + repr(text))
    body = text[2:]
    if len(body) != 40:
        raise EthrError(f"an Ethereum address is 40 hex characters, got {len(body)}")
    if any(ch not in HEX and ch not in HEX.upper() for ch in body):
        raise EthrError("address contains a non-hex character: " + repr(text))
    lower = body.lower()
    canonical = checksum_address(lower)
    if _is_mixed_case(body) and canonical != "0x" + body:
        # EIP-55: mixed case is a claim, and the claim is false here. The
        # expected spelling is reported so the caller can see the difference.
        raise EthrError(
            "mixed-case address fails EIP-55: wrote 0x" + body + ", checksum says " + canonical
        )
    return lower, canonical


def _decompress(compressed33):
    """secp256k1 point from 33 bytes; returns (x, y)."""
    if len(compressed33) != 33:
        raise EthrError(f"a compressed secp256k1 key is 33 bytes, got {len(compressed33)}")
    prefix = compressed33[0]
    if prefix not in (2, 3):
        raise EthrError("a compressed key starts with 0x02 or 0x03, got " + hex(prefix))
    x = int.from_bytes(compressed33[1:], "big")
    if x >= SECP256K1_P:
        raise EthrError("public key x is not below the field prime")
    rhs = (pow(x, 3, SECP256K1_P) + 7) % SECP256K1_P
    # p = 3 mod 4, so the square root is one exponentiation; no Tonelli-Shanks.
    y = pow(rhs, (SECP256K1_P + 1) // 4, SECP256K1_P)
    if (y * y) % SECP256K1_P != rhs:
        raise EthrError("x is not on the curve: no square root exists")
    if (y % 2) != (prefix % 2):
        y = SECP256K1_P - y
    return x, y


def address_from_public_key(key_hex):
    """Ethereum address (checksum spelling) for a compressed secp256k1 key."""
    if key_hex[:2] in ("0x", "0X"):
        key_hex = key_hex[2:]
    try:
        raw = bytes.fromhex(key_hex)
    except ValueError:
        raise EthrError("public key is not hex: " + repr(key_hex)) from None
    x, y = _decompress(raw)
    body = x.to_bytes(32, "big") + y.to_bytes(32, "big")
    return checksum_address(keccak_256(body).hex()[-40:])


def parse(did):
    """Split a did:ethr into its parts and check every part that can be checked offline."""
    if not isinstance(did, str) or not did.startswith(NAMESPACE):
        raise EthrError("not a did:ethr: " + repr(did))
    rest = did[len(NAMESPACE):]
    if "#" in rest or "?" in rest:
        raise EthrError("a DID has no fragment or query; that is a DID URL")
    parts = rest.split(":")
    if len(parts) > 2:
        raise EthrError("did:ethr takes at most a network and an identifier, got "
                        + str(len(parts)) + " parts")
    if len(parts) == 2:
        network_token, ident = parts
    else:
        network_token, ident = None, parts[0]
    if ident == "":
        raise EthrError("empty identifier")

    if network_token is None:
        network_label, chain_id = "mainnet", DEFAULT_CHAIN_ID
    elif network_token.lower() in NAMED_NETWORKS:
        network_label = network_token.lower()
        chain_id = NAMED_NETWORKS[network_label]
    elif network_token.lower().startswith("0x"):
        digits = network_token[2:]
        # The ABNF writes network-chain-id as "0x" *HEXDIG -- zero hex digits
        # allowed, which denotes no chain at all. Refused rather than guessed.
        if digits == "":
            raise EthrError("network 0x carries no chain id; the ABNF's zero-digit form is not a chain")
        if any(ch not in HEX and ch not in HEX.upper() for ch in digits):
            raise EthrError("chain id is not hex: " + repr(network_token))
        chain_id = int(digits, 16)
        if chain_id == 0:
            raise EthrError("chain id 0 is not an EIP-155 chain id")
        network_label = "0x" + digits.lower()
    else:
        raise EthrError("network " + repr(network_token) + " is neither a named network ("
                        + ", ".join(sorted(NAMED_NETWORKS)) + ") nor 0x<chain id>")

    kind = None
    address = None
    public_key = None
    if ident[:2] in ("0x", "0X") and len(ident) == 42:
        kind = "address"
        lower, canonical = parse_address(ident)
        address = canonical
    elif ident[:2] in ("0x", "0X") and len(ident) == 68:
        kind = "publicKey"
        try:
            bytes.fromhex(ident[2:])
        except ValueError:
            raise EthrError("public key is not hex: " + repr(ident)) from None
        if ident[2:4].lower() not in ("02", "03"):
            raise EthrError("the identifier is a public key but not the compressed form "
                            "(must start 0x02 or 0x03): " + repr(ident))
        public_key = ident[2:].lower()
        address = address_from_public_key(public_key)
    else:
        raise EthrError("identifier is neither 0x+40 hex (address) nor 0x+66 hex "
                        "(compressed key): " + repr(ident))

    return {
        "did": did,
        "network": network_label,
        "chain_id": chain_id,
        "kind": kind,
        "address": address,
        "address_lower": address.lower(),
        "public_key": public_key,
        "blockchain_account_id": f"eip155:{chain_id}:{address.lower()}",
    }


def document(did):
    """The minimal DID document the specification defines for an untouched identity."""
    info = parse(did)
    context = [
        "https://www.w3.org/ns/did/v1",
        "https://w3id.org/security/suites/secp256k1recovery-2020/v2",
    ]
    controller_vm = {
        "id": did + "#controller",
        "type": "EcdsaSecp256k1RecoveryMethod2020",
        "controller": did,
        "blockchainAccountId": info["blockchain_account_id"],
    }
    methods = [controller_vm]
    if info["kind"] == "publicKey":
        x, y = _decompress(bytes.fromhex(info["public_key"]))
        context.append({"publicKeyJwk": {"@id": "https://w3id.org/security#publicKeyJwk",
                                         "@type": "@json"}})
        methods.append({
            "id": did + "#controllerKey",
            "type": "EcdsaSecp256k1RecoveryMethod2020",
            "controller": did,
            "publicKeyJwk": {
                "kty": "EC",
                "crv": "secp256k1",
                "x": _b64url(x.to_bytes(32, "big")),
                "y": _b64url(y.to_bytes(32, "big")),
            },
        })
    authentication = [m["id"] for m in methods]
    return {
        "@context": context,
        "id": did,
        "verificationMethod": methods,
        "authentication": authentication,
        "assertionMethod": authentication,
    }


def verdict(did):
    """(status, reason) for a did:ethr resolved without a registry.

    The shape is verified; the registry is not read. INCONCLUSIVE is the
    honest answer, and the reason names what would have to happen instead.
    """
    parse(did)
    return ("INCONCLUSIVE",
            "identifier shape verified offline; ERC-1056 registry state "
            "(owner, delegates, attributes, services) needs an RPC call and "
            "none was made")


def verify_signature(did, message, signature, personal=True):
    """Check an EcdsaSecp256k1RecoveryMethod2020 signature against this controller.

    Round 65 could only compare the identifier with itself; the verification
    type this method uses is a *recovery* method, so checking a signature
    requires turning it back into a key. That lives in `uibc_core.eth_sig`, and
    this function is the door to it from the DID side.
    """
    from . import eth_sig  # local import: eth_sig imports this module's curve constants
    return eth_sig.verify(did, message, signature, personal=personal)


def _b64url(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
