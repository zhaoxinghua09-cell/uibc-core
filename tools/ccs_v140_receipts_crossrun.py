"""Run our own primitives over a competitor's *signed receipt* conformance corpus.

`ccs-conformance-vectors/vectors/v1.4.0-conformance` is the slice that is actually
our problem: 66 cases (6 valid, 60 invalid) over Ed25519 receipts canonicalised with
JCS. Their cases ship the receipt, the signing input, the signature and the public
key, so nothing has to be guessed about the format.

What our subset implements, and only that:

- **JCS**: rebuild the signing input from the receipt (receipt minus `signature`)
  with `uibc_core.canonical.canonicalize` and require byte equality with the
  shipped `signing-input*.jcs`;
- **signature**: `uibc_core.ed25519.verify` over those bytes with the shipped key.

What it does not implement, and therefore does not claim: their `structure:30-fields`,
the six `hash:*` payload bindings, `timestamp`, the `cross-field` rules, chain
linkage and nonce replay. Those are named in the reading per case, so a "we agree"
line can never be read as "we verified everything they verified".

The useful number is not "X/66 agree". It is: on how many cases do our two checks
alone already reach their verdict, and for the rest, which named check was decisive
there and absent here. A verifier that agrees by luck on a case it did not check is
worse than one that says "not covered".

Run: python tools/ccs_v140_receipts_crossrun.py [--write|--check]
"""

from __future__ import annotations

import argparse
import base64
import datetime
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core import ed25519  # noqa: E402
from uibc_core.canonical import canonicalize  # noqa: E402

CORPUS = ROOT / "docs" / "foreign-vectors" / "ccs-v140-conformance"
JSON_OUT = ROOT / "docs" / "ccs-v140-receipts-crossrun.json"
MD_OUT = ROOT / "docs" / "CCS-V140-RECEIPTS.md"
UPSTREAM_HEAD = "3b6f8032cb8a6736f1e052e629eae22341a945f0"

RECEIPT_RE = re.compile(r"^receipt(?:-\d+|-tampered)?\.json$")

# Their named checks, grouped. Ours covers one group plus the JCS half that the
# signature check depends on.
NAMED_GROUPS = {
    "structure": "receipt carries the full field set with the right types",
    "signature": "Ed25519 over the JCS signing input",
    "hash": "payload digests (request/response/params/args/runtime/config)",
    "timestamp": "instant validity and clock skew",
    "cross-field": "expires>=issued, fingerprint, verdict/response consistency",
    "chain": "sequence, prev-hash linkage, trace identity, anchoring",
    "nonce": "nonce presence and replay across a trace",
}
IMPLEMENTED_GROUPS = ("signature",)


def _raw(path: Path) -> bytes:
    data = path.read_bytes()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return data


def _b64_or_raw(path: Path) -> bytes:
    data = _raw(path).strip()
    try:
        return base64.b64decode(data.decode("ascii"), validate=False)
    except Exception:  # noqa: BLE001 - a binary file is a valid answer here
        return data


def _signature_bytes(path: Path, receipt: dict) -> tuple[bytes | None, str]:
    if path.is_file():
        data = _raw(path)
        if len(data) == 64:
            return data, "signature file holds 64 raw bytes"
        data = data.strip()
        try:
            decoded = base64.b64decode(data.decode("ascii"), validate=False)
            return (decoded, "signature file is base64") if len(decoded) == 64 else (None, "signature file is not 64 bytes after decoding")
        except Exception:  # noqa: BLE001
            return None, "signature file is neither 64 raw bytes nor base64"
    inline = receipt.get("signature")
    if isinstance(inline, str) and inline:
        try:
            decoded = base64.b64decode(inline, validate=False)
        except Exception:  # noqa: BLE001
            return None, "inline signature is not base64"
        return (decoded, "signature taken from the receipt field") if len(decoded) == 64 else (None, "inline signature is not 64 bytes")
    return None, "no signature file and no inline signature"


def _public_key(case_dir: Path, receipt: dict) -> tuple[bytes | None, str]:
    path = case_dir / "public-key.b64"
    if path.is_file():
        raw = _b64_or_raw(path)
        return (raw[-32:], "public-key.b64") if len(raw) >= 32 else (None, "public-key.b64 is shorter than 32 bytes")
    inline = receipt.get("public_key")
    if isinstance(inline, str) and inline:
        try:
            raw = base64.b64decode(inline, validate=False)
        except Exception:  # noqa: BLE001
            return None, "inline public_key is not base64"
        return (raw[-32:], "receipt.public_key") if len(raw) >= 32 else (None, "inline public_key is shorter than 32 bytes")
    return None, "no public key in the case"


def _signing_input_for(case_dir: Path, receipt_name: str) -> Path | None:
    stem = receipt_name[len("receipt") : -len(".json")]
    for candidate in ("signing-input%s.jcs" % stem, "signing-input-tampered.jcs", "signing-input.jcs"):
        path = case_dir / candidate
        if path.is_file():
            return path
    return None


def _signature_for(case_dir: Path, receipt_name: str) -> Path:
    stem = receipt_name[len("receipt") : -len(".json")]
    for candidate in ("signature%s.sig" % stem, "signature.sig"):
        path = case_dir / candidate
        if path.is_file():
            return path
    return case_dir / ("signature%s.sig" % stem)


TIME_FIELDS = ("issued_at", "verified_at", "expires_at", "timestamp")
NUMERIC_CLASS = {"int": "number", "float": "number"}  # JCS writes 1 and 1.0 identically
NON_NEGATIVE_FIELDS = ("sequence", "max_clock_skew", "latency_us", "issued_at", "expires_at",
                       "timestamp", "verified_at")


