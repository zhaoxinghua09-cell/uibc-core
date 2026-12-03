"""Ask a question the agreement count cannot answer: do we reject what is fine?

The 66/66 line says every negative they listed is caught. It says nothing about
the inverse error. Sixty rules can each be right about the case they were written
from and still be wrong about the next input, and the corpus contains no input
outside those cases - their 6 `valid` receipts are the only material that is
*meant* to be admitted.

So this tool mutates those 6 positives and checks two things separately:

1. **Signature-neutral mutations must still be admitted.** Reordering keys,
   re-indenting the file, escaping non-ASCII, and writing an integral number as
   `1.0` instead of `1` all leave the JCS bytes identical, so the shipped
   signature still verifies. If we reject one of these, the rule that fired is a
   false positive - it is rejecting a form, not a fault. The tool proves the
   mutation really is neutral before counting it: it compares
   `canonicalize(original)` with `canonicalize(mutated)` and refuses to score a
   family where the bytes moved.

2. **Signature-affecting mutations must be rejected for the right reason.** An
   unknown top-level field must be caught by the field-set rule (that is the
   group their `extraField` negatives belong to), not by the signature; a bumped
   `latency_us` must be caught by the signature, not mislabelled as a hash
   disagreement. A rejection with the wrong reason is counted as a wrong answer
   even though the verdict is right.

What this cannot test, and the reading says so: we hold no private key, so
mutations that change signed content cannot be re-signed to check the *valid*
side. The false-positive question is therefore answered only for the families
where JCS bytes provably do not move. Everything else stays open and is named.

Run: python tools/ccs_v140_mutation.py [--write|--check]
"""

from __future__ import annotations

import argparse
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

JSON_OUT = ROOT / "docs" / "ccs-v140-mutation.json"
MD_OUT = ROOT / "docs" / "CCS-V140-MUTATION.md"


def _reverse_keys(value):
    if isinstance(value, dict):
        return {k: _reverse_keys(v) for k, v in reversed(list(value.items()))}
    if isinstance(value, list):
        return [_reverse_keys(v) for v in value]
    return value


