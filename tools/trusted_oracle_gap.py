"""Measure what the base-owned oracle cannot see.

`trusted-verify` grades a pull request with the *base* tree's verifier, on purpose:
a PR must not grade itself. That design has one consequence nobody wrote down - when
a PR changes the *format*, the base verifier cannot judge the new packages at all, so
the check is red from the first commit until the merge that makes the base carry the
change.

This tool turns that into two numbers taken over the same corpus, so a reader can see
which cases the base is blind to instead of reading `55/58` and guessing:

    python tools/trusted_oracle_gap.py --base D:\\tmp\\ev51-base

`--base` is a checkout of the base branch. Each verifier is run in its own process
from its own tree, because both import the same module name.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
CORPUS = os.path.join(REPO, "conformance")

PROBE = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from uibc_core.verify import verify
root, corpus = sys.argv[1], sys.argv[2]
out = {}
for c in json.load(open(os.path.join(corpus, "manifest.json"), encoding="utf-8"))["cases"]:
    rep = verify(os.path.join(corpus, c["path"]))
    out[c["id"]] = {
        "result": rep["result"],
        "expected": c.get("expected_result"),
        "expect": c.get("expect"),
        "checks": [ch["id"] for ch in rep["checks"]],
        "expected_checks": c.get("expected_checks"),
    }
print(json.dumps(out))
"""

FAILING_CHECKS = None


def run(tree):
    """Every case, judged by the verifier in `tree`."""
    p = subprocess.run([sys.executable, "-c", PROBE, tree, CORPUS],
                       capture_output=True, text=True, cwd=tree)
    if p.returncode != 0:
        raise SystemExit("verifier in %s failed:\n%s" % (tree, p.stderr[-2000:]))
    return json.loads(p.stdout.strip().splitlines()[-1])


def agrees(row):
    """The same rule the CI action applies: pass cases match, reject cases must FAIL on a named check."""
    if row["expect"] == "accept":
        return row["result"] == row["expected"]
    return row["result"] == "FAIL" and any(
        ch in (row.get("checks") or []) for ch in (row.get("expected_checks") or []))


def score(rows):
    ok = [cid for cid, row in rows.items() if agrees(row)]
    return len(ok), len(rows), [cid for cid, row in rows.items() if cid not in ok]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True,
                    help="a checkout of the base branch (e.g. origin/main)")
    ap.add_argument("--out", default=os.path.join(REPO, "docs", "trusted-oracle-gap.json"))
    ap.add_argument("--head", default=None,
                    help="a checkout of the proposed tree; default is this repository")
    args = ap.parse_args(argv)

    head_tree = args.head or REPO
    base_rows = run(os.path.abspath(args.base))
    head_rows = run(os.path.abspath(head_tree))

    base_ok, total, base_bad = score(base_rows)
    head_ok, _, head_bad = score(head_rows)

    # The point of the measurement: the cases the base disagrees with are the ones
    # whose verdict changed meaning, not the ones that changed bytes.
    disagreements = []
    for cid in sorted(base_rows):
        b, h = base_rows[cid], head_rows[cid]
        if b["result"] != h["result"]:
            disagreements.append({"id": cid, "base": b["result"], "head": h["result"],
                                  "expected": b["expected"], "expect": b["expect"]})

    doc = {
        "what": "the same corpus judged by the base verifier and by the proposed one",
        "why": ("trusted-verify is base-owned so a pull request cannot grade itself; "
                "that makes a format change ungradable by the base until the merge, "
                "and this file states exactly which cases are affected instead of a bare count"),
        "base_tree": os.path.abspath(args.base),
        "head_tree": os.path.abspath(head_tree),
        "cases": total,
        "base": {"agree": base_ok, "disagree": len(base_bad), "disagreeing": base_bad},
        "head": {"agree": head_ok, "disagree": len(head_bad), "disagreeing": head_bad},
        "verdict_changed": disagreements,
        "reading": (("the proposed tree agrees on all %d; the base cannot judge %d of them, "
                     "and only a merge makes the base carry the scope")
                    % (total, len(base_bad)) if head_ok == total else
                    "the proposed tree does not agree on all cases - that is a defect, not a gap"),
        "limit": "both verifiers are run over the same committed corpus; this says nothing about cases added after this file was written",
    }
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
        fh.write("\n")

    print("cases            %d" % total)
    print("base agrees      %d/%d   blind to: %s" % (base_ok, total, ", ".join(base_bad) or "-"))
    print("head agrees      %d/%d   disagreeing: %s" % (head_ok, total, ", ".join(head_bad) or "-"))
    print("verdict changed  %s" % ", ".join(d["id"] for d in disagreements) or "-")
    print("written          %s" % args.out)
    return 0 if head_ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
