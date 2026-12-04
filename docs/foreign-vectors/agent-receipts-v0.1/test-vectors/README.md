# Conformance Test Vectors — agent-receipts v0.1

## Overview

These 8 test vectors exercise the core receipt specification. Any conforming implementation MUST produce byte-identical signatures from the same inputs and MUST emit the expected error codes on invalid vectors.

## Test Key

All vectors are signed with a deterministic Ed25519 key derived from a fixed seed. The public key is in `test-key.json`.

**Seed (hex):** `deadbeefcafebabe0123456789abcdefdeadbeefcafebabe0123456789abcdef`

## Vectors

| File | Description | Should Verify |
|------|-------------|---------------|
| `01-minimal.json` | Smallest valid receipt; no parents, no policy, hash-only disclosure | ✓ |
| `02-with-chain.json` | Three receipts forming a parent chain | ✓ |
| `03-disclosure-modes.json` | Receipt using hash, plaintext, merkle, and encrypted disclosure modes | ✓ |
| `04-policy-eval.json` | Receipt with full policy evaluation block | ✓ |
| `05-large-inputs.json` | 1MB input content (canonicalization stress test) | ✓ |
| `06-unicode-edge.json` | Combining characters, emoji, RTL text, CJK, control characters | ✓ |
| `07-invalid-signature.json` | Intentionally corrupted signature; MUST reject with `E_SIG_INVALID` | ✗ |
| `08-broken-chain.json` | Middle receipt references non-existent parent; MUST reject with `E_CHAIN_BROKEN` | ✗ |

## Sidecar Format

Each vector has a `.expected.json` sidecar containing:

```json
{
  "should_verify": true,
  "expected_signing_payload_sha256": "<hex>",
  "expected_signature_b64url": "<value>",
  "expected_errors": [],
  "test_key_id": "<key_id>",
  "notes": "<description>"
}
```

## Running Verification

```bash
# With the Python reference implementation
python3 ../reference_impl.py verify-all .

# Sign-and-compare (byte-identical signatures)
python3 ../reference_impl.py sign-and-compare 01-minimal.json
```