def _ints_as_floats(value):
    if isinstance(value, dict):
        return {k: _ints_as_floats(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_ints_as_floats(v) for v in value]
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return float(value)
    return value


def _floats_as_ints(value):
    if isinstance(value, dict):
        return {k: _floats_as_ints(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_floats_as_ints(v) for v in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _set(value, key, new):
    if isinstance(value, dict):
        return {k: (new if k == key else _set(v, key, new)) for k, v in value.items()}
    if isinstance(value, list):
        return [_set(v, key, new) for v in value]
    return value


NEUTRAL_FAMILIES = (
    # (name, mutation, serialise kwargs)
    ("key_order_reversed", lambda r: _reverse_keys(r), {}),
    ("nested_keys_reversed", lambda r: _reverse_keys(r), {}),
    ("ints_written_as_floats", lambda r: _ints_as_floats(r), {}),
    ("floats_written_as_ints", lambda r: _floats_as_ints(r), {}),
    ("file_indented", lambda r: r, {"indent": 4}),
    ("non_ascii_escaped", lambda r: r, {"ensure_ascii": True}),
)

ATTRIBUTION_FAMILIES = (
    # (name, mutation, expected verdict, rewrite the shipped signing input?)
    #
    # The first body edit leaves their `.jcs` file untouched, so the receipt no
    # longer matches the bytes that were signed: `JCS_MISMATCH` is the honest
    # name for that and `SIGNATURE_INVALID` is not - the tool records what it
    # actually did rather than what would have been tidier to print.
    #
    # The second one rewrites the `.jcs` beside the receipt as well, which is what
    # an editor would leave behind. Now the rebuild agrees with the file and the
    # only thing left standing between the input and admission is the signature.
    # If that row were admitted, our JCS comparison would be doing the work and
    # the signature check would be decoration.
    ("unknown_top_level_field", lambda r: {**r, "audit_note": "added by a reader"},
     "STRUCTURE_INVALID", False),
    ("latency_bumped_signing_input_stale",
     lambda r: _set(r, "latency_us", r.get("latency_us", 0) + 1),
     "JCS_MISMATCH", False),
    ("latency_bumped_signing_input_rewritten",
     lambda r: _set(r, "latency_us", r.get("latency_us", 0) + 1),
     "SIGNATURE_INVALID", True),
)


def _positives() -> list:
    out = []
    for case_dir in v140._leaves():
        expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
        if expected.get("verdict") != "valid":
            continue
        for name in sorted(p.name for p in case_dir.iterdir() if v140.RECEIPT_RE.match(p.name)):
            out.append((case_dir, name))
    return out


def _run(case_dir: Path, receipt_name: str, original: dict, mutated: dict,
         dump: dict, schema: dict, rewrite_signing_input: bool = False) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="uibc-mut-"))
    try:
        work = tmp / "case"
        shutil.copytree(case_dir, work)
        (work / receipt_name).write_text(
            json.dumps(mutated, **{**{"separators": (",", ":")}, **dump}) + "\n",
            encoding="utf-8",
        )
        if rewrite_signing_input:
            signing = v140._signing_input_for(work, receipt_name)
            if signing is not None:
                signed = {k: v for k, v in mutated.items() if k != "signature"}
                signing.write_bytes(canonicalize(signed))
        row = v140._judge_link(work, receipt_name, schema)
        jcs_same = canonicalize(original) == canonicalize(mutated)
        return {
            "verdict": row["verdict"],
            "jcs_unchanged": jcs_same,
            "structure_violations": row["structure_violations"],
            "hash_mismatched": row["hash_check"]["mismatched"],
            "temporal_violations": row["temporal_violations"],
            "declared_rule_violations": row["declared_rule_violations"],
            "cross_field_violations": row["cross_field_violations"],
            "signature_valid": row["signature_valid"],
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build() -> dict:
    schema = v140._learn_schema()
    positives = _positives()

    neutral = []
    for fam, mutate, dump in NEUTRAL_FAMILIES:
        rows, fell_out, bytes_moved = [], [], []
        applied = 0
        for case_dir, name in positives:
            original = json.loads((case_dir / name).read_text(encoding="utf-8"))
            mutated = mutate(original)
            if canonicalize(mutated) != canonicalize(original):
                bytes_moved.append(case_dir.name + "/" + name)
                continue
            applied += 1
            row = _run(case_dir, name, original, mutated, dump, schema)
            row["case"] = case_dir.name + "/" + name
            rows.append(row)
            if row["verdict"] != "SIGNED_AND_CANONICAL":
                fell_out.append(row)
        neutral.append({
            "family": fam,
            "receipts_applied": applied,
            "still_admitted": applied - len(fell_out),
            "fell_out": fell_out,
            "not_jcs_neutral_so_not_scored": bytes_moved,
        })

    attribution = []
    for fam, mutate, want, rewrite in ATTRIBUTION_FAMILIES:
        rows, right, wrong, admitted = [], [], [], []
        skipped = []
        for case_dir, name in positives:
            original = json.loads((case_dir / name).read_text(encoding="utf-8"))
            mutated = mutate(original)
            if canonicalize(mutated) == canonicalize(original):
                skipped.append(case_dir.name + "/" + name)  # field absent; nothing changed
                continue
            row = _run(case_dir, name, original, mutated, {}, schema, rewrite)
            row["case"] = case_dir.name + "/" + name
            row["expected_verdict"] = want
            rows.append(row)
            if row["verdict"] == want:
                right.append(row)
            elif row["verdict"] == "SIGNED_AND_CANONICAL":
                admitted.append(row)
            else:
                wrong.append(row)
        attribution.append({
            "family": fam,
            "expected_verdict": want,
            "signing_input_rewritten": rewrite,
            "receipts_applied": len(rows),
            "skipped_because_the_field_was_absent": skipped,
            "rejected_with_the_expected_reason": len(right),
            "rejected_with_a_different_reason": wrong,
            "admitted": admitted,
        })

    applied_total = sum(f["receipts_applied"] for f in neutral)
    stayed = sum(f["still_admitted"] for f in neutral)
    return {
        "corpus": "docs/foreign-vectors/ccs-v140-conformance",
        "positives_available": len(positives),
        "signature_neutral": {
            "families": neutral,
            "receipts_applied": applied_total,
            "still_admitted": stayed,
            "false_positives": applied_total - stayed,
        },
        "attribution": attribution,
        "limitation": (
            "No private key is held, so a mutation that moves the signed bytes cannot be "
            "re-signed and its correct verdict cannot be observed. Only the families whose "
            "JCS output is byte-identical are scored for false positives; the tool re-checks "
            "that equality itself and drops any family where the bytes move."
        ),
        "scope_note": (
            "Six positives are the whole admitted set they ship. A family that is clean here is "
            "clean on six receipts, not on the input space."
        ),
    }


def render_md(doc: dict) -> str:
    lines = ["# Mutation: the direction 66/66 cannot see", ""]
    lines.append(
        "The 66/66 line is about rejecting what they call bad. This is the other direction: "
        "do we reject what they call good, once it stops looking like the file they shipped?")
    lines.append("")
    lines.append("## Signature-neutral mutations - every one of these must still be admitted")
    lines.append("")
    lines.append("| mutation | receipts applied | still admitted | fell out |")
    lines.append("|---|---|---|---|")
    for fam in doc["signature_neutral"]["families"]:
        lines.append("| `%s` | %d | %d | %d |" % (
            fam["family"], fam["receipts_applied"], fam["still_admitted"], len(fam["fell_out"])))
    lines.append("")
    total = doc["signature_neutral"]["receipts_applied"]
    stayed = doc["signature_neutral"]["still_admitted"]
    lines.append("**%d/%d admitted, %d false positives.**" % (stayed, total, total - stayed))
    lines.append("")
    for fam in doc["signature_neutral"]["families"]:
        for row in fam["fell_out"]:
            first = (row["structure_violations"] or row["declared_rule_violations"]
                     or row["temporal_violations"] or row["cross_field_violations"])
            lines.append("- `%s` on `%s` -> `%s`, first rule: `%s`" % (
                fam["family"], row["case"], row["verdict"],
                (first[0] if first else "signature")))
        if fam["not_jcs_neutral_so_not_scored"]:
            lines.append("- `%s`: not scored, the mutation moved the signed bytes (%d receipt(s))" % (
                fam["family"], len(fam["not_jcs_neutral_so_not_scored"])))
    lines.append("")
    lines.append("## Signature-affecting mutations - right verdict is not enough, the reason must match")
    lines.append("")
    lines.append("| mutation | expected | right reason | wrong reason | admitted |")
    lines.append("|---|---|---|---|---|")
    for fam in doc["attribution"]:
        lines.append("| `%s` | `%s` | %d | %d | %d |" % (
            fam["family"], fam["expected_verdict"],
            fam["rejected_with_the_expected_reason"],
            len(fam["rejected_with_a_different_reason"]), len(fam["admitted"])))
    lines.append("")
    for fam in doc["attribution"]:
        for row in fam["rejected_with_a_different_reason"]:
            lines.append("- `%s` on `%s`: got `%s`, wanted `%s`" % (
                fam["family"], row["case"], row["verdict"], fam["expected_verdict"]))
        for row in fam["admitted"]:
            lines.append("- `%s` on `%s`: **admitted** - a tampered receipt passed" % (
                fam["family"], row["case"]))
    lines.append("")
    lines.append("## The one real false positive this round found")
    lines.append("")
    lines.append(
        "Before the fix, `ints_written_as_floats` read **0/8**: writing `sequence: 0` as `0.0` "
        "was rejected as `sequence: float not in int`, while the JCS bytes - and therefore the "
        "signature - were byte-identical, because RFC 8785 serialises `1` and `1.0` the same way. "
        "That is a rule rejecting a spelling, not a fault, and it was invisible in the 66/66 "
        "count: it only shows on input outside their case list. Both spellings are now one "
        "`number` class; the 60 negatives are unchanged at 60/60, and the string/bool cases "
        "(`07c-sequence-as-string`, `07c-timestamp-as-boolean`) are still caught, so the widening "
        "did not touch what the negatives actually test.")
    lines.append("")
    lines.append("## What this does not answer")
    lines.append("")
    lines.append(doc["limitation"])
    lines.append("")
    lines.append(doc["scope_note"])
    lines.append("")
    return "\n".join(lines) + "\n"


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
        print("MUTATION neutral %d/%d | false positives %d" % (
            doc["signature_neutral"]["still_admitted"],
            doc["signature_neutral"]["receipts_applied"],
            doc["signature_neutral"]["false_positives"]))
        return 0
    if args.check:
        want_json = json.loads(JSON_OUT.read_text(encoding="utf-8"))
        ok = want_json == doc
        want_md = MD_OUT.read_text(encoding="utf-8")
        ok_md = want_md == render_md(doc)
        print("MUTATION %s (%d neutral receipts, %d false positives)" % (
            "OK" if ok and ok_md else "FAIL",
            doc["signature_neutral"]["receipts_applied"],
            doc["signature_neutral"]["false_positives"]))
        return 0 if ok and ok_md else 1
    print(json.dumps(doc["signature_neutral"], indent=2)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
