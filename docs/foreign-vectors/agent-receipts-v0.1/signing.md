# Signing & Verification — agent-receipts v0.1

## Signature Algorithms

### Required (v0.1)

| Identifier | Status | Use Case |
|------------|--------|----------|
| `ed25519` | Required | Default, single-party signing |

### Reserved (future)

| Identifier | Status | Use Case |
|------------|--------|----------|
| `ed25519+dilithium3` | Reserved | Hybrid post-quantum |
| `bls12-381` | Reserved | Threshold signing |
| `secp256k1` | Reserved | Blockchain-anchored deployments |

## What Is Signed

The signature covers the canonical serialization of the receipt with the `sig` field replaced by a `_sig_meta` object containing only `key_id` and `alg`.

### Pseudocode

```python
def signing_payload(receipt: dict) -> bytes:
    body = {k: v for k, v in receipt.items() if k != "sig"}
    body["_sig_meta"] = {
        "key_id": receipt["sig"]["key_id"],
        "alg": receipt["sig"]["alg"]
    }
    return jcs_canonicalize(body).encode("utf-8")

def sign(receipt: dict, key: SigningKey) -> dict:
    payload = signing_payload(receipt)
    sig_bytes = ed25519_sign(key.private_key, payload)
    receipt["sig"]["value"] = base64url_encode(sig_bytes)
    return receipt

def verify(receipt: dict, public_key: bytes) -> bool:
    payload = signing_payload(receipt)
    sig_bytes = base64url_decode(receipt["sig"]["value"])
    return ed25519_verify(public_key, payload, sig_bytes)
```

## Signature Encoding

Signature bytes are encoded as **base64url** (RFC 4648 §5) without padding.

## Verification Steps

1. Parse the receipt as JSON
2. Validate against the JSON Schema
3. Extract `sig.key_id` and `sig.alg`
4. Look up the public key by `key_id` in the trust store
5. Construct the signing payload (receipt minus `sig`, plus `_sig_meta`)
6. Canonicalize using JCS (RFC 8785)
7. Encode as UTF-8 bytes
8. Verify the Ed25519 signature against the public key and payload
9. If `parents` is present, validate chain integrity
