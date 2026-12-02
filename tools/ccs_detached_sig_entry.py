"""Run the product entry `uibc_core.receipt_only` on the foreign detached-signature corpus.

Round 105 reproduced their four labels from tools; round 106 attributed them to a
gate order; this round moves the judgement into `uibc_core/`, i.e. into code that
ships, and then runs the same four files through it.

The interesting column is not the verdict but the *reason vocabulary*. Their
labels are PASS / FAIL / FAIL / ERROR: two different failures share one word.
Our entry returns four distinct verdicts, and it marks the missing-sidecar case
`not_judged: true`, which is the machine-readable version of "ERROR is not FAIL".
A caller that sees `not_judged` knows it must obtain evidence; a caller that sees
`INVALID_SIGNATURE` knows the evidence was obtained and rejected.

Run: python tools/ccs_detached_sig_entry.py [--out docs/ccs-detached-sig-entry.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uibc_core.receipt_only import verify_detached_receipt  # noqa: E402

VENDOR = Path(__file__).resolve().parents[1] / "docs" / "foreign-vectors" / "ccs-detached-sig-v1"
CASES = (
    "detached-allow.json",
    "detached-payload-tamper.json",
    "detached-sig-tamper.json",
    "detached-missing-sig.json",
)

# Their word -> the shape of our verdict. Two FAILs, two different reasons.
EXPECTED_SHAPE = {
    "detached-allow.json": "SELF_DECLARED_KEY_MATCHES",
    "detached-payload-tamper.json": "PAYLOAD_UNPARSEABLE",
    "detached-sig-tamper.json": "INVALID_SIGNATURE",
    "detached-missing-sig.json": "MISSING_SIGNATURE",
}


def _digest_tree(root: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.iterdir()) if p.is_file()}


def run(root: Path = VENDOR) -> dict:
    before = _digest_tree(root)
    rows = []
    for name in CASES:
        report = verify_detached_receipt(root / name)
        rows.append(
            {
                "case": name,
                "their_label": json.loads((root / "manifest.json").read_text(encoding="utf-8"))["expected_results"][name],
                "our_verdict": report["verdict"],
                "not_judged": report["not_judged"],
                "provenance": report["provenance"],
                "key_authenticated_by": report["key_authenticated_by"],
                "detail": report["detail"],
                "observations": report["observations"],
                "matches_expected_shape": report["verdict"] == EXPECTED_SHAPE[name],
            }
        )
    after = _digest_tree(root)

    distinct = sorted({r["our_verdict"] for r in rows})
    return {
        "corpus": "ccs-conformance-vectors / detached-sig-v1",
        "entry": "uibc_core.receipt_only.verify_detached_receipt",
        "rows": rows,
        "distinct_verdicts": distinct,
        "verdicts_total": len(distinct),
        "their_labels_total": 3,  # PASS, FAIL, ERROR - two of ours collapse into FAIL
        "shape_matches": f"{sum(1 for r in rows if r['matches_expected_shape'])}/{len(rows)}",
        "read_only": before == after,
        "provenance_false_everywhere": all(r["provenance"] is False for r in rows),
        "not_judged_is_machine_readable": [r["case"] for r in rows if r["not_judged"]],
        "reading": (
            "Their vocabulary has three words for four outcomes; ours has four verdicts and an explicit "
            "not_judged flag on top. That is why matching their labels was never the whole claim: "
            "PAYLOAD_UNPARSEABLE and INVALID_SIGNATURE are both FAIL to them, and a caller needs to tell "
            "them apart because one can be re-fetched and the other can only be re-signed."
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/ccs-detached-sig-entry.json")
    args = ap.parse_args()
    result = run()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")

    print(f"shape {result['shape_matches']} | distinct verdicts {result['verdicts_total']} | read-only {result['read_only']}")
    for row in result["rows"]:
        print(f"  {row['case']:32s} theirs={row['their_label']:6s} ours={row['our_verdict']:22s} not_judged={row['not_judged']}")

    ok = (
        result["shape_matches"] == f"{len(CASES)}/{len(CASES)}"
        and result["read_only"]
        and result["provenance_false_everywhere"]
        and result["verdicts_total"] == 4
    )
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
