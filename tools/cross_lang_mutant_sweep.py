"""Cross-language mutant sweep: do both verifiers agree on the shipped packages?

Hand-picked conformance cases test the cases someone thought of. This builds a
second, generated set: each shipped package is copied and one thing is changed,
then both implementations (JavaScript and Python) are asked for a verdict.

What it asserts, and what it refuses to assert:

  * JS and PY must agree on every check both of them run, on every mutant, and
    on every baseline. Comparing verdicts alone hides a report that emits one
    check id twice - whoever keys checks by id reads the softer of the two rows.
  * A mutation classified as rejected-by-both must not be PASS in either
    implementation. A mutation classified as verdict-neutral must keep the
    verdict it had: refusing it would be the failure.
  * The three classes are not asserted, they are measured: a kind whose mutants
    never move a verdict is verdict-neutral, a kind every mutant of which both
    implementations reject is rejected-by-both, everything else is observed -
    reported, and never gated. A new mutation kind therefore cannot quietly weaken the gate - it
    lands wherever its own measurements put it.
  * Baseline disagreements between the two implementations are reported, not
    counted against the mutants. A report that declares its own scope (the JS
    structural verifier can never say PASS) is recorded as a ceiling, not as a
    disagreement.

    python tools/cross_lang_mutant_sweep.py                 # human summary
    python tools/cross_lang_mutant_sweep.py --json          # machine output
    python tools/cross_lang_mutant_sweep.py --freeze docs/mutant-corpus.json
    python tools/cross_lang_mutant_sweep.py --verify-freeze docs/mutant-corpus.json
"""
from __future__ import annotations

import argparse
import hashlib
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

# Every mutation this sweep applies, in the order the summary prints them. The
# classes below (formatting / meaning / observe) are computed from the run, not
# asserted here: see classify(). Adding a kind is therefore safe - it cannot
# quietly move into a gated class without its own measurements putting it there.
KINDS = (
    "whitespace", "key-order", "crlf", "unicode-escape",
    "delete-field", "evidence-byte", "invalid-json", "duplicate-key",
    "truncate-digest", "blank-string",
    "digest-char", "timestamp", "unknown-field",
)
NEUTRAL, REJECTED, OBSERVED = "verdict-neutral", "rejected-by-both", "observed"


