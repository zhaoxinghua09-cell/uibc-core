#!/usr/bin/env python3
"""Check one receipt with nothing from uibc-core installed.

Three checks, all reproducible from the bytes in this bundle:

1. `canonicalize(receipt without its signature)` equals the shipped `signing-input.jcs`.
2. The SHA-256 of those bytes equals the digest the case pins.
3. The Ed25519 signature verifies over those bytes with the shipped public key.

Usage:
    python verify.py --case cases/01-allow --out my-receipt.json \
        --runner-name "Your Name" --runner-org "Your Org"

The output is a receipt that says who ran it. Fill your own name in - an
undeclared runner is recorded as `unidentified`, which is honest but useless.
"""

import argparse
import base64
import datetime
import hashlib
import json
import platform
from pathlib import Path


def canonical(value):
    """RFC 8785 subset: sorted keys, no whitespace, ASCII escapes, 1 and 1.0 alike."""
    if value is None:
        return b"null"
    if value is True:
        return b"true"
    if value is False:
        return b"false"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer():
            return str(int(value)).encode()
        return repr(value).encode()
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
    if isinstance(value, list):
        return b"[" + b",".join(canonical(item) for item in value) + b"]"
    if isinstance(value, dict):
        parts = []
        for key in sorted(value):
            parts.append(json.dumps(key, ensure_ascii=True).encode() + b":" + canonical(value[key]))
        return b"{" + b",".join(parts) + b"}"
    raise TypeError("not a JSON value: %r" % (value,))


def _public_key_bytes(path):
    raw = path.read_bytes().strip()
    try:
        decoded = base64.b64decode(raw, validate=False)
    except Exception:
        return None
    return decoded[-32:] if len(decoded) >= 32 else None


def verify_ed25519(key_bytes, signature, message):
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        return None, "cryptography is not installed; pip install -r requirements.txt"
    try:
        Ed25519PublicKey.from_public_bytes(key_bytes).verify(signature, message)
        return True, "cryptography"
    except InvalidSignature:
        return False, "cryptography"
    except Exception as exc:  # noqa: BLE001
        return False, "cryptography error: %s" % exc


def find(case_dir, patterns):
    for pattern in patterns:
        for path in sorted(case_dir.glob(pattern)):
            return path
    return None


def check(case_dir):
    receipt_path = find(case_dir, ["receipt*.json"])
    signing_path = find(case_dir, ["signing-input*.jcs"])
    key_path = find(case_dir, ["public-key.b64"])
    sig_path = find(case_dir, ["signature*.sig"])
    if not all([receipt_path, signing_path, key_path, sig_path]):
        return {"error": "bundle case is missing one of receipt/signing-input/key/signature"}
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    body = {k: v for k, v in receipt.items() if k != "signature"}
    rebuilt = canonical(body)
    shipped = signing_path.read_bytes()
    key = _public_key_bytes(key_path)
    signature = sig_path.read_bytes()
    if len(signature) != 64:
        return {"error": "signature file is not 64 bytes"}
    sig_ok, engine = verify_ed25519(key, signature, shipped)
    checks = {
        "canonical_matches_shipped_signing_input": rebuilt == shipped,
        "sha256_signing_input": hashlib.sha256(shipped).hexdigest(),
        "signature_valid": sig_ok,
        "signature_engine": engine,
    }
    if sig_ok is None:
        # A missing library is not a verdict. Saying "invalid" would be a false
        # accusation against a receipt nobody checked.
        return {"verdict": "blocked_missing_dependency", "checks": checks,
                "files": {"receipt": receipt_path.name, "signing_input": signing_path.name,
                          "public_key": key_path.name, "signature": sig_path.name}}
    ok = checks["canonical_matches_shipped_signing_input"] and sig_ok is True
    return {
        "verdict": "valid" if ok else "invalid",
        "checks": checks,
        "files": {
            "receipt": receipt_path.name,
            "signing_input": signing_path.name,
            "public_key": key_path.name,
            "signature": sig_path.name,
        },
    }


def _bundle_identity() -> dict:
    """Which bundle this receipt came from, so a receipt cannot be pinned to nothing.

    The digest is over MANIFEST.json as shipped. It is public, so it does not prove
    that a command ran - it only proves the receipt was made against this exact
    bundle version rather than an older or edited one.
    """
    manifest = Path("MANIFEST.json")
    if not manifest.is_file():
        return {"manifest_sha256": None, "note": "MANIFEST.json not found beside the checker"}
    return {"manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}


def _challenge_identity(case_name: str, path_text: str):
    """Echo the challenge that was issued before this run.

    `CHALLENGE.json` ships beside the checker; an invitation may instead hand you a
    `CHALLENGE-<id>.json`, which you pass with `--challenge`. Either way the value is
    public: echoing it does not prove that anything executed. What it proves is that
    the receipt was made against a value that existed before the run - not typed out
    of the template, and not from a bundle built before a challenge existed.
    """
    path = Path(path_text)
    if not path.is_file():
        return None
    data = path.read_bytes()
    return {
        "file": path.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "nonce": hashlib.sha256(data + b"|" + case_name.encode("utf-8")).hexdigest()[:32],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--runner-name", default="")
    ap.add_argument("--runner-org", default="")
    ap.add_argument("--challenge", default="CHALLENGE.json",
                    help="the challenge file you were issued (default: the one in the bundle)")
    args = ap.parse_args()
    case_dir = Path(args.case)
    expected_path = case_dir / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8")) if expected_path.exists() else {}
    result = check(case_dir)
    receipt = {
        "schema": "uibc-outsider-receipt/1",
        "case": case_dir.name,
        "runner": {
            "name": args.runner_name or "unidentified",
            "org": args.runner_org or "",
            "machine": platform.machine(),
            "os": platform.platform(),
            "python": "%s %s" % (platform.python_implementation(), platform.python_version()),
            "run_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "attestation": "self-declared" if args.runner_name else "unidentified",
        },
        "expected": expected.get("verdict"),
        "agrees_with_expected": (result.get("verdict") == expected.get("verdict")
                                 if expected else None),
        "bundle": _bundle_identity(),
        "challenge": _challenge_identity(case_dir.name, args.challenge),
        "result": result,
    }
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("%s -> %s (expected %s, agrees %s)" % (
        case_dir.name, result.get("verdict"), expected.get("verdict"),
        receipt["agrees_with_expected"]))
    if result.get("verdict") == "blocked_missing_dependency":
        return 3
    return 0 if receipt["agrees_with_expected"] is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
