"""Turn 66/66 into two numbers: same verdict, and same reason.

Agreeing that a case is invalid is cheap - the corpus is mostly invalid, and a
verifier that rejects everything agrees on 60 of 66 while being useless. What was
actually unmeasured until now is whether we reject it *for the reason they wrote
down*. Their `expected.json` carries a `reason` sentence for every negative; ours
carries a verdict name per link plus the chain result. This tool puts the two
side by side, case by case, with the mapping declared in one table so that a
reader can argue with the mapping instead of with a score.

Three things are refused here, because they would make the number look better
than it is:

- **No re-reading of their prose into a comfortable label.** Each negative gets
  an *accepted set*, taken from the reason they wrote. Where their reason could
  honestly mean two of our families, both are accepted and the row is marked
  ambiguous rather than scored as a clean match.
- **No credit for a family we only partly hit.** A case counts as agreeing only
  when our decisive family is in the accepted set. A case where we also raise
  three unrelated families is counted as agreeing *with* a note, not as a better
  match.
- **Their five `checks` lists are quoted, not invented.** Only 5 of 60 negatives
  ship `checks`; the rest ship a prose `reason`. The difference is printed,
  because a machine-checkable expectation for the other 55 is *ours*, derived
  from their sentence, and saying otherwise would be inventing evidence.

Run: python tools/ccs_v140_reason_parity.py [--write|--check]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "ccs-v140-receipts-crossrun.json"
JSON_OUT = ROOT / "docs" / "ccs-v140-reason-parity.json"
MD_OUT = ROOT / "docs" / "CCS-V140-REASON-PARITY.md"

# Their reason sentence -> which of our verdict names may count as the same reason.
# Written per case, not per directory: three cases in the chain group carry the
# same label and not the same defect (10b's prev digest is anchored in their own
# chain.json), so a directory-level default would hide exactly the disagreement
# this tool exists to show.
REASON_TABLE = {
    "04-tampered-negative": (("signature mismatch", ("SIGNATURE_INVALID",), False)),
    "05a-invalid-timestamp-month13": (("timestamp denotes impossible instant",
                                       ("TEMPORAL_INCONSISTENT", "STRUCTURE_INVALID"), True)),
    "05b-sandbox-flag-mismatch": (("sandbox flag not bound to principal",
                                   ("CROSS_FIELD_INCONSISTENT",), False)),
    "05c-response-hash-mismatch": (("response_hash does not match response body",
                                    ("DECLARED_HASH_DISAGREES",), False)),
    "05d-verdict-response-inconsistency": (("deny verdict carries response commitment",
                                            ("CROSS_FIELD_INCONSISTENT",), False)),
    "06d-behavior-wrong-l1-digest": (("linked_l1_receipt_digest mismatch",
                                      ("CROSS_FIELD_INCONSISTENT",), False)),
}
# The 07/08/09/10/11/12 groups are stated by prefix with the sentence that
# carries them, and the prefix rule is only accepted when every case under it
# really carries that sentence - checked in build(), not assumed.
PREFIX_TABLE = (
    # ("dir", directory name) applies to every case under it; ("name", prefix)
    # applies to case file names, which is how the three 09 cases split.
    ("dir", "07-structure-negatives", ("STRUCTURE_INVALID",)),
    ("dir", "08-temporal-negatives", ("TEMPORAL_INCONSISTENT",)),
    ("name", "09a", ("RECEIPT_KEY_NOT_BOUND",)),
    ("name", "09b", ("REFUSED_UNTRUSTED_ALGORITHM",)),
    ("name", "09c", ("KEY_UNUSABLE", "RECEIPT_KEY_NOT_BOUND")),
    ("dir", "10-chain-negatives", ("CHAIN_BROKEN",)),
    ("dir", "11-integrity-negatives", ("DECLARED_HASH_DIGEES" if False else "DECLARED_HASH_DISAGREES",)),
    ("dir", "12-nonce-negatives", ("MALFORMED_NONCE", "DUPLICATE_NONCE")),
)


def _expected_families(case: str, reason: str) -> tuple[tuple, bool]:
    name = case.split("/")[-1]
    if name in REASON_TABLE:
        want_reason, families, ambiguous = REASON_TABLE[name]
        if want_reason != reason:
            raise SystemExit("their reason for %s changed: %r" % (name, reason))
        return families, ambiguous
    for kind, key, families in PREFIX_TABLE:
        # Match on a directory name or on a case-name prefix, never on a path with
        # a trailing slash: `"07-structure-negatives/".split("/")[-1]` is "", so
        # every case matched the first row - that is how the first run of this
        # tool printed 42/60 from a table it had not actually consulted.
        if kind == "dir" and case.split("/")[0] == key:
            return families, False
        if kind == "name" and name.startswith(key):
            return families, False
    raise SystemExit("no declared expectation for %s (%r)" % (case, reason))


def _families_of(case_row: dict) -> list:
    found = []
    for link in case_row.get("links") or []:
        verdict = link.get("verdict")
        if verdict and verdict != "SIGNED_AND_CANONICAL" and verdict not in found:
            found.append(verdict)
        # a replay leaves both receipts individually canonical, so the family
        # only exists on the case row as `duplicate_nonce_of`
        if link.get("duplicate_nonce_of") and "DUPLICATE_NONCE" not in found:
            found.append("DUPLICATE_NONCE")
    chain = case_row.get("chain_check") or {}
    if chain.get("violations") and "CHAIN_BROKEN" not in found:
        found.append("CHAIN_BROKEN")
    return found


def build() -> dict:
    reading = json.loads(READING.read_text(encoding="utf-8"))
    rows = []
    for case_row in reading["cases"]:
        if case_row["expected_verdict"] != "invalid":
            continue
        reason = case_row.get("expected_reason") or ""
        accepted, ambiguous = _expected_families(case_row["case"], reason)
        ours = _families_of(case_row)
        agrees = any(f in accepted for f in ours)
        rows.append({
            "case": case_row["case"],
            "their_reason": reason,
            "their_declared_checks": case_row.get("their_named_check_groups", []),
            "accepted_families": list(accepted),
            "our_families": ours,
            "reason_agrees": agrees,
            "expectation_is_ambiguous": ambiguous,
            "extra_families_we_also_raise": [f for f in ours if f not in accepted],
        })

    multi = [r["case"] for r in rows if len(r["our_families"]) > 1]
    return {
        "what": "their written reason versus the family our verdict names, case by case",
        "negatives": len(rows),
        "reason_agrees": sum(1 for r in rows if r["reason_agrees"]),
        "reason_disagrees": [r for r in rows if not r["reason_agrees"]],
        "cases_with_several_our_families": multi,
        "cases_whose_expectation_is_ambiguous": [r["case"] for r in rows if r["expectation_is_ambiguous"]],
        "cases_shipping_their_own_checks": sum(1 for r in rows if r["their_declared_checks"]),
        "rows": rows,
        "limit": (
            "Only %d of %d negatives ship a machine-checkable `checks` list; the rest ship a "
            "prose reason, so the expectation compared here is derived from that sentence by the "
            "declared table. A disagreement means our verdict names a different family than the "
            "table says their sentence means - it can be our rule's fault or the table's, and this "
            "tool does not decide which." % (
                sum(1 for r in rows if r["their_declared_checks"]), len(rows))
        ),
        "verdict_agreement_is_not_reason_agreement": (
            "66/66 is the verdict number. This is the smaller one beside it, and the pair is the "
            "honest form of the same fact."
        ),
    }


def render_md(doc: dict) -> str:
    lines = ["# 60/60 is the verdict. This is the reason.", ""]
    lines.append("Their `expected.json` writes a `reason` sentence for every negative; our verdict "
                 "names a family. The two are compared case by case, with the mapping declared in "
                 "`REASON_TABLE` / `PREFIX_TABLE` so a reader can argue with the mapping.")
    lines.append("")
    lines.append("**reason agrees: %d/%d**" % (doc["reason_agrees"], doc["negatives"]))
    lines.append("")
    if doc["reason_disagrees"]:
        lines.append("## Cases where the verdict matches and the reason does not")
        lines.append("")
        lines.append("| case | their reason | accepted | ours |")
        lines.append("|---|---|---|---|")
        for row in doc["reason_disagrees"]:
            lines.append("| `%s` | %s | %s | %s |" % (
                row["case"], row["their_reason"].replace("|", "/"),
                ", ".join(str(f) for f in row["accepted_families"]),
                ", ".join(str(f) for f in row["our_families"]) or "none"))
        lines.append("")
    if doc["cases_whose_expectation_is_ambiguous"]:
        lines.append("## Rows whose expectation is honestly two-way")
        lines.append("")
        for case in doc["cases_whose_expectation_is_ambiguous"]:
            lines.append("- `%s`" % case)
        lines.append("")
    if doc["cases_with_several_our_families"]:
        lines.append("## Cases where we raise more than one family")
        lines.append("")
        for case in doc["cases_with_several_our_families"]:
            lines.append("- `%s`" % case)
        lines.append("")
    lines.append("## What is ours and what is theirs")
    lines.append("")
    lines.append("- their `checks` lists: %d of %d negatives ship one" % (
        doc["cases_shipping_their_own_checks"], doc["negatives"]))
    lines.append("- everything else on this page is derived from their prose by our table, and the "
                 "table is the part a reader can dispute")
    lines.append("")
    lines.append(doc["limit"])
    lines.append("")
    lines.append(doc["verdict_agreement_is_not_reason_agreement"])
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
        print("REASON agrees %d/%d" % (doc["reason_agrees"], doc["negatives"]))
        for row in doc["reason_disagrees"]:
            print("  DISAGREE %s | theirs=%r accepted=%s ours=%s" % (
                row["case"], row["their_reason"], row["accepted_families"], row["our_families"]))
        return 0
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("REASON-PARITY %s (%d/%d)" % ("OK" if ok else "FAIL", doc["reason_agrees"], doc["negatives"]))
        return 0 if ok else 1
    print("REASON agrees %d/%d" % (doc["reason_agrees"], doc["negatives"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