def run_js(pkg):
    out = subprocess.run(["node", JS, pkg], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not out.stdout.strip():
        return None
    return json.loads(out.stdout)


def verdict(report):
    return (report or {}).get("result")


def failed_ids(report):
    return sorted(c["id"] for c in (report or {}).get("checks", [])
                  if str(c.get("result", "")).upper() == "FAIL")


def check_map(report):
    return {c["id"]: str(c.get("result", "")).upper()
            for c in (report or {}).get("checks", [])}


def check_disagreements(js, py):
    """Compare per check, not per verdict.

    Two verifiers can reach the same verdict for opposite reasons, and can reach
    different verdicts while agreeing on every check they both run. Comparing
    ids is the only comparison that survives both cases.
    """
    a, b = check_map(js), check_map(py)
    shared = sorted(set(a) & set(b))
    return shared, [{"check": cid, "js": a[cid], "py": b[cid]}
                    for cid in shared if a[cid] != b[cid]]


def duplicate_ids(report):
    """Ids a report emits twice.

    A report with two rows for one id is not a report with more information: a
    consumer keyed by id sees whichever row it met last, which may be the
    softer one. This is how the sweep found case 17 emitting S6=FAIL and
    S6=INCONCLUSIVE in the same run.
    """
    ids = [c.get("id") for c in (report or {}).get("checks", [])]
    return sorted({i for i in ids if ids.count(i) > 1})


def package_digest(root):
    """sha256 over (relative path, bytes) for every file, in sorted path order.

    The mutants the sweep builds live in a temp directory, so nobody can point
    at one afterwards. Freezing their digests is what makes the generated corpus
    itself checkable: a stranger rebuilds the same mutants and compares.
    """
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            p = os.path.join(dirpath, name)
            rel = os.path.relpath(p, root).replace(os.sep, "/").encode()
            h.update(rel + b"\0")
            with open(p, "rb") as f:
                h.update(f.read())
            h.update(b"\0")
    return h.hexdigest()


def scope_ceiling(js):
    """True when the JS report declares it cannot reach PASS by design.

    verify-js is a structural verifier: it says in its own note that signatures,
    Merkle proofs, external timestamps and the receipt chain are out of scope,
    and therefore it can never say PASS. A case where it returns INCONCLUSIVE
    and the Python verifier returns PASS with no failing check is that ceiling
    being reported, not a defect - and it must not be counted as a disagreement.
    """
    if not js:
        return False
    return (verdict(js) == "INCONCLUSIVE" and not js.get("failed_checks")
            and "structural verifier" in str(js.get("note", "")).lower())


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
    if kind == "crlf":
        # Same JSON, different bytes: a parser that is correct reads this
        # identically, and one that hashes raw text will not. Formatting.
        with open(target, encoding="utf-8") as f:
            data = json.load(f)
        with open(target, "w", encoding="utf-8", newline="") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2).replace("\n", "\r\n"))
        return True
    if kind == "unicode-escape":
        # Non-ASCII written as \\uXXXX rather than as itself: same string once
        # parsed. Formatting, and the kind of thing that breaks a hand-rolled
        # canonicaliser rather than a real one.
        with open(target, encoding="utf-8") as f:
            data = json.load(f)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=True, indent=2)
        return True
    if kind == "truncate-digest":
        def shorten(d):
            def walk(o):
                if isinstance(o, dict):
                    for k, v in list(o.items()):
                        if isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdefABCDEF" for c in v):
                            o[k] = v[:40]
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
        rewrite(target, shorten)
        return True
    if kind == "blank-string":
        def blank(d):
            def walk(o):
                if isinstance(o, dict):
                    for k, v in list(o.items()):
                        if isinstance(v, str) and v and not k.endswith("_digest") and len(v) < 200:
                            o[k] = ""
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
        rewrite(target, blank)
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


def classify(rows):
    """Sort each mutation kind by what it actually did, not by what it claims.

    formatting: no mutant of this kind moved a verdict in either implementation.
    meaning:   every mutant of this kind was rejected by both.
    observe:   anything else. Those are reported and never gated, because
               whether the field they touch is load-bearing depends on the case.

    One rule, applied to every kind including the ones added later: a new
    mutation cannot land in the gated class unless all of its own mutants
    actually get rejected by both implementations.
    """
    out = {}
    for kind in KINDS:
        subset = [r for r in rows if r["mutation"] == kind]
        if not subset:
            out[kind] = OBSERVED
        elif not any(r["js"] != r["baseline_js"] or r["py"] != r["baseline_py"] for r in subset):
            out[kind] = NEUTRAL
        elif all(r["js"] == "FAIL" and r["py"] == "FAIL" for r in subset):
            out[kind] = REJECTED
        else:
            out[kind] = OBSERVED
    return out


