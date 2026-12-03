"""Does the proof set actually refuse a wrong rule?

A theorem prover answering `unsat` seventeen times proves that seventeen claims
hold of *the encoding it was given*. It proves nothing about whether those claims
would notice if the encoding were wrong - a vacuous encoding, or an implication
whose antecedent is unsatisfiable, also comes back `unsat`.

So the two rules are deliberately broken in six plausible ways (a missing answer
read as fresh, the bound read as exclusive, a future-dated answer accepted, age
ignored, the aggregate averaged or taken from the first link), the same seventeen
properties are re-run against each, and every mutant must make at least one of
them come back `sat` - a counterexample, which is the only answer that means
"this wrong rule is visible". The baseline must make all seventeen come back
`unsat` and the control must stay refuted, or the run fails before any mutant is
counted.

    python tools/prove_kernel_mutants.py
    python tools/prove_kernel_mutants.py --json
    python tools/prove_kernel_mutants.py --receipt docs/decision-kernel-mutants.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import decision_kernel_smt as kernel                                   # noqa: E402

SCHEMA = "uibc-decision-kernel-mutants/1"


def run(link=None, agg=None):
    """Run the shipped property set and the shipped vectors against one encoding."""
    p = kernel.Proof()
    kernel.proofs(p, link, agg)
    vectors = kernel.check_vectors(link, agg)
    properties = [r for r in p.results if not r.get("control")]
    controls = [r for r in p.results if r.get("control")]
    return {
        "proved": [r["name"] for r in properties if r["result"] == "proved"],
        "broken": [{"name": r["name"], "result": r["result"],
                    "counterexample": r.get("counterexample")}
                   for r in properties if r["result"] != "proved"],
        "controls": [{"name": r["name"], "result": r["result"],
                      "counterexample": r.get("counterexample")} for r in controls],
        "vectors_disagreeing": [d["id"] for d in vectors["disagreements"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--receipt", metavar="PATH")
    args = ap.parse_args()

    base = run()
    base_ok = (not base["broken"]
               and not base["vectors_disagreeing"]
               and all(c["result"] == "refuted" for c in base["controls"]))

    rows = []
    for name, (link, agg, reading) in sorted(kernel.MUTANTS.items()):
        r = run(link, agg)
        caught = len(r["broken"])
        rows.append({
            "mutant": name,
            "wrong_reading": reading,
            "properties_that_refused_it": [b["name"] for b in r["broken"]],
            "properties_fooled": [p for p in r["proved"]],
            "vectors_disagreeing": r["vectors_disagreeing"],
            "caught": caught > 0,
            "example_counterexample": (r["broken"][0]["counterexample"]
                                       if r["broken"] else None),
        })

    uncaught = [r["mutant"] for r in rows if not r["caught"]]
    receipt = {
        "schema": SCHEMA,
        "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "baseline_properties_proved": len(base["proved"]),
        "baseline_controls_refuted": sum(1 for c in base["controls"] if c["result"] == "refuted"),
        "baseline_vector_disagreements": base["vectors_disagreeing"],
        "baseline_ok": base_ok,
        "mutants": len(rows),
        "mutants_caught": len(rows) - len(uncaught),
        "mutants_uncaught": uncaught,
        "mutants_the_vectors_alone_would_have_caught": sum(
            1 for r in rows if r["vectors_disagreeing"]),
        "rows": rows,
    }

    if args.receipt:
        Path(args.receipt).write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8")
        print("receipt written: %s" % args.receipt)

    if args.json:
        print(json.dumps(receipt, ensure_ascii=False, indent=1))
    else:
        print("baseline: %d properties proved, controls refuted %d"
              % (receipt["baseline_properties_proved"], receipt["baseline_controls_refuted"]))
        for r in rows:
            print("  %-26s caught=%-5s by %d pro%s"
                  % (r["mutant"], r["caught"], len(r["properties_that_refused_it"]),
                     "perty" if len(r["properties_that_refused_it"]) == 1 else "perties"))
            if r["example_counterexample"]:
                print("      counterexample: %s" % r["example_counterexample"])
        print("\nmutants caught: %d of %d   uncaught: %s"
              % (receipt["mutants_caught"], receipt["mutants"], uncaught or "none"))
        if not base_ok or uncaught:
            print("\nFAIL: the baseline did not prove, or a wrong rule went unnoticed")

    return 0 if base_ok and not uncaught else 1


if __name__ == "__main__":
    sys.exit(main())