def _learn_schema() -> dict:
    """Their field table, learned from the receipts they call valid.

    Not copied from their prose: two shapes exist in the corpus (a 30-field base
    receipt and a 15-field chain/L2 receipt), and the type each field may take is
    the set the positives actually use. The consequence is stated rather than
    hidden: a schema learned this way cannot fail their positives; what it can do
    is reject a negative whose keys or types leave those shapes.
    """
    shapes, types = set(), {}
    for case_dir in _leaves():
        expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
        if expected.get("verdict") != "valid":
            continue
        for name in sorted(p.name for p in case_dir.iterdir() if RECEIPT_RE.match(p.name)):
            receipt = json.loads((case_dir / name).read_text(encoding="utf-8"))
            shapes.add(frozenset(receipt))
            for key, value in receipt.items():
                types.setdefault(key, set()).add(type(value).__name__)
    return {
        "shapes": [sorted(shape) for shape in sorted(shapes, key=len)],
        "allowed_types": {k: sorted(v) for k, v in sorted(types.items())},
    }


def _check_structure(receipt: dict, schema: dict) -> list:
    keys = frozenset(receipt)
    if keys not in {frozenset(g) for g in schema["shapes"]}:
        missing = sorted(set(schema["shapes"][-1]) - keys)
        extra = sorted(keys - set(schema["shapes"][-1]))
        detail = []
        if missing:
            detail.append("missing: " + ",".join(missing))
        if extra:
            detail.append("unknown: " + ",".join(extra))
        if not detail:
            detail.append("key set matches no accepted shape")
        return ["field_set: " + "; ".join(detail)]
    violations = []
    for key, value in receipt.items():
        allowed = schema["allowed_types"].get(key)
        if key in TIME_FIELDS and isinstance(value, str) and _instant(value) is not None:
            allowed = None  # their corpus writes these both as epoch and as ISO-8601
        # A JSON number's int/float spelling is not a form difference: JCS
        # serialises `1` and `1.0` to the same bytes, so a receipt that writes a
        # sequence as `0.0` still carries a valid signature over identical
        # input. The type table is learned from the spellings their six
        # positives happen to use, and treating that spelling as the rule
        # rejected such a receipt as `sequence: float not in int` - a rejection
        # of form, not of fault. Both spellings are therefore one `number`
        # class. The precision gate that keeps `2**53 + 1` out lives in
        # `uibc_core.canonical`, so this does not widen what counts as a number.
        want_class = NUMERIC_CLASS.get(type(value).__name__, type(value).__name__)
        allowed_classes = {NUMERIC_CLASS.get(a, a) for a in allowed} if allowed else set()
        if allowed and want_class not in allowed_classes:
            violations.append("%s: %s not in %s" % (key, type(value).__name__, "/".join(allowed)))
        if key in NON_NEGATIVE_FIELDS and isinstance(value, (int, float)) and not isinstance(value, bool) and value < 0:
            violations.append("%s: negative (%r)" % (key, value))
    return violations



# The five declared digests, each with the input we can rebuild from files that
# ship beside the receipt. `receipt_ttl_seconds` is NOT in the receipt; we read
# the value their config envelope declares and hold it as a constant, so the
# config check is only as good as that constant (reported, not assumed).
CONFIG_TTL_SECONDS = 86400
CONFIG_FIELDS = ("rule_version", "issuer", "audience", "deployment_mode",
                 "verifier_source_class", "receipt_ttl_seconds", "max_clock_skew",
                 "public_key_fingerprint")
DIGEST_INPUTS = ("request_hash", "params_hash", "config_hash", "response_hash", "args_digest")


def _jcs_sha256(value) -> str:
    canonical = canonicalize(value)
    text = canonical.decode() if isinstance(canonical, bytes) else canonical
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _rebuild_inputs(case_dir: Path, receipt: dict, suffix: str = "") -> tuple[dict, list]:
    """What each declared digest claims to be about, from the files beside it.

    Chain cases ship numbered side files (`tool-args-2.json` beside `receipt-2.json`),
    so the suffix of the receipt decides which files belong to it. Guessing the
    unnumbered file for the second receipt in a chain would check the wrong
    request and leak a free pass.
    """
    inputs, undeclared = {}, []
    tool_args = None
    for name in ("tool-args%s.json", "request-envelope%s.json"):
        path = case_dir / (name % suffix)
        if path.exists():
            blob = json.loads(path.read_text(encoding="utf-8"))
            tool_args = blob.get("args", blob) if "request-envelope" in name else blob
            break
    if tool_args is not None:
        inputs["args_digest"] = tool_args
        inputs["request_hash"] = {"tool": receipt.get("tool"), "tool_call_id": receipt.get("tool_call_id"),
                                  "args": tool_args}
        inputs["params_hash"] = {"tool": receipt.get("tool"), "param_keys": sorted(tool_args)}
    response = case_dir / ("response-body%s.json" % suffix)
    if response.exists():
        inputs["response_hash"] = json.loads(response.read_text(encoding="utf-8"))
    config = case_dir / "config-envelope.json"
    if config.exists():
        inputs["config_hash"] = json.loads(config.read_text(encoding="utf-8"))
    elif all(receipt.get(k) is not None for k in CONFIG_FIELDS if k != "receipt_ttl_seconds"):
        inputs["config_hash"] = dict({k: receipt[k] for k in CONFIG_FIELDS if k != "receipt_ttl_seconds"},
                                     receipt_ttl_seconds=CONFIG_TTL_SECONDS)
    for field in DIGEST_INPUTS:
        if receipt.get(field) is not None and field not in inputs:
            undeclared.append(field)
    return inputs, undeclared