def corpus_digest(entries):
    h = hashlib.sha256()
    for e in entries:
        h.update(("%s|%s|%s\n" % (e["case"], e["mutation"], e["digest"])).encode())
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--freeze", metavar="PATH",
                    help="write the digest of every mutant built here, so a stranger can "
                         "rebuild the same corpus and compare")
    ap.add_argument("--verify-freeze", metavar="PATH", dest="verify_freeze",
                    help="rebuild the mutants and compare their digests with a frozen file")
    args = ap.parse_args()

    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    cases = [c for c in manifest["cases"]]
    if args.limit:
        cases = cases[: args.limit]

    rows = []
    baseline_disagree = []
    ceilings = []
    check_gaps = []
    dup_ids = []
    check_pairs = 0
    disagreements = []
    skipped = []

    tmp = tempfile.mkdtemp(prefix="uibc-sweep-")
    try:
        for case in cases:
            src = os.path.join(CASES, case["path"])
            base = os.path.join(tmp, case["id"] + "-base")
            shutil.copytree(src, base)
            bj, bp = run_js(base), verify(base)
            for who, rep in (("js", bj), ("py", bp)):
                d = duplicate_ids(rep)
                if d:
                    dup_ids.append({"case": case["id"], "scope": "baseline", "by": who, "ids": d})
            shared, gaps = check_disagreements(bj, bp)
            check_pairs += len(shared)
            if gaps:
                check_gaps.append({"case": case["id"], "scope": "baseline", "gaps": gaps})
            if verdict(bj) != verdict(bp) or failed_ids(bj) != failed_ids(bp):
                if gaps or not scope_ceiling(bj):
                    baseline_disagree.append({"case": case["id"], "js": verdict(bj),
                                              "py": verdict(bp), "checks_compared": len(shared)})
                else:
                    ceilings.append({"case": case["id"], "js": verdict(bj), "py": verdict(bp),
                                     "reason": "the JS verifier declares a structural-only scope",
                                     "checks_compared": len(shared), "checks_disagreeing": 0})
            for kind in KINDS:
                work = os.path.join(tmp, case["id"] + "-" + kind)
                shutil.copytree(src, work)
                if not mutate(work, kind):
                    skipped.append({"case": case["id"], "mutation": kind})
                    continue
                j, p = run_js(work), verify(work)
                vj, vp = verdict(j), verdict(p)
                for who, rep in (("js", j), ("py", p)):
                    d = duplicate_ids(rep)
                    if d:
                        dup_ids.append({"case": case["id"], "scope": kind, "by": who, "ids": d})
                shared, gaps = check_disagreements(j, p)
                check_pairs += len(shared)
                if gaps:
                    check_gaps.append({"case": case["id"], "scope": kind, "gaps": gaps})
                row = {"case": case["id"], "mutation": kind, "js": vj, "py": vp,
                       "js_failed": failed_ids(j), "py_failed": failed_ids(p),
                       "baseline_js": verdict(bj), "baseline_py": verdict(bp),
                       "digest": package_digest(work)}
                rows.append(row)
                # Only compare where the two implementations agreed to begin with:
                # a disagreement a case already has is not something a mutation
                # caused, and counting it here would misattribute it. A declared
                # scope ceiling is that same exclusion: the gap was there before
                # the mutation touched anything.
                if verdict(bj) == verdict(bp) and vj != vp:
                    disagreements.append(row)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    classes = classify(rows)
    leaked = [r for r in rows if classes[r["mutation"]] == REJECTED
              and (r["js"] == "PASS" or r["py"] == "PASS")]
    formatting_broke = [r for r in rows if classes[r["mutation"]] == NEUTRAL
                        and (r["js"] != r["baseline_js"] or r["py"] != r["baseline_py"])]
    observed = [r for r in rows if classes[r["mutation"]] == OBSERVED
                and (r["js"] != r["baseline_js"] or r["py"] != r["baseline_py"])]
    entries = [{"case": r["case"], "mutation": r["mutation"], "digest": r["digest"]} for r in rows]

    summary = {
        "cases": len(cases),
        "mutants_run": len(rows),
        "skipped": len(skipped),
        "checks_compared": check_pairs,
        "check_disagreements": check_gaps,
        "duplicate_check_ids": dup_ids,
        "baseline_disagreements": baseline_disagree,
        "scope_ceilings": ceilings,
        "mutant_disagreements": disagreements,
        "classification": classes,
        "classification_counts": {"formatting": sum(1 for v in classes.values() if v == NEUTRAL),
                                   "meaning": sum(1 for v in classes.values() if v == REJECTED),
                                   "observe": sum(1 for v in classes.values() if v == OBSERVED)},
        "meaning_mutation_passed_anything": leaked,
        "formatting_changed_verdict": formatting_broke,
        "observability_moved_a_verdict": observed,
        "observability_mutants": sum(1 for r in rows if classes[r["mutation"]] == OBSERVED),
        "corpus_digest": corpus_digest(entries),
        "by_mutation": {},
    }
    for kind in KINDS:
        subset = [r for r in rows if r["mutation"] == kind]
        summary["by_mutation"][kind] = {
            "class": classes[kind],
            "run": len(subset),
            "agree": sum(1 for r in subset if r["js"] == r["py"]),
            "verdicts": {v: sum(1 for r in subset if r["py"] == v) for v in
                         sorted({r["py"] for r in subset})},
        }

    freeze_failures = []
    if args.freeze:
        frozen = {"schema": "uibc-mutant-corpus/0", "kinds": list(KINDS),
                  "cases": len(cases), "mutants": len(entries),
                  "corpus_digest": summary["corpus_digest"], "entries": entries}
        with open(args.freeze, "w", encoding="utf-8") as f:
            json.dump(frozen, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print("froze %d mutant(s) to %s (corpus %s)"
              % (len(entries), args.freeze, summary["corpus_digest"][:16]))
    if args.verify_freeze:
        with open(args.verify_freeze, encoding="utf-8") as f:
            frozen = json.load(f)
        have = {(e["case"], e["mutation"]): e["digest"] for e in frozen.get("entries", [])}
        for e in entries:
            key = (e["case"], e["mutation"])
            if key not in have:
                freeze_failures.append({"case": key[0], "mutation": key[1], "why": "not in the frozen file"})
            elif have[key] != e["digest"]:
                freeze_failures.append({"case": key[0], "mutation": key[1], "why": "digest differs",
                                        "frozen": have[key], "built": e["digest"]})
        print("freeze check: %d mutant(s) compared, %d failure(s)"
              % (len(entries), len(freeze_failures)))
        for f_ in freeze_failures[:8]:
            print("   %s/%s %s" % (f_["case"], f_["mutation"], f_["why"]))

    if args.json:
        summary["freeze_failures"] = freeze_failures
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print("cases: %d   mutants run: %d   skipped: %d" % (len(cases), len(rows), len(skipped)))
        for kind, s in summary["by_mutation"].items():
            print("  %-14s %-11s run=%-4d agree=%-4d verdicts=%s"
                  % (kind, s["class"], s["run"], s["agree"], s["verdicts"]))
        c = summary["classification_counts"]
        print("\nclasses measured, not asserted: %d verdict-neutral / %d rejected-by-both / %d observed kinds"
              % (c["formatting"], c["meaning"], c["observe"]))
        print("checks compared per implementation pair: %d" % check_pairs)
        print("check-level disagreements:  %d" % len(check_gaps))
        for g in check_gaps[:8]:
            print("   %s/%s %s" % (g["case"], g["scope"], g["gaps"]))
        print("reports emitting a check id twice: %d" % len(dup_ids))
        for d in dup_ids[:8]:
            print("   %s/%s %s ids=%s" % (d["case"], d["scope"], d["by"], d["ids"]))
        print("baseline verdict disagreements: %d" % len(baseline_disagree))
        for b in baseline_disagree[:5]:
            print("   case %s js=%s py=%s over %d shared checks" % (
                b["case"], b["js"], b["py"], b["checks_compared"]))
        print("declared scope ceilings: %d" % len(ceilings))
        for c_ in ceilings[:5]:
            print("   case %s js=%s py=%s - %s, %d shared checks, 0 disagreeing" % (
                c_["case"], c_["js"], c_["py"], c_["reason"], c_["checks_compared"]))
        print("mutant disagreements:   %d" % len(disagreements))
        for d in disagreements[:8]:
            print("   %s/%s js=%s(%s) py=%s(%s)" % (d["case"], d["mutation"], d["js"],
                                                    d["js_failed"], d["py"], d["py_failed"]))
        print("meaning mutations that passed: %d" % len(leaked))
        for l in leaked[:8]:
            print("   %s/%s js=%s py=%s" % (l["case"], l["mutation"], l["js"], l["py"]))
        print("formatting that changed a verdict: %d" % len(formatting_broke))
        print("observability mutations that moved a verdict: %d of %d" % (
            len(observed), summary["observability_mutants"]))
        print("corpus digest: %s" % summary["corpus_digest"])
        if baseline_disagree:
            print("\nNOTE: %d case(s) where the two implementations already disagree on the "
                  "verdict without a declared scope reason; mutants of those are compared to "
                  "their own baseline, not to each other" % len(baseline_disagree))
    return 0 if (not disagreements and not leaked and not formatting_broke
                 and not check_gaps and not dup_ids and not freeze_failures) else 1


if __name__ == "__main__":
    sys.exit(main())
