"""The ten fields a test case is supposed to carry, checked rather than promised.

The order names ten things every new case must have. The honest starting point is
that the existing corpus does not have them: the 58 cases under
`conformance/cases/` were built as byte-level fixtures, and only a handful have a
decision record beside them. Retrofitting 58 cases in one round would produce 58
descriptions nobody checked.

So this tool does two things instead:

1. it counts, per field, how many cases actually carry it - a reading, not a
   promise;
2. it freezes the current corpus as a baseline, and from then on **fails** any
   case that is not in the baseline and does not carry all ten fields, either
   inline in a `case.json` next to the package or derivable from the tree.

    python tools/test_asset_audit.py            # audit, print readings
    python tools/test_asset_audit.py --freeze   # rewrite the baseline with today's ids
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(HERE, "conformance", "cases")
DECISIONS = os.path.join(HERE, "conformance", "decisions", "cases")
BASELINE = os.path.join(HERE, "governance", "test-assets.json")

FIELDS = ("id", "objective", "input", "expected_output", "spec_basis",
          "risk_class", "contributor", "version", "license", "acceptance")

REQUIRED_META = tuple(f for f in FIELDS if f != "id")


def case_dirs():
    if not os.path.isdir(CASES):
        return []
    return sorted(n for n in os.listdir(CASES) if os.path.isdir(os.path.join(CASES, n)))


def meta_of(name):
    """Fields a case carries: metadata file first, then what the tree proves."""
    path = os.path.join(CASES, name, "case.json")
    declared = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            declared = json.load(fh)
    carried = {f: False for f in FIELDS}
    carried["id"] = bool(name)
    carried["input"] = os.path.isdir(os.path.join(CASES, name))
    carried["expected_output"] = os.path.isdir(os.path.join(DECISIONS, name.split("-")[0]))
    for field in REQUIRED_META:
        if str(declared.get(field, "")).strip():
            carried[field] = True
    return carried, declared


def audit():
    baseline = load_baseline()
    known = set(baseline.get("known", []))
    names = case_dirs()
    per_field = {f: 0 for f in FIELDS}
    rows, new_incomplete = [], []
    for name in names:
        carried, _ = meta_of(name)
        for field, ok in carried.items():
            if ok:
                per_field[field] += 1
        complete = all(carried.values())
        rows.append((name, complete, sum(carried.values())))
        if name not in known and not complete:
            missing = [f for f in FIELDS if not carried[f]]
            new_incomplete.append((name, missing))
    return {
        "cases": len(names),
        "complete": sum(1 for _, c, _ in rows if c),
        "baseline": len(known),
        "new_since_baseline": len([n for n in names if n not in known]),
        "per_field": per_field,
        "new_incomplete": new_incomplete,
        "rows": rows,
    }


def load_baseline():
    if not os.path.isfile(BASELINE):
        return {"known": []}
    with open(BASELINE, encoding="utf-8") as fh:
        return json.load(fh)


def freeze():
    doc = {
        "_note": ("Cases that existed before the ten-field rule was enforced. They are "
                  "not grandfathered as good - they are grandfathered as measured: the "
                  "audit prints their field coverage every run. Any case NOT listed here "
                  "must carry all ten fields."),
        "known": case_dirs(),
    }
    with open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return doc


def main(argv):
    if "--freeze" in argv:
        doc = freeze()
        print(f"baseline written: {len(doc['known'])} case ids -> "
              f"{os.path.relpath(BASELINE, HERE)}")
    r = audit()
    print(f"cases: {r['cases']}  all ten fields: {r['complete']}  "
          f"baseline: {r['baseline']}  new since baseline: {r['new_since_baseline']}")
    print("field coverage (of %d cases):" % r["cases"])
    for field in FIELDS:
        print(f"  {field:<16} {r['per_field'][field]}")
    if r["new_incomplete"]:
        for name, missing in r["new_incomplete"]:
            print(f"FAIL {name}: new case missing {', '.join(missing)}")
        print(f"\nVERDICT: FAIL ({len(r['new_incomplete'])} new case(s) incomplete)")
        return 1
    print("\nVERDICT: PASS (no new case skipped a field; legacy coverage is a reading,"
          " not a claim)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))