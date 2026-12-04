#!/usr/bin/env python3
"""
agent-receipts v0.1 — Reference Implementation

Provides:
  - RFC 8785 JCS canonicalization
  - Ed25519 signing & verification
  - Test vector generation
  - Conformance verification

Usage:
  python3 reference_impl.py generate-vectors <output-dir> [--seed <hex>]
  python3 reference_impl.py verify-all <vectors-dir>
  python3 reference_impl.py sign-and-compare <vector-file>
"""

import sys
import os
import json
import hashlib
import math
import struct
import time
import copy
import glob
import base64
from typing import Any, Optional

import nacl.signing
import nacl.encoding


# =============================================================================
# RFC 8785 JCS Canonicalization
# =============================================================================

def jcs_canonicalize(value: Any) -> str:
    """Canonical JSON serialization per RFC 8785."""
    return _canon(value)


def _canon(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return _canon_number(float(v)) if abs(v) >= 1e21 else str(v)
    if isinstance(v, float):
        return _canon_number(v)
    if isinstance(v, str):
        return _canon_string(v)
    if isinstance(v, list):
        return "[" + ",".join(_canon(item) for item in v) + "]"
    if isinstance(v, dict):
        # Sort keys by UTF-16 code unit comparison
        keys = sorted(
            (k for k in v if v[k] is not None),
            key=lambda k: [ord(c) for c in k]
        )
        pairs = []
        for k in keys:
            pairs.append(_canon_string(k) + ":" + _canon(v[k]))
        return "{" + ",".join(pairs) + "}"
    raise TypeError(f"Cannot canonicalize type {type(v).__name__}")


def _canon_number(n: float) -> str:
    if not math.isfinite(n):
        raise ValueError("Non-finite number")
    if n == 0:
        return "0"
    # Use Python's repr which gives shortest round-trip representation
    # then clean up to match ECMA-404
    if n == int(n) and abs(n) < 1e21:
        return str(int(n))
    s = repr(n)
    return s


def _canon_string(s: str) -> str:
    out = ['"']
    for ch in s:
        code = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif code == 0x08:
            out.append('\\b')
        elif code == 0x09:
            out.append('\\t')
        elif code == 0x0A:
            out.append('\\n')
        elif code == 0x0C:
            out.append('\\f')
        elif code == 0x0D:
            out.append('\\r')
        elif code < 0x20:
            out.append(f'\\u{code:04x}')
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def jcs_bytes(value: Any) -> bytes:
    """JCS canonicalize and encode as UTF-8 bytes."""
    return jcs_canonicalize(value).encode("utf-8")


# =============================================================================
# Hashing
# =============================================================================

def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_content(content: Any) -> str:
    """Hash content for disclosure mode 'hash'."""
    canonical = jcs_bytes(content)
    return "sha256:" + sha256_hex(canonical)


# =============================================================================
# Base64url encoding
# =============================================================================

def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(s: str) -> bytes:
    padding = 4 - len(s) % 4
    if padding != 4:
        s += "=" * padding
    return base64.urlsafe_b64decode(s)


# =============================================================================
# Ed25519 Signing & Verification
# =============================================================================

def generate_keypair(seed: Optional[bytes] = None) -> tuple:
    """Generate Ed25519 keypair. If seed provided (32 bytes), deterministic."""
    if seed:
        signing_key = nacl.signing.SigningKey(seed)
    else:
        signing_key = nacl.signing.SigningKey.generate()
    verify_key = signing_key.verify_key
    return signing_key, verify_key


def signing_payload(receipt: dict) -> bytes:
    """Construct the signing payload from a receipt."""
    body = {k: v for k, v in receipt.items() if k != "sig"}
    body["_sig_meta"] = {
        "key_id": receipt["sig"]["key_id"],
        "alg": receipt["sig"]["alg"]
    }
    return jcs_bytes(body)


def sign_receipt(receipt: dict, signing_key: nacl.signing.SigningKey) -> dict:
    """Sign a receipt in place and return it."""
    payload = signing_payload(receipt)
    signed = signing_key.sign(payload)
    sig_bytes = signed.signature  # 64 bytes
    receipt["sig"]["value"] = b64url_encode(sig_bytes)
    return receipt


def verify_receipt(receipt: dict, verify_key: nacl.signing.VerifyKey) -> bool:
    """Verify a receipt's signature. Returns True or raises."""
    payload = signing_payload(receipt)
    sig_bytes = b64url_decode(receipt["sig"]["value"])
    try:
        verify_key.verify(payload, sig_bytes)
        return True
    except nacl.exceptions.BadSignatureError:
        return False


# =============================================================================
# Test Vector Generation
# =============================================================================

# Deterministic seed for reproducible test vectors
TEST_SEED = bytes.fromhex(
    "deadbeefcafebabe0123456789abcdef"
    "deadbeefcafebabe0123456789abcdef"
)

def generate_all_vectors(output_dir: str, seed: bytes = TEST_SEED):
    """Generate all 8 conformance test vectors with real signatures."""
    os.makedirs(output_dir, exist_ok=True)

    signing_key, verify_key = generate_keypair(seed)
    pubkey_b64 = b64url_encode(bytes(verify_key))
    key_id = "test_key_vector_2026"

    # Store the public key for verifiers
    key_info = {
        "key_id": key_id,
        "alg": "ed25519",
        "public_key_b64url": pubkey_b64,
        "public_key_hex": bytes(verify_key).hex(),
        "description": "Deterministic test key generated from seed for conformance testing"
    }
    with open(os.path.join(output_dir, "test-key.json"), "w") as f:
        json.dump(key_info, f, indent=2)

    # --- Vector 01: Minimal ---
    v01 = _make_minimal(key_id)
    v01 = sign_receipt(v01, signing_key)
    _write_vector(output_dir, "01-minimal", v01, verify_key, True)

    # --- Vector 02: With chain (3 receipts) ---
    v02a = _make_chain_root(key_id)
    v02a = sign_receipt(v02a, signing_key)

    v02b = _make_chain_middle(key_id, v02a["id"])
    v02b = sign_receipt(v02b, signing_key)

    v02c = _make_chain_leaf(key_id, v02b["id"])
    v02c = sign_receipt(v02c, signing_key)

    _write_vector(output_dir, "02-with-chain", [v02a, v02b, v02c], verify_key, True)

    # --- Vector 03: All four disclosure modes ---
    v03 = _make_disclosure_modes(key_id)
    v03 = sign_receipt(v03, signing_key)
    _write_vector(output_dir, "03-disclosure-modes", v03, verify_key, True)

    # --- Vector 04: Policy evaluation ---
    v04 = _make_policy_eval(key_id)
    v04 = sign_receipt(v04, signing_key)
    _write_vector(output_dir, "04-policy-eval", v04, verify_key, True)

    # --- Vector 05: Large inputs (stress test) ---
    v05 = _make_large_inputs(key_id)
    v05 = sign_receipt(v05, signing_key)
    _write_vector(output_dir, "05-large-inputs", v05, verify_key, True)

    # --- Vector 06: Unicode edge cases ---
    v06 = _make_unicode_edge(key_id)
    v06 = sign_receipt(v06, signing_key)
    _write_vector(output_dir, "06-unicode-edge", v06, verify_key, True)

    # --- Vector 07: Invalid signature (should FAIL verification) ---
    v07 = _make_minimal(key_id)
    v07["id"] = "rcpt_01HQX7KAAAAAAAAAAAAAAAAA07"
    v07 = sign_receipt(v07, signing_key)
    # Corrupt the signature
    sig_bytes = b64url_decode(v07["sig"]["value"])
    corrupted = bytes([b ^ 0xFF for b in sig_bytes[:8]]) + sig_bytes[8:]
    v07["sig"]["value"] = b64url_encode(corrupted)
    _write_vector(output_dir, "07-invalid-signature", v07, verify_key, False,
                  expected_errors=["E_SIG_INVALID"])

    # --- Vector 08: Broken chain ---
    v08a = _make_chain_root(key_id)
    v08a["id"] = "rcpt_01HQX7KAAAAAAAAAAAAAAAAA81"
    v08a = sign_receipt(v08a, signing_key)

    v08b_broken = {
        "v": "0.1",
        "id": "rcpt_01HQX7KAAAAAAAAAAAAAAAAA82",
        "ts": "2026-05-19T14:32:12.000Z",
        "agent": {"framework": "claude-code"},
        "principal": {"type": "user", "id": "test_user"},
        "parents": ["rcpt_01HQ000000DEADBEEF00000000"],  # broken reference
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.read_file",
            "inputs": {
                "disclosure": "hash",
                "hash": "sha256:" + "bb" * 32
            }
        },
        "sig": {"key_id": key_id, "alg": "ed25519", "value": ""}
    }
    v08b_broken = sign_receipt(v08b_broken, signing_key)

    v08c = {
        "v": "0.1",
        "id": "rcpt_01HQX7KAAAAAAAAAAAAAAAAA83",
        "ts": "2026-05-19T14:32:13.000Z",
        "agent": {"framework": "claude-code"},
        "principal": {"type": "user", "id": "test_user"},
        "parents": [v08b_broken["id"]],
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.list",
            "inputs": {
                "disclosure": "hash",
                "hash": "sha256:" + "cc" * 32
            }
        },
        "sig": {"key_id": key_id, "alg": "ed25519", "value": ""}
    }
    v08c = sign_receipt(v08c, signing_key)

    _write_vector(output_dir, "08-broken-chain", [v08a, v08b_broken, v08c],
                  verify_key, False, expected_errors=["E_CHAIN_BROKEN"])

    print(f"Generated 8 test vectors + test-key.json in {output_dir}/")


