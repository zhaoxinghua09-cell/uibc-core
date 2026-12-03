"""Cross-language mutant sweep: do both verifiers agree on 58 mutated packages?

Hand-picked conformance cases test the cases someone thought of. This builds a
second, generated set: each shipped package is copied and one thing is changed,
then both implementations (JavaScript and Python) are asked for a verdict.

What it asserts, and what it refuses to assert:

  * JS and PY must reach the same top-level verdict on every mutant. If they
    disagree, that is the finding, not a score.
  * A mutation that breaks meaning must not be PASS in either implementation.
    A mutation that only changes formatting (whitespace, key order) must keep
    the verdict it had: refusing it would be the failure.
  * Baseline disagreements between the two implementations are reported, not
    counted against the mutants. They exist or they do not, and hiding either
    would make the numbers lie.

    python tools/cross_lang_mutant_sweep.py            # human summary
    python tools/cross_lang_mutant_sweep.py --json     # machine output
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(REPO, "tools", "verify-js", "verify.mjs")
sys.path.insert(0, REPO)

from uibc_core.verify import verify  # noqa: E402

CASES = os.path.join(REPO, "conformance")
MANIFEST = os.path.join(CASES, "manifest.json")

FORMAT_ONLY = ("whitespace", "key-order")
# Mutations proven to break meaning: both implementations fail them on every
# shipped case. These are the ones the gate can demand something of.
MEANING = ("delete-field", "evidence-byte", "invalid-json", "duplicate-key")
# Mutations whose effect depends on the case: a flipped digest, a rewritten
# timestamp or an unknown field is only load-bearing where a check reads it.
# These are measured, not gated - reporting them as failures would be a claim
# about coverage that the run does not support.
OBSERVE = ("digest-char", "timestamp", "unknown-field")


def run_js(pkg):
    out = subprocess.run(["node", JS, pkg], capture_output=True, text=True)
    if not out.stdout.strip():
        return None
    return json.loads(out.stdout)


def verdict(report):
    return (report or {}).get("result")


def failed_ids(report):
    return sorted(c["id"] for c in (report or {}).get("checks", [])
                  if str(c.get("result", "")).upper() == "FAIL")


def find_json(root):
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            if f.endswith(".json"):
                return os.path.join(dp, f)
    return None


def rewrite(path, fn):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    out = fn(data)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=None if out is data else 2)


def mutate(pkg_copy, kind):
    """Apply one mutation in place. Returns False when the case cannot host it."""
    target = find_json(pkg_copy)
    if target is None:
        return False
    if kind == "whitespace":
        with open(target, encoding="utf-8") as f:
            raw = f.read()
        with open(target, "w", encoding="utf-8") as f:
            f.write(json.dumps(json.loads(raw), separators=(",", ":")))
        return True
    if kind == "key-order":
        def reorder(d):
            if not isinstance(d, dict):
                return d
            return {k: d[k] for k in reversed(list(d.keys()))}
        rewrite(target, reorder)
        return True
    if kind == "digest-char":
        def flip(d):
            def walk(o):
                if isinstance(o, dict):
                    for k, v in list(o.items()):
                        if isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v.lower()):
                            o[k] = ("0" if v[0] != "0" else "1") + v[1:]
                            return True
                        if walk(v):
                            return True
                elif isinstance(o, list):
                    for v in o:
                        if walk(v):
                            return True
                return False
            walk(d)
            return d
        rewrite(target, flip)
        return True
    if kind == "delete-field":
        def drop(d):
            for key in ("manifest", "files", "checks"):
                if isinstance(d.get(key), dict) and d[key]:
                    d[key].pop(sorted(d[key])[0])
                    return d
            if isinstance(d, dict) and d:
                d.pop(sorted(d)[0])
            return d
        rewrite(target, drop)
        return True
    if kind == "unknown-field":
        def add(d):
            d["x_sweep_unknown"] = "not in any schema"
            return d
        rewrite(target, add)
        return True
    if kind == "timestamp":
        def stamp(d):
            def walk(o):
                if isinstance(o, dict):
                    for k, v in o.items():
                        if isinstance(v, str) and v.endswith("Z") and "T" in v:
                            o[k] = "2001-01-01T00:00:00Z"
                            return True
                        if walk(v):
                            return True
                elif isinstance(o, list):
                    for v in o:
                        if walk(v):
                            return True
                return False
            walk(d)
            return d
        rewrite(target, stamp)
        return True
    if kind == "evidence-byte":
        for dp, _dn, fn in os.walk(pkg_copy):
            for f in fn:
                if f.endswith((".txt", ".bin", ".log", ".json")):
                    p = os.path.join(dp, f)
                    if p == target:
                        continue
                    with open(p, "rb") as fh:
                        data = fh.read()
                    if not data:
                        continue
                    with open(p, "wb") as fh:
                        fh.write(bytes([data[0] ^ 0x01]) + data[1:])
                    return True
        return False
    if kind == "invalid-json":
        with open(target, "r", encoding="utf-8") as f:
            raw = f.read()
        with open(target, "w", encoding="utf-8") as f:
            f.write(raw[: max(1, len(raw) // 2)])
        return True
    if kind == "duplicate-key":
        with open(target, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        if not raw.endswith("}"):
            return False
        body = raw[:-1].rstrip()
        extra = ', "schema": "uibc-dup-key/0"' if body.strip().endswith("{") is False else '"schema": "uibc-dup-key/0"'
        with open(target, "w", encoding="utf-8") as f:
            f.write(body + (extra if body.rstrip().endswith("{") else ", " + extra) + "}")
        return True
    raise ValueError(kind)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    cases = [c for c in manifest["cases"]]
    if args.limit:
        cases = cases[: args.limit]

    rows = []
    baseline_disagree = []
    disagreements = []
    leaked = []
    formatting_broke = []
    observed = []
    skipped = []

    tmp = tempfile.mkdtemp(prefix="uibc-sweep-")
    try:
        for case in cases:
            src = os.path.join(CASES, case["path"])
            base = os.path.join(tmp, case["id"] + "-base")
            shutil.copytree(src, base)
            bj, bp = run_js(base), verify(base)
            if verdict(bj) != verdict(bp) or failed_ids(bj) != failed_ids(bp):
                baseline_disagree.append({"case": case["id"], "js": verdict(bj), "py": verdict(bp)})
            for kind in FORMAT_ONLY + MEANING + OBSERVE:
                work = os.path.join(tmp, case["id"] + "-" + kind)
                shutil.copytree(src, work)
                if not mutate(work, kind):
                    skipped.append({"case": case["id"], "mutation": kind})
                    continue
                j, p = run_js(work), verify(work)
                vj, vp = verdict(j), verdict(p)
                row = {"case": case["id"], "mutation": kind, "js": vj, "py": vp,
                       "js_failed": failed_ids(j), "py_failed": failed_ids(p),
                       "baseline_js": verdict(bj), "baseline_py": verdict(bp)}
                rows.append(row)
                # Only compare where the two implementations agreed to begin with:
                # a disagreement a case already has is not something a mutation
                # caused, and counting it here would misattribute it.
                if verdict(bj) == verdict(bp) and vj != vp:
                    disagreements.append(row)
                if kind in MEANING and (vj == "PASS" or vp == "PASS"):
                    leaked.append(row)
                if kind in FORMAT_ONLY and (vj != verdict(bj) or vp != verdict(bp)):
                    formatting_broke.append(row)
                if kind in OBSERVE and (vj != verdict(bj) or vp != verdict(bp)):
                    observed.append(row)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    summary = {
        "cases": len(cases),
        "mutants_run": len(rows),
        "skipped": len(skipped),
        "baseline_disagreements": baseline_disagree,
        "mutant_disagreements": disagreements,
        "meaning_mutation_passed_anything": leaked,
        "formatting_changed_verdict": formatting_broke,
        "observability_moved_a_verdict": observed,
        "by_mutation": {},
    }
    for kind in FORMAT_ONLY + MEANING + OBSERVE:
        subset = [r for r in rows if r["mutation"] == kind]
        summary["by_mutation"][kind] = {
            "run": len(subset),
            "agree": sum(1 for r in subset if r["js"] == r["py"]),
            "verdicts": {v: sum(1 for r in subset if r["py"] == v) for v in
                         sorted({r["py"] for r in subset})},
        }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print("cases: %d   mutants run: %d   skipped: %d" % (len(cases), len(rows), len(skipped)))
        for kind, s in summary["by_mutation"].items():
            print("  %-12s run=%-4d agree=%-4d verdicts=%s" % (kind, s["run"], s["agree"], s["verdicts"]))
        print("\nbaseline disagreements: %d" % len(baseline_disagree))
        for b in baseline_disagree[:5]:
            print("   case %s js=%s py=%s" % (b["case"], b["js"], b["py"]))
        print("mutant disagreements:   %d" % len(disagreements))
        for d in disagreements[:8]:
            print("   %s/%s js=%s(%s) py=%s(%s)" % (d["case"], d["mutation"], d["js"],
                                                    d["js_failed"], d["py"], d["py_failed"]))
        print("meaning mutations that passed: %d" % len(leaked))
        for l in leaked[:8]:
            print("   %s/%s js=%s py=%s" % (l["case"], l["mutation"], l["js"], l["py"]))
        print("formatting that changed a verdict: %d" % len(formatting_broke))
        print("observability mutations that moved a verdict: %d of %d" % (
            len(observed), sum(1 for r in rows if r["mutation"] in OBSERVE)))
        if baseline_disagree:
            print("\nNOTE: %d case(s) where the two implementations already disagree; "
                  "mutants of those are compared to their own baseline, not to each other"
                  % len(baseline_disagree))
    return 0 if not disagreements and not leaked and not formatting_broke else 1


if __name__ == "__main__":
    sys.exit(main())
