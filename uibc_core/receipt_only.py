"""Verify a receipt whose signature lives in a sidecar — the shape round 105/106 measured.

Why this module exists. Our production verifier `verify()` takes a *package*:
a directory with a known layout, a manifest, an evidence root. A bare receipt
with a detached signature is not that, so until now the only code that could
judge one lived in `tools/`, i.e. outside the product. That is the wrong place
for a rule we now have foreign evidence for: their four conformance cases say
exactly which receipt shapes must pass, fail and error, and a tool that only
lives in `tools/` cannot be called by anything that ships.

This entry is deliberately narrow and read-only:

- it does not touch `verify()`, `aee`, or the package path at all;
- it takes two files and returns a dict, no side effects, no writes;
- it separates *why* a receipt was refused, because round 106 measured that
  "FAIL" hides three different reasons (payload not parseable, payload not the
  signed bytes, signature wrong) and a caller can act differently on each.

What it deliberately does **not** prove. The key is the one embedded in the
receipt, so a verifier can only establish that the receipt is internally
consistent — that it was signed by the key it names. Anyone can mint such a
receipt with their own key. Hence the verdict vocabulary: nothing here ever
returns "VALID" or "trusted". The strongest result is
`SELF_DECLARED_KEY_MATCHES`, and the report carries `provenance: false` on every
path, including the success path, so the flag cannot be lost by a caller that
only reads the verdict.

Why the payload is verified as the *string that is in the receipt*, not as a
re-canonicalisation of its parsed object: round 106 showed their envelope is
pretty-printed while their payload string is canonical. Re-canonicalising before
verifying would accept a payload that was never the signed bytes; parsing the
envelope strictly would reject receipts their own protocol accepts. Both mistakes
are measurable, and both are avoided by keeping the two questions apart.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

from . import ed25519
from .canonical import canonicalize

# Verdicts. Ordered by the gate that produced them, not by severity.
OK_SELF_DECLARED_KEY = "SELF_DECLARED_KEY_MATCHES"
ENVELOPE_UNPARSEABLE = "ENVELOPE_UNPARSEABLE"
NO_PAYLOAD_MEMBER = "NO_PAYLOAD_MEMBER"
PAYLOAD_UNPARSEABLE = "PAYLOAD_UNPARSEABLE"
PAYLOAD_NOT_BODY = "PAYLOAD_NOT_BODY"
KEY_BINDING_MISMATCH = "KEY_BINDING_MISMATCH"
MISSING_SIGNATURE = "MISSING_SIGNATURE"
INVALID_SIGNATURE = "INVALID_SIGNATURE"

# Verdicts that mean "we could not judge", as opposed to "we judged and refused".
NOT_JUDGED = (ENVELOPE_UNPARSEABLE, NO_PAYLOAD_MEMBER, MISSING_SIGNATURE, KEY_BINDING_MISMATCH)


class _Refused(Exception):
    def __init__(self, verdict: str, detail: str) -> None:
        super().__init__(detail)
        self.verdict = verdict
        self.detail = detail


def _pairs_no_dupes(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate member name: %r" % (key,))
        seen[key] = value
    return seen


def _load_envelope(path: Path) -> dict:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise _Refused(ENVELOPE_UNPARSEABLE, "cannot read %s: %s" % (path.name, exc)) from None
    try:
        # Lenient about whitespace and member order on purpose; strict about
        # duplicate names, because two of them mean two readings of one field.
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs_no_dupes)
    except (ValueError, UnicodeDecodeError) as exc:
        raise _Refused(ENVELOPE_UNPARSEABLE, "envelope is not JSON: %s" % exc) from None


def _decode_public_key(verification: dict) -> tuple[bytes, str]:
    pem = verification.get("public_key")
    declared = verification.get("public_key_fingerprint") or ""
    if not isinstance(pem, str) or not pem.strip():
        raise _Refused(KEY_BINDING_MISMATCH, "receipt carries no public key")
    der = base64.b64decode("".join(line for line in pem.splitlines() if "PUBLIC KEY" not in line))
    full = "sha256:" + hashlib.sha256(der).hexdigest()
    if declared and not full.startswith(declared):
        raise _Refused(
            KEY_BINDING_MISMATCH,
            "declared fingerprint %s does not prefix the key actually present" % declared,
        )
    raw = der[-32:] if len(der) == 44 else der
    if len(raw) != 32:
        raise _Refused(KEY_BINDING_MISMATCH, "public key is not an Ed25519 key")
    return raw, full


def verify_detached_receipt(receipt_path, signature_path=None) -> dict:
    """Judge one detached-signature receipt. Read-only; returns a report dict.

    `signature_path` defaults to `<receipt>.sig`. The report always carries
    `provenance: false` and `key_authenticated_by`, so no caller can read the
    verdict as "this receipt is trusted".
    """
    receipt = Path(receipt_path)
    sig_path = Path(signature_path) if signature_path is not None else Path(str(receipt) + ".sig")

    report = {
        "receipt": receipt.name,
        "signature": sig_path.name,
        "provenance": False,
        "key_authenticated_by": "public key embedded in the receipt",
        "verdict": None,
        "detail": "",
        "not_judged": False,
        "observations": {},
    }

    try:
        envelope = _load_envelope(receipt)
        report["observations"]["envelope_is_canonical"] = canonicalize(envelope) == receipt.read_bytes()

        payload_text = envelope.get("signed_payload")
        if not isinstance(payload_text, str):
            raise _Refused(NO_PAYLOAD_MEMBER, "no signed_payload string in the receipt")
        try:
            payload = json.loads(payload_text, object_pairs_hook=_pairs_no_dupes)
        except ValueError as exc:
            raise _Refused(PAYLOAD_UNPARSEABLE, "signed_payload is not JSON: %s" % exc) from None

        report["observations"]["payload_is_canonical"] = canonicalize(payload) == payload_text.encode("utf-8")
        body = {k: v for k, v in envelope.items() if k not in ("signed_payload", "signature")}
        if payload != body:
            raise _Refused(PAYLOAD_NOT_BODY, "signed_payload differs from the rest of the receipt")

        raw_key, full = _decode_public_key(envelope.get("verification") or {})
        report["observations"]["key_fingerprint"] = full

        if not sig_path.is_file():
            raise _Refused(MISSING_SIGNATURE, "no sidecar at %s" % sig_path.name)
        try:
            signature = base64.b64decode(sig_path.read_text(encoding="utf-8").strip(), validate=True)
        except ValueError as exc:
            raise _Refused(INVALID_SIGNATURE, "sidecar is not base64: %s" % exc) from None
        if len(signature) != 64:
            raise _Refused(INVALID_SIGNATURE, "signature is %d bytes, not 64" % len(signature))

        # The signed bytes are the payload *string* exactly as stored.
        if not ed25519.verify(raw_key, payload_text.encode("utf-8"), signature):
            raise _Refused(INVALID_SIGNATURE, "signature does not verify over the signed_payload string")

        report["verdict"] = OK_SELF_DECLARED_KEY
        report["detail"] = "signature verifies over the stored payload; key is self-declared, not vouched for"
    except _Refused as refusal:
        report["verdict"] = refusal.verdict
        report["detail"] = refusal.detail
        report["not_judged"] = refusal.verdict in NOT_JUDGED

    return report
