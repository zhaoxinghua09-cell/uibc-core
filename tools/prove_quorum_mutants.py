#!/usr/bin/env python3
"""Do the quorum vectors see a wrong quorum rule?

A vector set that only agrees with the module proves the module agrees with
itself. This tool writes the rule five wrong ways, runs the same 24 vectors
against each wrong version, and requires that every wrong version disagree with
at least one expectation. The baseline (the real rule) must agree with all of
them first, otherwise a disagreement means nothing.

The five wrong readings, each a plausible shortcut someone could take:

* ``count-documents``      count answers instead of distinct attesters, so two
                           copies from one party reach a quorum of two;
* ``missing-counts-as-pass`` a declared link with no answer passes, so "we did
                           not ask" becomes "nothing to ask";
* ``stale-counts-as-fresh`` ignore the bound, so any answer is fresh enough;
* ``quorum-minus-one``     pass at required-1, an off-by-one that only shows on
                           a quorum above one;
* ``aggregate-best``        report the best link instead of the worst, so one
                           stale link hides behind a fresh one.

Exit 0 only when the baseline agrees, every mutant is caught, and each mutant
names an example case. ``--json`` prints the receipt.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uibc_core.authority_quorum as aq  # noqa: E402
from uibc_core.authority_quorum import FAIL, INCONCLUSIVE, PASS, attester_ages  # noqa: E402


def evaluate(profile, decision_at, mutate):
    bounds = profile.get("bounds") or {}
    quorum = profile.get("quorum") or {}
    answers = profile.get("answers") or []
    declared = set(k for k in bounds if k != "*")
    declared |= set(k for k in quorum if k != "*")
    declared |= set(a.get("link") for a in answers if a.get("link"))
    rows = []
    for link in sorted(declared):
        bound = aq._bound_for(bounds, link)
        required = aq._required_for(quorum, link)
        if mutate == "count-documents":
            parties_n = sum(1 for a in answers if a.get("link") == link)
            fresh_n = parties_n
            stale_n = 0
            distinct = parties_n
        else:
            parties = attester_ages(answers, link, decision_at)
            distinct = len(parties)
            if mutate == "stale-counts-as-fresh":
                fresh_n = sum(1 for p in parties if p[2] >= 0)
                stale_n = 0
            else:
                fresh_n = sum(1 for p in parties if 0 <= p[2] <= bound)
                stale_n = sum(1 for p in parties if p[2] > bound)
        skew = mutate != "count-documents" and any(
            p[2] < 0 for p in attester_ages(answers, link, decision_at))
        if mutate == "missing-counts-as-pass" and distinct == 0:
            state = PASS
        elif skew and mutate != "stale-counts-as-fresh":
            state = INCONCLUSIVE
        elif fresh_n >= required - (1 if mutate == "quorum-minus-one" else 0):
            state = PASS
        elif fresh_n + stale_n >= required:
            state = FAIL
        else:
            state = INCONCLUSIVE
        rows.append({"link": link, "state": state})
    if mutate == "aggregate-best":
        verdict = PASS
        for row in rows:
            if row["state"] == FAIL:
                verdict = FAIL
            elif row["state"] == INCONCLUSIVE and verdict != FAIL:
                verdict = INCONCLUSIVE
        verdict = PASS if any(r["state"] == PASS for r in rows) else verdict
    else:
        verdict = PASS
        for row in rows:
            if row["state"] == FAIL:
                verdict = FAIL
                break
            if row["state"] == INCONCLUSIVE:
                verdict = INCONCLUSIVE
    return {"verdict": verdict, "rows": rows}


MUTANTS = [
    ("count-documents", "count answers instead of distinct attesters"),
    ("missing-counts-as-pass", "a declared link with no answer passes"),
    ("stale-counts-as-fresh", "ignore the bound"),
    ("quorum-minus-one", "pass one short of the quorum"),
    ("aggregate-best", "report the best link, not the worst"),
]


def run(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    decision_at = data["decision_at"]
    cases = data["cases"]
    base = []
    for case in cases:
        got = evaluate(case["profile"], decision_at, None)["verdict"]
        base.append({"id": case["id"], "expect": case["expect"], "got": got, "ok": got == case["expect"]})
    rows = []
    for name, reading in MUTANTS:
        disagreements = []
        for case in cases:
            got = evaluate(case["profile"], decision_at, name)["verdict"]
            if got != case["expect"]:
                disagreements.append({"id": case["id"], "expect": case["expect"], "got": got})
        rows.append({"mutant": name, "reading": reading, "vectors_disagreeing": len(disagreements),
                     "examples": [d["id"] for d in disagreements[:4]],
                     "caught": bool(disagreements)})
    return {
        "schema": "uibc-authority-quorum-mutants/1",
        "vectors": len(cases),
        "baseline_ok": all(r["ok"] for r in base),
        "baseline_disagreements": [r["id"] for r in base if not r["ok"]],
        "mutants_caught": sum(1 for r in rows if r["caught"]),
        "mutants": len(rows),
        "rows": rows,
        "ok": all(r["ok"] for r in base) and all(r["caught"] for r in rows),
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
        print("quorum mutants=%d caught=%d baseline_ok=%s"
              % (receipt["mutants"], receipt["mutants_caught"], receipt["baseline_ok"]))
        for row in receipt["rows"]:
            print("  %-24s %s vectors_disagreeing=%d %s"
                  % (row["mutant"], "caught" if row["caught"] else "MISSED",
                     row["vectors_disagreeing"], ",".join(row["examples"])))
        print("OK" if receipt["ok"] else "NOT OK")
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