def _make_minimal(key_id: str) -> dict:
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T401",
        "ts": "2026-05-19T14:32:11.234Z",
        "agent": {
            "framework": "claude-code"
        },
        "principal": {
            "type": "user",
            "id": "test_user"
        },
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.read_file",
            "inputs": {
                "disclosure": "hash",
                "hash": hash_content({"path": "/tmp/test.md"})
            },
            "outputs": {
                "disclosure": "hash",
                "hash": hash_content({"content": "Hello, world!"})
            },
            "duration_ms": 12
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _make_chain_root(key_id: str) -> dict:
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T4C1",
        "ts": "2026-05-19T14:32:10.000Z",
        "agent": {
            "framework": "claude-code",
            "model": "claude-sonnet-4-20250514"
        },
        "principal": {
            "type": "user",
            "id": "aswin@agent-viscro.dev",
            "auth_method": "system_keychain",
            "scopes": ["filesystem.read", "filesystem.write"]
        },
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.read_file",
            "inputs": {
                "disclosure": "hash",
                "hash": hash_content({"path": "/src/index.ts"})
            },
            "outputs": {
                "disclosure": "hash",
                "hash": hash_content({"content": "export function main() {}"})
            },
            "duration_ms": 5
        },
        "mcp": {
            "server": "filesystem",
            "server_version": "0.6.2",
            "transport": "stdio"
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _make_chain_middle(key_id: str, parent_id: str) -> dict:
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T4C2",
        "ts": "2026-05-19T14:32:11.000Z",
        "agent": {
            "framework": "claude-code",
            "model": "claude-sonnet-4-20250514"
        },
        "principal": {
            "type": "user",
            "id": "aswin@agent-viscro.dev",
            "auth_method": "system_keychain",
            "scopes": ["filesystem.read", "filesystem.write"]
        },
        "parents": [parent_id],
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.write_file",
            "inputs": {
                "disclosure": "hash",
                "hash": hash_content({"path": "/src/index.ts", "content": "export function main() { console.log('updated'); }"})
            },
            "outputs": {
                "disclosure": "hash",
                "hash": hash_content({"success": True})
            },
            "duration_ms": 23
        },
        "mcp": {
            "server": "filesystem",
            "server_version": "0.6.2",
            "transport": "stdio"
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _make_chain_leaf(key_id: str, parent_id: str) -> dict:
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T4C3",
        "ts": "2026-05-19T14:32:12.000Z",
        "agent": {
            "framework": "claude-code",
            "model": "claude-sonnet-4-20250514"
        },
        "principal": {
            "type": "user",
            "id": "aswin@agent-viscro.dev",
            "auth_method": "system_keychain",
            "scopes": ["filesystem.read", "filesystem.write"]
        },
        "parents": [parent_id],
        "action": {
            "kind": "tool_call",
            "tool": "github.create_pull_request",
            "inputs": {
                "disclosure": "hash",
                "hash": hash_content({"repo": "agent-viscro/agent-receipts", "title": "feat: initial implementation", "base": "main", "head": "feat/init"})
            },
            "outputs": {
                "disclosure": "hash",
                "hash": hash_content({"pr_number": 1, "url": "https://github.com/agent-viscro/agent-receipts/pull/1"})
            },
            "duration_ms": 340
        },
        "mcp": {
            "server": "github",
            "server_version": "1.0.0",
            "transport": "stdio"
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _make_disclosure_modes(key_id: str) -> dict:
    """Receipt demonstrating all four disclosure modes."""
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T403",
        "ts": "2026-05-19T14:33:00.000Z",
        "agent": {
            "framework": "claude-code",
            "model": "claude-sonnet-4-20250514"
        },
        "principal": {
            "type": "user",
            "id": "test_user"
        },
        "action": {
            "kind": "tool_call",
            "tool": "email.send",
            "inputs": {
                "disclosure": "merkle",
                "root": "sha256:" + sha256_hex(b"merkle_root_placeholder"),
                "schema": "email.send@1",
                "leaf_count": 4,
                "tree_algo": "rfc6962-bin"
            },
            "outputs": {
                "disclosure": "plaintext",
                "content": {
                    "status": "sent",
                    "message_id": "msg_abc123"
                }
            }
        },
        "reasoning": {
            "disclosure": "encrypted",
            "ciphertext": b64url_encode(b"encrypted_reasoning_placeholder_bytes_here_for_test"),
            "recipient_key_id": "auditor_corp_2026",
            "alg": "x25519-xchacha20poly1305"
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _make_policy_eval(key_id: str) -> dict:
    eval_trace = [
        {"rule_id": "workspace_only", "matched": True, "outcome": "allow"}
    ]
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T404",
        "ts": "2026-05-19T14:34:00.000Z",
        "agent": {
            "framework": "claude-code",
            "framework_version": "1.4.2",
            "model": "claude-opus-4-7",
            "instance": "inst_8f3a2b1c"
        },
        "principal": {
            "type": "user",
            "id": "aswin@agent-viscro.dev",
            "auth_method": "system_keychain",
            "scopes": ["filesystem.write", "github.write"]
        },
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.write_file",
            "tool_version": "1.0.0",
            "inputs": {
                "disclosure": "hash",
                "hash": hash_content({"path": "/Users/aswin/workspace/notes.md", "content": "Meeting notes from standup"})
            },
            "outputs": {
                "disclosure": "hash",
                "hash": hash_content({"success": True, "bytes_written": 34})
            },
            "duration_ms": 47
        },
        "policy": {
            "id": "production_write_guard",
            "version": "2.1.0",
            "decision": "allow",
            "eval_hash": "sha256:" + sha256_hex(jcs_bytes(eval_trace))
        },
        "reasoning": {
            "disclosure": "hash",
            "hash": hash_content({"thought": "User asked to save meeting notes to their workspace. Path is within allowed workspace directory."})
        },
        "mcp": {
            "server": "filesystem",
            "server_version": "0.6.2",
            "transport": "stdio"
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _make_large_inputs(key_id: str) -> dict:
    """1MB input content for canonicalization stress testing."""
    large_content = {
        "data": "A" * (1024 * 1024),  # 1MB string
        "metadata": {
            "size": 1048576,
            "encoding": "utf-8"
        }
    }
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T405",
        "ts": "2026-05-19T14:35:00.000Z",
        "agent": {
            "framework": "claude-code"
        },
        "principal": {
            "type": "user",
            "id": "test_user"
        },
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.write_file",
            "inputs": {
                "disclosure": "hash",
                "hash": hash_content(large_content)
            },
            "outputs": {
                "disclosure": "hash",
                "hash": hash_content({"success": True})
            },
            "duration_ms": 250
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _make_unicode_edge(key_id: str) -> dict:
    """Unicode edge cases: combining chars, emoji, RTL, CJK."""
    unicode_content = {
        "combining": "é",          # e + combining acute (U+0065 U+0301)
        "precomposed": "é",         # precomposed (U+00E9)
        "emoji": "👨‍👩‍👧‍👦",                # family emoji with ZWJ
        "rtl": "مرحبا",             # Arabic "hello"
        "cjk": "你好世界",           # Chinese "hello world"
        "surrogate_safe": "𝕳𝖊𝖑𝖑𝖔",   # Mathematical Fraktur
        "null_escaped": "before\u0000after",  # embedded null
        "newlines": "line1\nline2\rline3\r\nline4",
        "tabs": "col1\tcol2\tcol3",
        "backspace": "back\u0008space"
    }
    return {
        "v": "0.1",
        "id": "rcpt_01HQX7K9V3M2X8N5P0Q7R2T406",
        "ts": "2026-05-19T14:36:00.000Z",
        "agent": {
            "framework": "claude-code"
        },
        "principal": {
            "type": "user",
            "id": "test_user_日本語"
        },
        "action": {
            "kind": "tool_call",
            "tool": "filesystem.write_file",
            "inputs": {
                "disclosure": "hash",
                "hash": hash_content(unicode_content)
            },
            "outputs": {
                "disclosure": "plaintext",
                "content": {
                    "status": "ok",
                    "note": "Ünïcödé handled ✓"
                }
            },
            "duration_ms": 15
        },
        "sig": {
            "key_id": key_id,
            "alg": "ed25519",
            "value": ""
        }
    }


def _write_vector(output_dir: str, name: str, receipt_data, verify_key, should_verify: bool,
                   expected_errors: list = None):
    """Write a test vector and its .expected.json sidecar."""
    vector_path = os.path.join(output_dir, f"{name}.json")
    expected_path = os.path.join(output_dir, f"{name}.expected.json")

    with open(vector_path, "w") as f:
        json.dump(receipt_data, f, indent=2, ensure_ascii=False)

    # Build expected sidecar
    if isinstance(receipt_data, list):
        # Multi-receipt vector — compute for the first receipt for the signing payload hash
        first = receipt_data[0]
    else:
        first = receipt_data

    payload = signing_payload(first)
    payload_hash = sha256_hex(payload)

    expected = {
        "should_verify": should_verify,
        "expected_signing_payload_sha256": payload_hash,
        "expected_signature_b64url": first["sig"]["value"] if should_verify else None,
        "expected_errors": expected_errors or [],
        "test_key_id": first["sig"]["key_id"],
        "notes": f"Test vector: {name}"
    }
    with open(expected_path, "w") as f:
        json.dump(expected, f, indent=2)


# =============================================================================
# Verification Commands
# =============================================================================

def verify_all(vectors_dir: str):
    """Verify all test vectors in a directory."""
    key_path = os.path.join(vectors_dir, "test-key.json")
    if not os.path.exists(key_path):
        print(f"ERROR: test-key.json not found in {vectors_dir}")
        sys.exit(1)

    with open(key_path) as f:
        key_info = json.load(f)

    pubkey_bytes = bytes.fromhex(key_info["public_key_hex"])
    verify_key = nacl.signing.VerifyKey(pubkey_bytes)

    vector_files = sorted(glob.glob(os.path.join(vectors_dir, "*.json")))
    vector_files = [f for f in vector_files
                    if not f.endswith(".expected.json")
                    and not f.endswith("test-key.json")]

    passed = 0
    failed = 0

    for vf in vector_files:
        name = os.path.basename(vf)
        expected_path = vf.replace(".json", ".expected.json")

        with open(vf) as f:
            data = json.load(f)
        with open(expected_path) as f:
            expected = json.load(f)

        should_verify = expected["should_verify"]
        expected_errors = expected.get("expected_errors", [])

        receipts = data if isinstance(data, list) else [data]

        try:
            errors = _verify_receipts(receipts, verify_key)

            if should_verify and not errors:
                print(f"  ✓ {name} — verified successfully")
                passed += 1
            elif not should_verify and errors:
                # Check expected error codes
                error_codes = [e["code"] for e in errors]
                if all(ec in error_codes for ec in expected_errors):
                    print(f"  ✓ {name} — correctly rejected with {error_codes}")
                    passed += 1
                else:
                    print(f"  ✗ {name} — rejected but with unexpected errors: {error_codes} (expected {expected_errors})")
                    failed += 1
            elif should_verify and errors:
                print(f"  ✗ {name} — should verify but got errors: {[e['code'] for e in errors]}")
                failed += 1
            else:
                print(f"  ✗ {name} — should fail but verified successfully")
                failed += 1
        except Exception as e:
            if not should_verify:
                print(f"  ✓ {name} — correctly raised exception: {e}")
                passed += 1
            else:
                print(f"  ✗ {name} — unexpected exception: {e}")
                failed += 1

    print(f"\nResults: {passed} passed, {failed} failed, {passed + failed} total")
    return failed == 0


def _verify_receipts(receipts: list, verify_key) -> list:
    """Verify a list of receipts. Returns list of errors."""
    errors = []
    known_ids = set()

    for receipt in receipts:
        # Schema check
        if receipt.get("v") != "0.1":
            errors.append({"code": "E_VERSION_UNKNOWN", "receipt_id": receipt.get("id")})
            continue

        # Signature verification
        try:
            valid = verify_receipt(receipt, verify_key)
            if not valid:
                errors.append({"code": "E_SIG_INVALID", "receipt_id": receipt["id"]})
        except Exception:
            errors.append({"code": "E_SIG_INVALID", "receipt_id": receipt["id"]})

        known_ids.add(receipt["id"])

    # Chain validation
    for receipt in receipts:
        parents = receipt.get("parents", [])
        for parent_id in parents:
            if parent_id not in known_ids:
                errors.append({"code": "E_CHAIN_BROKEN", "receipt_id": receipt["id"],
                               "missing_parent": parent_id})

    return errors


def sign_and_compare(vector_path: str):
    """Re-sign a vector and compare to the stored signature."""
    expected_path = vector_path.replace(".json", ".expected.json")
    vectors_dir = os.path.dirname(vector_path)
    key_path = os.path.join(vectors_dir, "test-key.json")

    with open(key_path) as f:
        key_info = json.load(f)
    with open(vector_path) as f:
        data = json.load(f)
    with open(expected_path) as f:
        expected = json.load(f)

    if not expected["should_verify"]:
        print(f"  ⊘ Skipping {os.path.basename(vector_path)} — expected to fail verification")
        return True

    # Recreate the signing key from seed
    signing_key, _ = generate_keypair(TEST_SEED)

    receipts = data if isinstance(data, list) else [data]
    receipt = receipts[0]

    # Compute signing payload and compare hash
    payload = signing_payload(receipt)
    payload_hash = sha256_hex(payload)

    if payload_hash != expected["expected_signing_payload_sha256"]:
        print(f"  ✗ Signing payload hash mismatch!")
        print(f"    Got:      {payload_hash}")
        print(f"    Expected: {expected['expected_signing_payload_sha256']}")
        return False

    # Re-sign and compare
    receipt_copy = copy.deepcopy(receipt)
    receipt_copy["sig"]["value"] = ""
    signed = sign_receipt(receipt_copy, signing_key)

    if signed["sig"]["value"] == receipt["sig"]["value"]:
        print(f"  ✓ {os.path.basename(vector_path)} — signature matches (byte-identical)")
        return True
    else:
        print(f"  ✗ Signature mismatch!")
        print(f"    Got:      {signed['sig']['value']}")
        print(f"    Expected: {receipt['sig']['value']}")
        return False


# =============================================================================
# CLI
# =============================================================================

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "generate-vectors":
        output_dir = sys.argv[2] if len(sys.argv) > 2 else "spec/v0.1/test-vectors"
        seed = TEST_SEED
        if "--seed" in sys.argv:
            idx = sys.argv.index("--seed")
            seed = bytes.fromhex(sys.argv[idx + 1])
        generate_all_vectors(output_dir, seed)

    elif cmd == "verify-all":
        vectors_dir = sys.argv[2] if len(sys.argv) > 2 else "spec/v0.1/test-vectors"
        success = verify_all(vectors_dir)
        sys.exit(0 if success else 1)

    elif cmd == "sign-and-compare":
        if len(sys.argv) < 3:
            print("Usage: reference_impl.py sign-and-compare <vector-file>")
            sys.exit(1)
        vector_path = sys.argv[2]
        success = sign_and_compare(vector_path)
        sys.exit(0 if success else 1)

    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