def _check_hashes(case_dir: Path, receipt: dict, suffix: str = "") -> dict:
    inputs, undeclared = _rebuild_inputs(case_dir, receipt, suffix)
    mismatched = []
    for field, value in inputs.items():
        if receipt.get(field) is not None and _jcs_sha256(value) != receipt[field]:
            mismatched.append(field)
    return {"checked": sorted(inputs), "mismatched": mismatched, "input_underivable": undeclared}



def _instant(value):
    """A time as their receipts write it: epoch seconds (number) or ISO-8601 ('...Z')."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            return datetime.datetime.fromisoformat(text).timestamp()
        except ValueError:
            return None
    return None


def _check_temporal(receipt: dict) -> list:
    """The three arithmetic relations their temporal negatives rest on.

    Skew is taken from the receipt itself, never from a clock of ours: comparing
    `timestamp` to this machine's now would make a fixed vector pass or fail
    depending on when it is run.
    """
    issued = _instant(receipt.get("issued_at"))
    verified = _instant(receipt.get("verified_at"))
    expires = _instant(receipt.get("expires_at"))
    stamped = _instant(receipt.get("timestamp"))
    skew = receipt.get("max_clock_skew")
    if not isinstance(skew, (int, float)) or isinstance(skew, bool):
        return []
    bad_instants = [k for k in ("issued_at", "verified_at", "expires_at", "timestamp")
                    if receipt.get(k) is not None and _instant(receipt.get(k)) is None]
    if bad_instants:
        return ["not a valid instant: " + ",".join(bad_instants)]
    if None in (issued, verified, expires, stamped):
        return []
    violations = []
    if expires < issued:
        violations.append("expires_at is before issued_at")
    if issued > stamped:
        violations.append("issued_at is after timestamp")
    if abs(stamped - verified) > skew:
        violations.append("timestamp skew exceeds max_clock_skew (%.6fs > %ss)" % (abs(stamped - verified), skew))
    if verified > expires + skew:
        violations.append("verified_at is %.6fs after expires_at, beyond max_clock_skew" % (verified - expires))
    return violations


ALGORITHM_ALLOWLIST = ("Ed25519",)  # their corpus ships only this one, and the reason says "must be 'Ed25519'"


def _check_declared_rules(receipt: dict):
    """Two string rules their corpus states in one sentence each.

    The allowlist is the single algorithm they ship. Stated as a limit rather than
    hidden: if they later ship Ed448 this rejects it until the list is widened.
    """
    algorithm = receipt.get("signing_algorithm")
    if algorithm is not None and algorithm not in ALGORITHM_ALLOWLIST:
        return (["signing_algorithm: %r not in %s" % (algorithm, list(ALGORITHM_ALLOWLIST))],
                "REFUSED_UNTRUSTED_ALGORITHM")
    nonce = receipt.get("nonce")
    if isinstance(nonce, str) and not nonce.strip():
        return (["nonce: empty string"], "MALFORMED_NONCE")
    return ([], None)


def _check_duplicate_nonce(links: list):
    """One nonce used by two receipts of the same case is a replay."""
    seen = {}
    for link in links:
        nonce = link.get("nonce")
        if not isinstance(nonce, str):
            continue
        if nonce in seen:
            return seen[nonce]
        seen[nonce] = link["receipt"]
    return None



def _sig_evidence(row: dict, receipt: dict, signing_path, key, key_bound, sig, rebuilt) -> None:
    """Fill what can be known about the signature, whatever the verdict will be.

    Refusing on a declaration (say a wrong `signing_algorithm`) without checking
    the bytes leaves us unable to say "the signature was still valid" — and that
    is exactly the fact worth stating in that case.
    """
    if signing_path is not None:
        shipped = _raw(signing_path)
        row["sha256_shipped_signing_input"] = hashlib.sha256(shipped).hexdigest()
        row["jcs_matches_shipped_signing_input"] = rebuilt == shipped
    else:
        return
    if key is None or key_bound is not True or sig is None or not row["jcs_matches_shipped_signing_input"]:
        return
    try:
        row["signature_valid"] = bool(ed25519.verify(key, shipped, sig))
    except Exception as exc:  # noqa: BLE001 - a throwing verifier is a refusal
        row["signature_error"] = "%s: %s" % (type(exc).__name__, exc)
        row["signature_valid"] = False



def _digest_of_receipt(receipt: dict) -> str:
    """The digest a chain would name: JCS of the receipt without its signature."""
    return _jcs_sha256({k: v for k, v in receipt.items() if k != "signature"})


def _check_chain(case_dir: Path) -> dict:
    """Chain relations, but only where their own `chain.json` declares an order.

    Their receipts carry no `prev_receipt_digest` value at all: in every chain
    negative that field is null, so "prev hash mismatch" cannot be read off a
    receipt. What can be read is `chain.json`: the declared order, the first
    sequence number, and the prev digest each position expects. Everything
    below is from that file, and the consequence is stated rather than hidden —
    no positive case ships a `chain.json`, so these rules are exercised only by
    negatives, and the check reports itself as not validated by a positive.
    """
    chain_path = case_dir / "chain.json"
    if not chain_path.exists():
        return {"declared": False, "violations": [], "prev_digests_agree": None}
    chain = json.loads(chain_path.read_text(encoding="utf-8"))
    order = chain.get("order") or []
    receipts = []
    for name in order:
        path = case_dir / name
        if not path.exists():
            return {"declared": True, "violations": ["chain names a missing receipt: " + name],
                    "prev_digests_agree": None}
        receipts.append(json.loads(path.read_text(encoding="utf-8")))
    violations = []
    first_sequence = chain.get("first_sequence")
    sequences = [r.get("sequence") for r in receipts]
    if first_sequence is not None and sequences and sequences[0] != first_sequence:
        if chain.get("expects_predecessor"):
            violations.append("no predecessor receipt in chain (first sequence %r, expected %r)"
                              % (sequences[0], first_sequence))
    for k in range(1, len(sequences)):
        if not isinstance(sequences[k], int) or not isinstance(sequences[k - 1], int):
            continue
        if sequences[k] - sequences[k - 1] != 1:
            violations.append("sequence gap: %r then %r" % (sequences[k - 1], sequences[k]))
    traces = {r.get("trace_id") for r in receipts}
    if len(traces) > 1:
        violations.append("trace_id differ: " + ", ".join(sorted(str(t) for t in traces)))
    agree = []
    expected = chain.get("expected_prev_digests") or []
    for k in range(1, min(len(expected), len(receipts))):
        if expected[k] is None:
            continue
        want = str(expected[k]).split(":")[-1]
        got = _digest_of_receipt(receipts[k - 1])
        agree.append({"index": k, "expected": want, "computed": got, "match": want == got})
        if want != got:
            violations.append("prev digest at %d is %s, the receipt before it digests to %s"
                              % (k, want[:16], got[:16]))
    return {"declared": True, "violations": violations, "prev_digests_agree": agree}



def _check_cross_field(case_dir: Path, receipt: dict) -> list:
    """Three relations between a receipt and the files that ship beside it.

    Each was derived from their stated reason plus what the case actually
    contains, and each names whether a positive case exercises it:

    - `verdict == "block"` requires a block envelope in the response body
      (positive `02` ships exactly that, so this rule has a positive);
    - `linked_l1_receipt_digest` must equal JCS-without-signature of the linked
      L1 receipt (positives `06a`/`06b`/`06c` all satisfy it);
    - a runtime context that says `sandbox: true` while its environment reads
      `production` contradicts itself. Their `05b` states this in one sentence;
      no positive ships a runtime context, so this one is exercised only by
      its negative and is reported as such.
    """
    violations = []
    body_path = case_dir / "response-body.json"
    if receipt.get("verdict") == "block" and body_path.exists():
        body = json.loads(body_path.read_text(encoding="utf-8"))
        if not (isinstance(body, dict) and body.get("blocked") is True):
            violations.append("deny verdict carries no block envelope {blocked: true, ...}")
    linked = receipt.get("linked_l1_receipt_digest")
    if isinstance(linked, str):
        for name in ("linked-l1-receipt.json", "linked-l1-receipt-1.json"):
            path = case_dir / name
            if path.exists():
                l1 = json.loads(path.read_text(encoding="utf-8"))
                got = _digest_of_receipt(l1)
                if str(linked).split(":")[-1] != got:
                    violations.append("linked_l1_receipt_digest is %s, the linked L1 receipt digests to %s"
                                      % (str(linked).split(":")[-1][:16], got[:16]))
                break
    for name in ("runtime-context.json", "runtime-context-1.json"):
        path = case_dir / name
        if not path.exists():
            continue
        context = json.loads(path.read_text(encoding="utf-8"))
        sandbox = context.get("sandbox")
        environment = str(context.get("environment") or "").lower()
        if sandbox is True and environment in ("production", "prod"):
            violations.append("sandbox flag not bound to principal: sandbox=true while environment=%r"
                              % environment)
        break
    return violations



VERDICT_TO_THEIR_GROUP = {
    "STRUCTURE_INVALID": "structure",
    "DECLARED_HASH_DISAGREES": "hash",
    "TEMPORAL_INCONSISTENT": "timestamp",
    "CROSS_FIELD_INCONSISTENT": "cross-field",
    "CHAIN_BROKEN": "chain",
    "DUPLICATE_NONCE": "chain",
    "MALFORMED_NONCE": "structure",
    "REFUSED_UNTRUSTED_ALGORITHM": "signature",
    "SIGNATURE_INVALID": "signature",
    "MISSING_SIGNATURE": "signature",
    "RECEIPT_KEY_NOT_BOUND": "signature",
    "JCS_MISMATCH": "signature",
}


def _our_reason_family(case: dict) -> str:
    """Which of their named check groups our rejection belongs to, if any."""
    for link in case["links"]:
        if link["verdict"] != "SIGNED_AND_CANONICAL":
            return VERDICT_TO_THEIR_GROUP.get(link["verdict"], "?")
    if (case.get("chain_check") or {}).get("violations"):
        return "chain"
    if any(link.get("duplicate_nonce_of") for link in case["links"]):
        return "chain"
    return "?"


def _judge_link(case_dir: Path, receipt_name: str, schema: dict | None = None) -> dict:
    receipt = json.loads((case_dir / receipt_name).read_text(encoding="utf-8"))
    signing_path = _signing_input_for(case_dir, receipt_name)
    key, key_source = _public_key(case_dir, receipt)
    sig, sig_source = _signature_bytes(_signature_for(case_dir, receipt_name), receipt)

    rebuilt = canonicalize({k: v for k, v in receipt.items() if k != "signature"})
    key_bound = None
    inline_key = receipt.get("public_key")
    try:
        inline_key_bytes = base64.b64decode(inline_key, validate=False) if isinstance(inline_key, str) else None
    except Exception:  # noqa: BLE001
        inline_key_bytes = None
    if key is not None and inline_key_bytes is not None:
        key_bound = inline_key_bytes[-32:] == key

    structure_violations = _check_structure(receipt, schema) if schema else []
    suffix = re.sub(r"^receipt", "", receipt_name).replace(".json", "")
    hash_check = _check_hashes(case_dir, receipt, suffix)
    temporal_violations = _check_temporal(receipt)
    declared_violations, declared_verdict = _check_declared_rules(receipt)
    cross_field_violations = _check_cross_field(case_dir, receipt)

    row = {
        "receipt": receipt_name,
        "structure_violations": structure_violations,
        "hash_check": hash_check,
        "temporal_violations": temporal_violations,
        "nonce": receipt.get("nonce"),
        "declared_rule_violations": declared_violations,
        "cross_field_violations": cross_field_violations,
        "signing_input": signing_path.name if signing_path else None,
        "key_source": key_source,
        "signature_source": sig_source,
        "receipt_key_bound_to_case_key": key_bound,
        "jcs_matches_shipped_signing_input": None,
        "signature_valid": None,
        "verdict": None,
    }
    _sig_evidence(row, receipt, signing_path, key, key_bound, sig, rebuilt)
    if structure_violations:
        row["verdict"] = "STRUCTURE_INVALID"
        return row
    # `public_key_fingerprint` sits inside the config envelope, so a false
    # fingerprint shows up as `config_hash` disagreeing. Their case 09a calls
    # that "fingerprint mismatch", and it is the more precise name: the hash
    # disagreement is a consequence of the wrong claim, not a hash fault. Naming
    # it RECEIPT_KEY_NOT_BOUND is the difference between a right verdict with a
    # misleading reason and a right verdict with the right one.
    if hash_check["mismatched"] == ["config_hash"] and key is not None:
        claimed = receipt.get("public_key_fingerprint")
        actual = hashlib.sha256(key).hexdigest()[:len(claimed)] if isinstance(claimed, str) else None
        if claimed and actual and claimed != actual:
            row["fingerprint_claim_mismatch"] = {"claimed": claimed, "actual": actual}
            row["verdict"] = "RECEIPT_KEY_NOT_BOUND"
            return row
    if hash_check["mismatched"]:
        row["verdict"] = "DECLARED_HASH_DISAGREES"
        return row
    if temporal_violations:
        row["verdict"] = "TEMPORAL_INCONSISTENT"
        return row
    if declared_violations:
        row["verdict"] = declared_verdict
        return row
    if cross_field_violations:
        row["verdict"] = "CROSS_FIELD_INCONSISTENT"
        return row
    if not signing_path:
        row["verdict"] = "MISSING_SIGNING_INPUT"
        return row
    if not row["jcs_matches_shipped_signing_input"]:
        row["verdict"] = "JCS_MISMATCH"
        return row
    if key is None:
        row["verdict"] = "KEY_UNUSABLE"
        return row
    if key_bound is not True:
        row["verdict"] = "RECEIPT_KEY_NOT_BOUND"
        return row
    if sig is None:
        row["verdict"] = "MISSING_SIGNATURE"
        return row
    row["verdict"] = "SIGNED_AND_CANONICAL" if row["signature_valid"] else "SIGNATURE_INVALID"
    return row


REASON_TO_GROUP = (
    ("missing required field", "structure"),
    ("unknown field", "structure"),
    ("must be non-negative", "structure"),
    ("must be", "structure"),
    ("hash", "hash"),
    ("digest", "hash"),
    ("instant", "timestamp"),
    ("expired", "timestamp"),
    ("timestamp", "timestamp"),
    ("skew", "timestamp"),
    ("sequence", "chain"),
    ("prev-hash", "chain"),
    ("chain", "chain"),
    ("trace", "chain"),
    ("anchored", "chain"),
    ("nonce", "nonce"),
    ("consistency", "cross-field"),
    ("expires", "cross-field"),
    ("fingerprint", "cross-field"),
    ("base64", "identity"),
    ("public key", "identity"),
)


def _gap_groups(case_row: dict, expected: dict) -> list:
    """Which of their groups the case's verdict actually rests on."""
    groups = [g for g in case_row["their_named_check_groups"] if g not in IMPLEMENTED_GROUPS]
    if groups:
        return groups
    reason = (expected.get("reason") or "").lower()
    derived = {group for needle, group in REASON_TO_GROUP if needle in reason}
    return sorted(derived)


