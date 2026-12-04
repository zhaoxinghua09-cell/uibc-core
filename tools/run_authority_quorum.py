#!/usr/bin/env python3
"""Run vectors/authority-quorum/cases.json against uibc_core.authority_quorum.

Two directions, because one direction only proves the module agrees with the
expectations someone wrote by reading the module:

* every case in ``cases`` must produce its stated verdict, and its stated
  per-link rows where it gives any;
* every case in ``rejected`` must be refused with ValueError -- the cases that
  are wrong as data rather than false as verdicts.

The runner also checks that the three states all appear: a corpus whose
expectations are all PASS would report agreement without ever exercising the
rule under test.

Exit code 0 only when every case agrees and all three states are present.
``--json`` prints the receipt used by the docs.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uibc_core.authority_quorum import (  # noqa: E402
    INCONCLUSIVE,
    PASS,
    FAIL,
    evaluate_quorum,
)


def run(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    decision_at = data["decision_at"]
    rows = []
    for case in data["cases"]:
        result = evaluate_quorum(case["profile"], decision_at)
        problems = []
        if result["verdict"] != case["expect"]:
            problems.append("verdict %s, expected %s" % (result["verdict"], case["expect"]))
        for link, want in (case.get("expect_rows") or {}).items():
            row = next((r for r in result["rows"] if r["link"] == link), None)
            got = row["state"] if row else None
            if got != want:
                problems.append("link %s state %s, expected %s" % (link, got, want))
        rows.append({"id": case["id"], "expect": case["expect"],
                     "got": result["verdict"], "rows": len(result["rows"]),
                     "problems": problems, "ok": not problems})
    rejected = []
    for case in data["rejected"]:
        try:
            evaluate_quorum(case["profile"], decision_at)
        except ValueError as exc:
            rejected.append({"id": case["id"], "ok": True, "refused": str(exc)})
        else:
            rejected.append({"id": case["id"], "ok": False, "refused": "accepted, expected ValueError"})
    states = Counter(c["expect"] for c in data["cases"])
    return {
        "schema": "uibc-authority-quorum-receipt/1",
        "cases": len(rows),
        "agreed": sum(1 for r in rows if r["ok"]),
        "rejected": len(rejected),
        "rejected_ok": sum(1 for r in rejected if r["ok"]),
        "states": dict(states),
        "rows": rows,
        "refusals": rejected,
        "ok": all(r["ok"] for r in rows) and all(r["ok"] for r in rejected)
              and all(states.get(s) for s in (PASS, FAIL, INCONCLUSIVE)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="vectors/authority-quorum/cases.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    receipt = run(args.cases)
    if args.json:
        print(json.dumps(receipt, indent=2))
    else:
        print("quorum cases=%d agreed=%d rejected=%d/%d states=%s"
              % (receipt["cases"], receipt["agreed"], receipt["rejected_ok"],
                 receipt["rejected"], ",".join("%s=%d" % kv for kv in sorted(receipt["states"].items()))))
        for row in receipt["rows"] + receipt["refusals"]:
            if not row["ok"]:
                print("  FAIL", row["id"], row.get("problems") or row.get("refused"))
        print("OK" if receipt["ok"] else "NOT OK")
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
