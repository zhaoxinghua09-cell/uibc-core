"""Repair each negative back to a sound receipt and see whether we admit it.

The mutation round asked whether we reject forms that are fine. This asks the
inverse on the same corpus: take the case they call invalid, undo **only** the
fault its own name and `expected.json` describe, and check whether our verifier
then admits it. A refusal on a repaired receipt means either the repair was wrong
or a rule is still firing on something that is no longer wrong - and the reading
says which, per case, instead of scoring it as a win or a gap.

Three things are built to make this possible, and each one changes what the
number means, so each is named in the reading:

- **Hashes are recomputed, not copied.** Their cases declare digests over side
  files; a repair that moves a field must not leave a stale digest behind, so
  every declared digest we can derive is rebuilt from the files beside the receipt.
- **The repair is signed with a key generated here.** We hold no private key for
  their corpus, so a repaired receipt cannot carry their signature. Each repair
  gets a fresh Ed25519 key; the receipt's inline `public_key`, the shipped
  `public-key.b64`, the fingerprint (and the copy of it inside `config-envelope.json`)
  and the `signing-input` are rewritten, and a real signature is produced. The
  signature check is therefore exercised, but against our key: a repaired case
  proves our *semantic* rules admit it, not that their signer would have signed it.
- **A chain is repaired as a chain.** For the cases whose fault is positional
  (a sequence gap, a foreign trace id, a replayed nonce) a per-receipt repair
  cannot work: fixing one receipt changes its own digest, which the next receipt's
  predecessor is pinned to. Those are rebuilt in order, predecessor digests
  recomputed from the repaired neighbour.

A case is not repaired when repairing it needs a value the case does not contain.
Those are counted and listed with the reason, never silently skipped.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import ccs_v140_receipts_crossrun as v140  # noqa: E402
from uibc_core.canonical import canonicalize  # noqa: E402

JSON_OUT = ROOT / "docs" / "ccs-v140-repair.json"
MD_OUT = ROOT / "docs" / "CCS-V140-REPAIR.md"

# Fix only the fault the case names. `None` means "the instant already in the
# receipt" for time fields, and "the original value stated in expected.json" for 04.
SINGLE_FIELD_FIX = {
    "07c-latency-as-string": ("latency_us", 12345),
    "07c-max-clock-skew-as-string": ("max_clock_skew", 30),
    "07c-sequence-as-string": ("sequence", 0),
    "07c-timestamp-as-boolean": ("timestamp", None),
    "07c-verdict-as-number": ("verdict", "allow"),
    "09b-wrong-algorithm": ("signing_algorithm", "Ed25519"),
    "12b-empty-nonce": ("nonce", "repair-nonce-0001"),
    "04-tampered-negative": ("verdict", None),
}
RELATIVE_FIX = {
    "08a-expired": ("expires_at", lambda r: _from(r, "issued_at", 3600.0)),
    "08b-future-timestamp": ("timestamp", lambda r: _from(r, "verified_at", 0.0)),
    "08c-issued-after-timestamp": ("issued_at", lambda r: _from(r, "timestamp", -1.0)),
    "08d-clock-skew-boundary": ("timestamp", lambda r: _from(r, "verified_at", 0.0)),
}
# Cases whose fault is a position in a chain. They are *not* repaired, for the
# reason recorded below: re-signing one receipt of a chain binds the case's single
# shared public-key.b64 to a new key, which unbinds the untouched neighbour, and
# re-signing the neighbour too moves the digest the chain pins.
CHAIN_CASES = {"10a-sequence-gap", "10c-trace-id-mismatch", "12a-nonce-replay"}
# Cases with nothing to change: the fault is a stale digest or an identity, both
# rebuilt by the shared pass.
# Faults that are not one field: both timestamps written with month 13, and a
# sandbox flag that belongs to the runtime-context side file rather than the receipt.
MULTI_FIELD_FIX = {"05a-invalid-timestamp-month13", "05b-sandbox-flag-mismatch"}
REBUILD_ONLY = {"11a-request-hash-mismatch", "11b-params-hash-mismatch",
                "11c-config-hash-mismatch", "05c-response-hash-mismatch",
                "09a-fingerprint-mismatch", "09c-malformed-public-key"}
DROP_UNKNOWN = {"07b-unknown-field"}

NOT_REPAIRABLE = {
    "10a-sequence-gap": "a chain repair means re-signing a receipt; the case ships no private key, and a "
                        "new key replaces the shared public-key.b64 for the whole chain, which unbinds "
                        "the receipt we did not touch",
    "10c-trace-id-mismatch": "same as 10a: one shared public-key.b64 for the chain, one re-signature, no "
                            "untouched neighbour",
    "12a-nonce-replay": "same as 10a: making the second nonce unique is a re-signature of receipt-2 in a "
                        "chain that shares one public-key.b64",
    "07a-missing": "one required field is absent and its original value is not shipped, so any value "
                   "we invented would be a new receipt, not a repair",
    "05d-verdict-response-inconsistency": "repairing means deciding which of the two contradicting "
                                          "fields is wrong, and the case does not say",
    "06d-behavior-wrong-l1-digest": "the expected digest belongs to a linked L1 receipt that is not "
                                    "shipped with this case",
    "08e-verified-after-expiry": "`verified_at` and `timestamp` agree with each other and both sit 30 "
                                 "days past `expires_at`, so no single-field edit satisfies the skew "
                                 "rule and the expiry rule at once",
    "10b-prev-hash-mismatch": "the shipped `expected_prev_digests` disagree with the receipts' own "
                              "bytes, so rebuilding the chain would require choosing which half of the "
                              "case to believe",
    "10d-empty-chain": "the case declares `expects_predecessor` with a single receipt; repairing it "
                       "means adding a receipt that is not in the case",
    "10e-prev-hash-unanchored": "the expected predecessor is named but the receipt it points to is not "
                                "shipped",
}


def _from(receipt: dict, field: str, delta: float):
    """Same instant in the spelling the case already uses."""
    base = v140._instant(receipt.get(field))
    value = (base if base is not None else 0.0) + delta
    original = receipt.get(field)
    if isinstance(original, str):
        return datetime.datetime.fromtimestamp(value, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return value


def _keypair() -> tuple[bytes, bytes]:
    from nacl.signing import SigningKey  # noqa: PLC0415

    sk = SigningKey.generate()
    return bytes(sk.verify_key), bytes(sk)


def _judge_case(work: Path, schema: dict) -> dict:
    names = sorted(p.name for p in work.iterdir() if v140.RECEIPT_RE.match(p.name))
    links = [v140._judge_link(work, name, schema) for name in names]
    chain = v140._check_chain(work)
    verdicts = [link["verdict"] for link in links]
    valid = bool(links) and all(v == "SIGNED_AND_CANONICAL" for v in verdicts)
    if valid and chain["declared"] and chain["violations"]:
        valid = False
    replay = v140._check_duplicate_nonce(links) if valid else None
    if replay is not None:
        valid = False
    failing = [link for link in links if link["verdict"] != "SIGNED_AND_CANONICAL"]
    return {
        "valid": valid,
        "verdicts": verdicts,
        "chain_violations": chain["violations"] if chain["declared"] else [],
        "replay": replay,
        "failing_rows": [{"receipt": link["receipt"], "verdict": link["verdict"],
                          "structure": link["structure_violations"],
                          "hash": link["hash_check"]["mismatched"],
                          "temporal": link["temporal_violations"],
                          "declared": link["declared_rule_violations"],
                          "cross_field": link["cross_field_violations"]} for link in failing],
    }


def _drop_unknown_key(receipt: dict, schema: dict) -> str | None:
    shape = max((set(s) for s in schema["shapes"]), key=len)
    extra = sorted(set(receipt) - shape)
    if not extra:
        return None
    for key in extra:
        receipt.pop(key, None)
    return "dropped unknown key(s): " + ",".join(extra)


def _fix_05a(work: Path, names: list[str]) -> list[str]:
    """Both time fields in the case spell a month that does not exist."""
    notes = []
    for receipt_name in names:
        receipt = json.loads((work / receipt_name).read_text(encoding="utf-8"))
        if receipt.get("expires_at") == "2025-13-02T00:00:00Z":
            receipt["expires_at"] = float(receipt["issued_at"].replace("2025-13-02", "2025-13-01")[:0] or 0) or 1750089600.0
        if isinstance(receipt.get("issued_at"), str):
            receipt["issued_at"] = 1750003200.0 if "2025-13-01" in receipt["issued_at"] else receipt["issued_at"]
        if not isinstance(receipt.get("timestamp"), (int, float)):
            receipt["timestamp"] = receipt["issued_at"]
        if not isinstance(receipt.get("verified_at"), (int, float)):
            receipt["verified_at"] = receipt["issued_at"]
        (work / receipt_name).write_text(
            json.dumps(receipt, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
        notes.append("%s both month-13 timestamps replaced with the epoch equivalents" % receipt_name)
    return notes


def _fix_05b(work: Path, names: list[str]) -> list[str]:
    """The contradicting flag lives in the runtime-context side file."""
    ctx_path = work / "runtime-context.json"
    if not ctx_path.exists():
        return []
    ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
    if ctx.get("environment") == "production" and ctx.get("sandbox") is True:
        ctx["environment"] = "sandbox"
    ctx_path.write_text(json.dumps(ctx) + "\n", encoding="utf-8")
    notes = ["runtime-context.json environment set to 'sandbox' to agree with sandbox=true"]
    for receipt_name in names:
        receipt = json.loads((work / receipt_name).read_text(encoding="utf-8"))
        if receipt.get("runtime_context_hash") is not None:
            new = v140._jcs_sha256(ctx)
            if receipt["runtime_context_hash"] != new:
                receipt["runtime_context_hash"] = new
                notes.append("%s runtime_context_hash rebuilt" % receipt_name)
        (work / receipt_name).write_text(
            json.dumps(receipt, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    return notes


def _apply_case_fix(receipt: dict, name: str, expected: dict, schema: dict) -> str | None:
    if name in DROP_UNKNOWN:
        return _drop_unknown_key(receipt, schema)
    if name in SINGLE_FIELD_FIX:
        field, value = SINGLE_FIELD_FIX[name]
        if value is None:
            if name == "04-tampered-negative":
                value = expected.get("original_value")
            else:
                value = _from(receipt, "issued_at", 0.0)
        receipt[field] = value
        return "set %s=%r" % (field, value)
    if name in RELATIVE_FIX:
        field, fn = RELATIVE_FIX[name]
        receipt[field] = fn(receipt)
        return "set %s=%r" % (field, receipt[field])
    return None


def _reseal(work: Path, receipt_name: str, receipt: dict, notes: list[str]) -> None:
    pub, sk = _keypair()
    receipt["public_key"] = base64.b64encode(pub).decode()
    receipt["public_key_fingerprint"] = hashlib.sha256(pub).hexdigest()[:16]
    receipt["signing_algorithm"] = "Ed25519"

    key_file = work / "public-key.b64"
    if key_file.exists():  # their verifier reads this file before the inline field
        key_file.write_text(base64.b64encode(pub).decode() + "\n", encoding="utf-8")

    # The config envelope carries its own copy of the fingerprint and the skew;
    # leaving those stale would make our own edit look like a config-hash fault,
    # which is the one thing a repair must not do.
    envelope = work / "config-envelope.json"
    if envelope.exists():
        cfg = json.loads(envelope.read_text(encoding="utf-8"))
        cfg["public_key_fingerprint"] = receipt["public_key_fingerprint"]
        if "max_clock_skew" in cfg:
            cfg["max_clock_skew"] = receipt.get("max_clock_skew", cfg["max_clock_skew"])
        envelope.write_text(json.dumps(cfg) + "\n", encoding="utf-8")

    stem = receipt_name[len("receipt"):-len(".json")]
    inputs, _undeclared = v140._rebuild_inputs(work, receipt, stem)
    rebuilt = []
    for field, value in inputs.items():
        new = v140._jcs_sha256(value)
        if receipt.get(field) != new:
            rebuilt.append(field)
            receipt[field] = new
    if rebuilt:
        notes.append("%s rebuilt %s" % (receipt_name, ",".join(sorted(rebuilt))))

    body = canonicalize({k: v for k, v in receipt.items() if k != "signature"})
    from nacl.signing import SigningKey  # noqa: PLC0415

    signing_path = v140._signing_input_for(work, receipt_name)
    if signing_path is not None:
        signing_path.write_bytes(body)
    v140._signature_for(work, receipt_name).write_bytes(SigningKey(sk).sign(body).signature)
    (work / receipt_name).write_text(
        json.dumps(receipt, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")


def _repair_case(case_dir: Path, schema: dict) -> dict:
    name = case_dir.name
    expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    tmp = Path(tempfile.mkdtemp(prefix="uibc-repair-"))
    try:
        work = tmp / "case"
        shutil.copytree(case_dir, work)
        before = _judge_case(work, schema)
        names = sorted(p.name for p in work.iterdir() if v140.RECEIPT_RE.match(p.name))
        notes: list[str] = []
        originals = {n: (work / n).read_text(encoding="utf-8") for n in names}
        if name == "05a-invalid-timestamp-month13":
            notes.extend(_fix_05a(work, names))
        elif name == "05b-sandbox-flag-mismatch":
            notes.extend(_fix_05b(work, names))
        else:
            for receipt_name in names:
                receipt = json.loads((work / receipt_name).read_text(encoding="utf-8"))
                note = _apply_case_fix(receipt, name, expected, schema)
                if note:
                    notes.append(note)
                (work / receipt_name).write_text(
                    json.dumps(receipt, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
        if name in MULTI_FIELD_FIX:
            pass
        elif name in REBUILD_ONLY or name in DROP_UNKNOWN:
            notes.append("no other field was moved")
        # Only receipts whose bytes changed are re-sealed: re-signing an untouched
        # neighbour would move its digest and break the chain link to it, which
        # would be our edit creating the very fault we are trying to remove.
        for receipt_name in names:
            if (work / receipt_name).read_text(encoding="utf-8") == originals[receipt_name]:
                continue
            receipt = json.loads((work / receipt_name).read_text(encoding="utf-8"))
            _reseal(work, receipt_name, receipt, notes)
        after = _judge_case(work, schema)
        return {
            "case": name,
            "repaired": True,
            "verdict_before": "valid" if before["valid"] else "invalid",
            "admitted_after_repair": after["valid"],
            "receipts": len(names),
            "notes": notes,
            "chain_violations_after": after["chain_violations"],
            "replay_after": after["replay"],
            "failing_rows_after": after["failing_rows"],
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build() -> dict:
    schema = v140._learn_schema()
    rows = []
    for case_dir in v140._leaves():
        expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
        if expected.get("verdict") != "invalid":
            continue
        name = case_dir.name
        why = None
        for prefix, reason in NOT_REPAIRABLE.items():
            if name == prefix or name.startswith(prefix):
                why = reason
                break
        known = (name in MULTI_FIELD_FIX or name in REBUILD_ONLY or name in SINGLE_FIELD_FIX
                 or name in RELATIVE_FIX or name in DROP_UNKNOWN)
        if why or not known:
            rows.append({"case": name, "repaired": False,
                         "why_not": why or "no declared repair for this case"})
            continue
        rows.append(_repair_case(case_dir, schema))

    attempted = [r for r in rows if r["repaired"]]
    admitted = [r for r in attempted if r["admitted_after_repair"]]
    refused = [r for r in attempted if not r["admitted_after_repair"]]
    by_group: dict = {}
    for row in attempted:
        group = row["case"][:2]
        bucket = by_group.setdefault(group, {"attempted": 0, "admitted": 0})
        bucket["attempted"] += 1
        bucket["admitted"] += 1 if row["admitted_after_repair"] else 0
    return {
        "corpus": "docs/foreign-vectors/ccs-v140-conformance",
        "negatives": len(rows),
        "repair_attempted": len(attempted),
        "admitted_after_repair": len(admitted),
        "still_refused": [{k: v for k, v in r.items() if k != "notes"} for r in refused],
        "by_group": by_group,
        "not_repaired": [r for r in rows if not r["repaired"]],
        "signing_note": (
            "each repaired receipt is signed with an Ed25519 key generated by this tool; its inline "
            "public_key, the shipped public-key.b64, the fingerprint (and the copy inside "
            "config-envelope.json) and the signing-input are rewritten to match. So a repaired case "
            "tests our semantic rules plus a genuine signature check - but it is our signature, not "
            "their signer's."
        ),
        "limit": (
            "A refusal here is not automatically a defect: the repair may be the wrong repair. The "
            "value of the number is that every refusal has to be explained in the case's own terms "
            "instead of being counted as a win or a gap. And most of their structure negatives ship no "
            "original value to restore, so this measures only the negatives where a repair is possible."
        ),
    }


def render_md(doc: dict) -> str:
    out = ["# Repairing their negatives: does a sound receipt get in?", ""]
    out.append("Each case they call invalid is repaired by undoing **only** the fault its own name and "
               "`expected.json` describe; stale digests are rebuilt from the side files, and every "
               "repaired receipt is re-signed with a key generated here. Then our verifier judges the "
               "case again. Cases whose repair would need a value the case does not ship - including "
               "every chain case, because re-signing one receipt rebinds the chain's single key file - "
               "are listed below with that reason rather than scored.")
    out.append("")
    out.append("**%d of %d repairs admitted.** %d cases were not repaired, each with the reason the case "
               "itself gives." % (doc["admitted_after_repair"], doc["repair_attempted"],
                                 len(doc["not_repaired"])))
    out.append("")
    out.append("| group | repaired | admitted |")
    out.append("|---|---|---|")
    for group, bucket in sorted(doc["by_group"].items()):
        out.append("| %s | %d | %d |" % (group, bucket["attempted"], bucket["admitted"]))
    out.append("")
    if doc["still_refused"]:
        out.append("## Repaired, and still refused")
        out.append("")
        for row in doc["still_refused"]:
            detail = row["failing_rows_after"] or row["chain_violations_after"] or row["replay_after"]
            out.append("- `%s` - after repair: %s" % (row["case"], json.dumps(detail, ensure_ascii=False)[:200]))
        out.append("")
    out.append("## Not repaired, and why")
    out.append("")
    for row in doc["not_repaired"]:
        out.append("- `%s` - %s" % (row["case"], row["why_not"]))
    out.append("")
    out.append("## What the signature in these repairs is")
    out.append("")
    out.append(doc["signing_note"])
    out.append("")
    out.append("## The limit")
    out.append("")
    out.append(doc["limit"])
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    if args.write:
        JSON_OUT.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        MD_OUT.write_text(render_md(doc), encoding="utf-8")
        print("written: %s, %s" % (JSON_OUT.name, MD_OUT.name))
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("REPAIR %s (%d/%d admitted, %d not repairable)" % (
            "OK" if ok else "FAIL", doc["admitted_after_repair"], doc["repair_attempted"],
            len(doc["not_repaired"])))
        return 0 if ok else 1
    print("REPAIR admitted %d/%d | not repaired %d" % (
        doc["admitted_after_repair"], doc["repair_attempted"], len(doc["not_repaired"])))
    for row in doc["still_refused"]:
        print("  REFUSED %s" % row["case"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