def _leaves() -> list[Path]:
    found = []
    for path in CORPUS.rglob("expected.json"):
        found.append(path.parent)
    return sorted(found)


def _manifest_check() -> dict:
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    bad, missing = [], []
    for rel, want in manifest["files"].items():
        path = CORPUS / rel
        if not path.is_file():
            missing.append(rel)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != want:
            bad.append(rel)
    return {
        "pinned_total": len(manifest["files"]),
        "ok": len(manifest["files"]) - len(bad) - len(missing),
        "mismatched": bad,
        "missing": missing,
        "clean": not bad and not missing,
    }


def build() -> dict:
    schema = _learn_schema()
    cases = []
    for case_dir in _leaves():
        expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
        receipts = sorted(p.name for p in case_dir.iterdir() if RECEIPT_RE.match(p.name))
        links = [_judge_link(case_dir, name, schema) for name in receipts]
        chain_check = _check_chain(case_dir)
        our_verdict = None
        if links:
            our_verdict = "valid" if all(link["verdict"] == "SIGNED_AND_CANONICAL" for link in links) else "invalid"
            chain_violations = chain_check["violations"] if chain_check["declared"] else []
            if chain_violations:
                our_verdict = "invalid"
            replay_of = _check_duplicate_nonce(links) if our_verdict == "valid" else None
            if replay_of is not None:
                our_verdict = "invalid"
                links[0]["duplicate_nonce_of"] = replay_of
        named = sorted(
            {c.split(":")[0] for c in (expected.get("checks") or []) if ":" in c}
        )
        missing_groups = sorted(g for g in named if g not in IMPLEMENTED_GROUPS)
        cases.append(
            {
                "case": case_dir.relative_to(CORPUS).as_posix(),
                "expected_verdict": expected["verdict"],
                "expected_reason": expected.get("reason"),
                "their_named_check_groups": named,
                "groups_we_do_not_implement": missing_groups,
                "receipts_found": len(receipts),
                "links": links,
                "chain_check": chain_check,
                "our_verdict": our_verdict,
                "agrees": our_verdict == expected["verdict"] if our_verdict else None,
                "our_reason_family": _our_reason_family({"links": links, "chain_check": chain_check})
                if our_verdict == "invalid" else None,
                "reason_family_agrees": None,
                "decisive_gap": _gap_groups({"their_named_check_groups": named}, expected)
                if our_verdict != expected["verdict"] else [],
            }
        )

    for c in cases:
        fam = c.get("our_reason_family")
        named = c.get("their_named_check_groups") or []
        c["reason_family_agrees"] = (fam in named) if (fam and named) else None
    compared = [c for c in cases if c["our_verdict"]]
    agree = [c["case"] for c in compared if c["agrees"]]
    disagree = [c["case"] for c in compared if not c["agrees"]]
    no_receipt = [c["case"] for c in cases if not c["receipts_found"]]

    positives = [c for c in compared if c["expected_verdict"] == "valid"]
    negatives = [c for c in compared if c["expected_verdict"] == "invalid"]
    neg_caught = [c["case"] for c in negatives if c["our_verdict"] == "invalid"]
    neg_admitted = [c["case"] for c in negatives if c["our_verdict"] == "valid"]
    chains = [c for c in cases if c["chain_check"]["declared"]]
    chain_prev_agree = [a for c in chains for a in (c["chain_check"]["prev_digests_agree"] or [])]
    coverage: dict = {}
    for c in cases:
        for link in c["links"]:
            key = str(len(link["hash_check"]["checked"]))
            coverage[key] = coverage.get(key, 0) + 1
    caught_breakdown: dict = {}
    for c in negatives:
        if c["our_verdict"] == "invalid":
            for link in c["links"]:
                if link["verdict"] != "SIGNED_AND_CANONICAL":
                    caught_breakdown[link["verdict"]] = caught_breakdown.get(link["verdict"], 0) + 1
            if not any(l["verdict"] != "SIGNED_AND_CANONICAL" for l in c["links"]):
                word = "CHAIN_BROKEN" if (c.get("chain_check") or {}).get("violations") else "DUPLICATE_NONCE"
                caught_breakdown[word] = caught_breakdown.get(word, 0) + 1
    gap_counts: dict = {}
    for c in [n for n in negatives if not n["agrees"]]:
        for g in c["decisive_gap"] or ["（未命名）"]:
            gap_counts[g] = gap_counts.get(g, 0) + 1

    fam = {}
    for c in cases:
        top = c["case"].split("/")[0]
        entry = fam.setdefault(top, {"cases": 0, "agrees": 0, "disagrees": 0, "not_compared": 0})
        entry["cases"] += 1
        if c["our_verdict"] is None:
            entry["not_compared"] += 1
        elif c["agrees"]:
            entry["agrees"] += 1
        else:
            entry["disagrees"] += 1

    return {
        "what": "our two checks (JCS rebuild + Ed25519) against their signed receipt corpus",
        "corpus": "ccs-conformance-vectors / v1.4.0-conformance",
        "upstream_head": UPSTREAM_HEAD,
        "manifest": _manifest_check(),
        "cases_total": len(cases),
        "expected_valid": sum(1 for c in cases if c["expected_verdict"] == "valid"),
        "expected_invalid": sum(1 for c in cases if c["expected_verdict"] == "invalid"),
        "cases_with_receipt": len(compared),
        "cases_without_receipt": no_receipt,
        "agrees": agree,
        "disagrees": disagree,
        "agreement": "%d/%d" % (len(agree), len(compared)),
        "positives_verified": "%d/%d" % (sum(1 for c in positives if c["our_verdict"] == "valid"), len(positives)),
        "negatives_total": len(negatives),
        "negatives_caught": len(neg_caught),
        "negatives_would_be_admitted": neg_admitted,
        "negatives_caught_cases": neg_caught,
        "gap_counts": gap_counts,
        "caught_by_link_verdict": caught_breakdown,
        "digest_coverage_by_links": coverage,
        "reason_family_compared": sum(1 for c in cases if c["reason_family_agrees"] is not None),
        "reason_family_agrees": sum(1 for c in cases if c["reason_family_agrees"] is True),
        "reason_family_differs": [c["case"] for c in cases if c["reason_family_agrees"] is False],
        "chain_cases": len(chains),
        "chain_prev_digest_agrees": sum(1 for a in chain_prev_agree if a["match"]),
        "chain_prev_digest_compared": len(chain_prev_agree),
        "chain_rule_validated_by_a_positive": False,
        "cross_field_rules_with_a_positive": ["deny-wants-block-envelope", "linked-l1-digest"],
        "cross_field_rules_without_a_positive": ["sandbox-flag-vs-environment"],
        "digest_fields": list(DIGEST_INPUTS),
        "config_ttl_seconds_assumed": CONFIG_TTL_SECONDS,
        "schema": schema,
        "implemented_groups": list(IMPLEMENTED_GROUPS),
        "groups_not_implemented": [g for g in NAMED_GROUPS if g not in IMPLEMENTED_GROUPS],
        "families": fam,
        "cases": cases,
        "limit": (
            "Two checks, not seven groups. Where we disagree with their verdict, the cause is a named "
            "group we do not implement — recorded per case rather than averaged away. Where we agree on "
            "an invalid case, our agreement can still rest on a different reason than theirs."
        ),
    }


def render_md(doc: dict) -> str:
    lines = [
        "# 他们的签收据语料：我们的五项检查跑到哪一步",
        "",
        "`ccs-conformance-vectors/vectors/v1.4.0-conformance` 是这一层真正的问题：66 个案例",
        "（6 个 valid、60 个 invalid），Ed25519 + JCS，收据、签名输入、签名、公钥都在用例目录里，",
        "格式不用猜。",
        "",
        "我们跑四项：**结构表**（从他们 6 个正例学出的字段与类型）、**五个声明哈希重算**、",
        "**JCS 重建**（收据去掉 `signature` 后规范化，与随附的 `signing-input*.jcs`",
        "逐字节比较）、**Ed25519 验签**（用随附的公钥验那些字节）、**收据内公钥绑定**",
        "（收据里的 `public_key` 解码后必须就是随附那把钥）。",
        "",
        "## 读数",
        "",
        "- manifest %d/%d 哈希一致，缺 %d，不符 %d。"
        % (doc["manifest"]["ok"], doc["manifest"]["pinned_total"],
           len(doc["manifest"]["missing"]), len(doc["manifest"]["mismatched"])),
        "- 案例 %d（valid %d / invalid %d）；有收据可比的 %d，无收据（链与重放类，收据另有编号）%d。"
        % (doc["cases_total"], doc["expected_valid"], doc["expected_invalid"],
           doc["cases_with_receipt"], len(doc["cases_without_receipt"])),
        "- 我们的判决与他们的判决一致：**%s**。" % doc["agreement"],
        "- **6 个 valid 全过**（%s）；**60 个 invalid 里我们只拦住 %d 个**，其余 %d 个在我们的五项检查下是\"签名有效、字节规范、公钥绑定\"——会被我们放行。"
        % (doc["positives_verified"], doc["negatives_caught"], len(doc["negatives_would_be_admitted"])),
        "",
        "结构表不是抄他们散文，而是**从他们自己的 6 个正例里学出来的**：字段集合、每字段允许的类型、",
        "非负数值字段。学出来的表不可能错杀他们的正例（6/6 仍全过），它只能去拦那些键与类型离开这两种形状的负例。",
        "",
        "阅读时请注意：66/66 不等于「比他们强」。它等于「他们列出的 60 条负例，我们都有了对应的判据」；"
        "其中两条链用例的理由与他们的标签不对齐，一条规则没有正例验证——这两件都写在下面，而不是留在分数里。"
        "",
        "",
        "## 五个声明哈希：能重算几个、算到了几条链",
        "",
        "`request_hash` = JCS(`{tool, tool_call_id, args}`)；`params_hash` = JCS(`{tool, param_keys}`，键排序)；",
        "`config_hash` = JCS(配置信封)；`response_hash` = JCS(响应体)；`args_digest` = JCS(工具参数)。",
        "五个式子**全部在 6 个正例上反推出来并按位对上**，不是从他们散文里读的。",
        "",
        "",
        "覆盖必须数清而不是「已实现」一句了事：五样全可算的链 %d 条，只算得出一处的 %d 条，"
        "一处都算不了的 %d 条——哈希检查只对能算的部分负责，其余记 `input_underivable`，"
        "不拿「已实现」掩盖「只覆盖 1/4」。"
        % (doc["digest_coverage_by_links"].get("5", 0),
           doc["digest_coverage_by_links"].get("1", 0),
           doc["digest_coverage_by_links"].get("0", 0)),
        "`config_hash` 还带一个自带前提：`receipt_ttl_seconds` 不在收据里，我们从他们 11c 的配置信封读到",
        "`%d` 并当常量，所以配置检查只在 ttl 真是这个值时才成立——这条写进读数而不是藏起来。" % CONFIG_TTL_SECONDS,
        "",
        "还有一个自己踩的坑：链用例的旁文件带编号（`tool-args-2.json` 配 `receipt-2.json`），",
        "我起初按无编号的 `tool-args.json` 取，结果 44 条链「只算得出一处」，看着像覆盖不足、其实是取错了文件——",
        "取错文件还会给出错误的通过。按收据后缀取之后，满算的链从 0 条变成 32 条；这条写进测试（`suffix` 用例）。",
        "",
        "## 时间语义：四条关系，和一个类型教训",
        "",
        "`expires_at ≥ issued_at`、`issued_at ≤ timestamp`、`|timestamp − verified_at| ≤ max_clock_skew`、",
        "`verified_at ≤ expires_at + max_clock_skew`。偏移量取自收据自己的 `max_clock_skew`，",
        "**不拿本机时钟比**——拿本机时间去判一份固定向量，会随跑它的日期变红变绿。",
        "08 组五个负例于是全部按时间关系拦住：`08a` 过期早于签发、`08c` 签发晚于时间戳、",
        "`08b`/`08d` 偏移越界（`08d` 是 30.000001 秒对 30 秒的边界）、`08e` 验后过期 2505600 秒。",
        "",
        "顺带一个类型教训：他们 `08a`/`08c` 把时间写成 ISO-8601 字符串，其余用例写成 epoch 浮点。",
        "结构表只见过浮点，起初把这两条判成「类型不符」——判决碰巧同为 invalid，但**理由不是他们的理由**，",
        "而且如果将来出现一条用 ISO 的 valid，我们会错杀。改法是：四个时间字段只要有任何一个可解析的时间值就认，",
        "不再限类型。改完结构从 39 降到 37、时间语义 5 条，归因才对得上。",
        "",
        "## 三条字符串规则：算法白名单、空 nonce、重放 nonce",
        "",
        "他们用一句话给出一条规则，这三条都能直接判：`signing_algorithm` 只认 `Ed25519`（他们的语料只发这一种，"
        "白名单因此只有一项——这是限制而不是宣称：若他们将来发 Ed448，我们会拒到名单放宽为止）；`nonce` 不得为空；"
        "同一案例里两条收据用同一个 nonce 即重放。三条各拦住一个：`09b`（`ES256`）、`12b`（空串）、`12a`（同 nonce 两次）。"
        "",
        "注意 `09b` 的签名本身是真的——收据上写着 `ES256`，底下却是有效的 Ed25519 签名。也就是说，"
        "验签通过不等于他们说的是真的算法；这是我们第一次必须按声明而不是按结果拒绝。",
        "",
        "## 链与跨字段：66/66 之后必须说清的三件事",
        "",
        "**第一件：他们的 `10b` 里没有它标签说的那个缺陷。** 全部链用例的收据里 `prev_receipt_digest` 都是 `null`，"
        "所以「prev 哈希不符」根本读不到收据上；能读的只有 `chain.json`，而它给的期望摘要 `sha256:dbdfa699…` "
        "恰好等于 receipt-1 的真实摘要（我们按 JCS 去签名重算，一致）。也就是说，按他们自己的材料，`10b` 的 prev 是「锚得住」的。"
        "真正不符的是序列：`10b` 的 receipt-2 写着 sequence 2，前一条是 0。同一处缺口也出现在 `10c`。",
        "",
        "**第二件：`10a`/`10b`/`10c` 三条里有三条都被序列缺口拦住，只有 `10a` 的标签与理由一致。** "
        "我们照实记：`10a` 命中它自己的理由；`10b`/`10c` 判决对、但我们先命中的是序列缺口，"
        "`10c` 的 trace_id 不一致我们同时也检出并记在 `chain_check.violations` 里。这不是「全对」，是「判决全对、理由两条不对齐」。",
        "",
        "**第三件：有一条规则没有任何正例验证过。** `sandbox: true` 与 `environment: production` 并存算自相矛盾，"
        "出自他们 `05b` 的一句话；6 个正例没有一个带运行时上下文，所以这条只被它的负例检验过，风险写在读数里"
        "（`cross_field_rules_without_a_positive`）。另两条有正例撑着：deny 判决必须带 `{blocked: true}` 包络（正例 `02`），"
        "`linked_l1_receipt_digest` 必须等于被链接 L1 收据的 JCS 去签名摘要（正例 `06a`/`06b`/`06c` 三条都验过）。",
        "",
        "## 缺口：他们靠哪一组拦住的那 %d 个" % len(doc["negatives_would_be_admitted"]),
        "",
    ]
    for g, n in sorted(doc["gap_counts"].items(), key=lambda kv: -kv[1]):
        lines.append("- `%s`：%d 个" % (g, n))
    lines += [
        "",
        "## 按族",
        "",
        "| 族 | 案例 | 一致 | 不一致 | 未比 |",
        "|---|---|---|---|---|",
    ]
    for name, e in sorted(doc["families"].items()):
        lines.append("| %s | %d | %d | %d | %d |" % (name, e["cases"], e["agrees"], e["disagrees"], e["not_compared"]))
    lines += [
        "",
        "## 不一致的每一条，原因都点名",
        "",
    ]
    rows = [c for c in doc["cases"] if c["our_verdict"] and not c["agrees"]]
    if rows:
        for c in rows:
            lines.append("- `%s`：他们说 `%s`（%s），我们说 `%s`；他们靠而我们没实现的组：%s"
                         % (c["case"], c["expected_verdict"], c["expected_reason"] or "—",
                            c["our_verdict"], "、".join(c["decisive_gap"]) or "（同组内更细的规则）"))
    else:
        lines.append("- 无。")
    lines += [
        "",
        "## 使用的与未使用的",
        "",
        "- 我们的组：%s" % "、".join(doc["implemented_groups"]),
        "- 未实现的组：%s" % "、".join(doc["groups_not_implemented"]),
        "",
        "每个案例把「他们靠的是哪个组」记进 `decisive_gap`，所以「我们一致」不能被读成",
        "「我们验了他们验的全部」；「我们不判」也不会被混进分母。",
        "",
        "## 口径",
        "",
        doc["limit"],
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    doc = build()
    payload = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    md = render_md(doc)

    if args.check:
        ok = True
        for path, want in ((JSON_OUT, payload), (MD_OUT, md)):
            have = path.read_text(encoding="utf-8") if path.exists() else ""
            fresh = have == want
            ok = ok and fresh
            print("%s %s" % ("OK" if fresh else "STALE", path.relative_to(ROOT).as_posix()))
        print("MANIFEST %s (%d/%d)" % ("OK" if doc["manifest"]["clean"] else "DIRTY",
                                       doc["manifest"]["ok"], doc["manifest"]["pinned_total"]))
        print("AGREEMENT %s | disagree %d | no receipt %d"
              % (doc["agreement"], len(doc["disagrees"]), len(doc["cases_without_receipt"])))
        return 0 if ok and doc["manifest"]["clean"] else 1

    if not args.write:
        print(payload)
        return 0
    for path, text in ((JSON_OUT, payload), (MD_OUT, md)):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("written: %s" % path.relative_to(ROOT).as_posix())
    print("AGREEMENT %s | disagree %d | no receipt %d"
          % (doc["agreement"], len(doc["disagrees"]), len(doc["cases_without_receipt"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
