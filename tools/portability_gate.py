#!/usr/bin/env python3
"""Write, or check, the portability pack of execution order 22.

    python tools/portability_gate.py                 # rewrite the bundle, the report and the page
    python tools/portability_gate.py --check         # 0 matches the tree, 1 stale, 3 a source is gone
    python tools/portability_gate.py --require-ok    # 2 unless every criterion is MET

The bundle is dated by its sources, not by the clock, so `--check` can compare bytes
and mean it. A bundle stamped with `now()` would differ between two people exporting
the same commit -- and an export you cannot re-derive is an export you have to trust.

Nothing here is allowed to turn a gap into a green line. Six criteria, six answers;
`--require-ok` refuses while any of them is not MET, including the two that are about
people rather than code (a third party parses the export, a second organisation runs
a second implementation).
"""

import argparse
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core import portability as port  # noqa: E402

BUNDLE = os.path.join("governance", "export-bundle.json")
REPORT = os.path.join("governance", "portability-report.json")
PAGE = os.path.join("docs", "PORTABILITY.md")
HIST = os.path.join("governance", "portability-history.json")


def _dump(path, obj):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n")


def _load(path):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def build(root="."):
    bundle = port.export_bundle(root)
    problems = port.verify_bundle(bundle)
    rehearsal = port.rehearse_export(root)
    # The bundle is written before the criteria are judged: several of them name
    # `governance/export-bundle.json` as their evidence, and judging first made the
    # first run disagree with the second -- a gate that changes its own reading by
    # writing the file it reads.
    _dump(os.path.join(root, BUNDLE), bundle)
    bundle_path = os.path.join(root, BUNDLE)
    readers = port.independent_readers(bundle_path, root)
    restore = rehearse_import(bundle)
    subs = port.substitution_matrix(root)
    exits = port.exit_scenarios(root)
    sec = port.exit_security(root)
    exit_archive = port.archive_probe(root)
    own_lifecycle = port.lifecycle_probe(root)
    acc = port.acceptance(root, bundle, subs, exits, sec, rehearsal, readers,
                          exit_archive=exit_archive, own_lifecycle=own_lifecycle)
    v = port.verdict(acc, bundle, subs)

    indep = port.independent_implementations(root)
    report = {
        "schema": "uibc-portability-report/1",
        "as_of": bundle["generated_at"],
        "bundle_digest": bundle["bundle_digest"],
        "kinds": {k: {"label": s["label"], "count": s["count"],
                      "absent": s["absent"], "format": s["format"]}
                  for k, s in bundle["kinds"].items()},
        "rehearsal": rehearsal,
        "independent_readers": readers,
        "import_rehearsal": restore,
        "exit_archive": exit_archive,
        "own_lifecycle": own_lifecycle,
        "hygiene": port.hygiene(bundle),
        "verify_problems": problems,
        "substitution": subs,
        "independent_implementations": indep,
        "exit_scenarios": exits,
        "exit_security": sec,
        "acceptance": acc,
        "verdict": v,
        "note": ("Order 22 section 8: infrastructure that only lets people in is not "
                 "open. A criterion is MET only when the thing it names has happened; "
                 "two of the six depend on people outside this repository and say so."),
    }
    _append_history(root, report)
    _dump(os.path.join(root, REPORT), report)
    _page(os.path.join(root, PAGE), report)
    return report


def rehearse_import(bundle):
    """Empty directory, bundle only, no repository: how much comes back?

    `port.import_bundle(..., apply=True)` writes every embedded entry and reports
    what it could not bring. The point is the *count*: if a restore of the bundle
    into an empty tree leaves kinds behind, a receiver gets a tree that looks
    complete and is not."""
    import tempfile
    tmp = tempfile.mkdtemp(prefix="uibc-import-")
    plan = port.import_bundle(bundle, tmp, apply=True)
    restored = 0
    for row in plan["plan"]:
        if row["action"] == "create" and os.path.exists(os.path.join(tmp, row["path"])):
            restored += 1
    return {
        "files_restored": restored,
        "created": plan["counts"]["create"],
        "unavailable": plan["counts"]["unavailable"],
        "conflicts": plan["counts"]["conflict"],
        "ok": plan["ok"],
        "into_empty_directory": True,
        "operator": "same operator (UIBC); a restore we performed, not a takeover",
    }


def _append_history(root, report):
    """One point per run whose readings changed. Same rule as the observability log:
    a history that grows on every run is a diff nobody reads."""
    path = os.path.join(root, HIST)
    hist = _load(path) if os.path.exists(path) else {"schema": "uibc-portability-history/1",
                                                     "points": []}
    point = {
        "as_of": report["as_of"],
        "files": sum(k["count"] for k in report["kinds"].values()),
        "absent_kinds": sum(1 for k in report["kinds"].values() if k["absent"]),
        "not_substitutable": sum(1 for s in report["substitution"].values()
                                 if s["state"] != "MET"),
        "independent": report["independent_implementations"]["count"],
        "state": report["verdict"]["state"],
    }
    pts = hist.setdefault("points", [])
    keys = ("files", "absent_kinds", "not_substitutable", "independent", "state")
    if pts and all(pts[-1].get(k) == point.get(k) for k in keys):
        return
    pts.append(point)
    _dump(path, hist)


def _page(path, r):
    v = r["verdict"]
    L = ["# Leaving: exit, portability and substitutability", ""]
    L.append("Generated by `tools/portability_gate.py` from the tree. Regenerate rather "
             "than edit: `--check` compares this page with its sources on every push.")
    L.append("")
    L.append("## Verdict")
    L.append("")
    L.append(f"**{v['state']}** — "
             f"{sum(1 for s in v['criteria'].values() if s == 'MET')} "
             f"of {len(v['criteria'])} acceptance criteria MET, "
             f"{sum(1 for s in v['criteria'].values() if s == 'PARTIAL')} "
             f"PARTIAL, {sum(1 for s in v['criteria'].values() if s == 'NOT_MET')} "
             f"NOT_MET; {v['components_not_substitutable']} of {len(r['substitution'])} "
             f"components cannot yet be replaced.")
    L.append("")
    L.append(f"There is no composite score. {len(v['criteria'])} questions, "
             f"{len(v['criteria'])} answers; a percentage would let the "
             f"{sum(1 for s in v['criteria'].values() if s == 'NOT_MET')} NOT_MET "
             f"one(s) disappear.")
    L.append("")
    L.append("## What leaves with the data")
    L.append("")
    L.append("| kind | files | absent sources | format |")
    L.append("|---|---:|---|---|")
    for k, s in r["kinds"].items():
        L.append(f"| {k} | {s['count']} | {', '.join(s['absent']) or '—'} | {s['format']} |")
    L.append("")
    L.append(f"The bundle carries **{r['rehearsal']['files']} files** in "
             f"**{r['rehearsal']['bytes']} bytes**, "
             f"{r['rehearsal']['embedded']} embedded verbatim and "
             f"{r['rehearsal']['not_embedded']} by reference. "
             f"Re-reading it without the repository: "
             f"**{'OK' if r['rehearsal']['reparsed_without_the_repository'] else 'FAILED'}** "
             f"— and that is our own dry run, which is not what section 7 asks for.")
    L.append("")
    L.append("## Reading the bundle without us")
    L.append("")
    rd = r.get("independent_readers") or {}
    if rd:
        L.append("| reader | language | passed |")
        L.append("|---|---|---|")
        for name, res in rd.get("readers", {}).items():
            state = ("yes" if res.get("ok") else "no") if res.get("ran") else "not run"
            L.append(f"| `tools/{'read_bundle.py' if name == 'python' else 'verify_bundle.mjs'}` "
                     f"| {name} | {state} |")
        L.append("")
        L.append(f"Agreement: **{rd.get('agreement')}**. Both readers use only their "
                 f"language's standard library, so a bundle can be checked on a machine "
                 f"that has never installed this package. It is still one operator "
                 f"running two programs — which is why the criterion above stays PARTIAL.")
        L.append("")
    L.append("## Taking the data back")
    L.append("")
    im = r.get("import_rehearsal") or {}
    if im:
        L.append(f"Restored **{im['files_restored']} files** into an empty directory "
                 f"from the bundle alone, {im['unavailable']} by reference only, "
                 f"{im['conflicts']} conflict(s). "
                 f"{'Clean.' if im['ok'] else 'Not clean — see the report.'} "
                 f"The receiving side refuses to overwrite a file whose digest differs: "
                 f"restoring an old bundle over newer work is how a takeover reverts a "
                 f"tree without anyone noticing.")
        L.append("")
    hy = r.get("hygiene")
    if hy:
        L.append(f"Scanned {hy['entries_scanned']} embedded entries for material that "
                 f"must not travel: **{hy['state']}**"
                 f"{'' if not hy['findings'] else ' — ' + '; '.join(hy['findings'])}. "
                 f"The rule comes from the Italian wallet's migration-object "
                 f"requirements: no private keys, no seed phrase, no device-bound "
                 f"attestation copy. An export is a copy a stranger may hold.")
        L.append("")
    L.append("## Substitutability")
    L.append("")
    L.append("| component | state | blocked by |")
    L.append("|---|---|---|")
    for comp, s in r["substitution"].items():
        L.append(f"| {comp} | **{s['state']}** | {', '.join(s['blocked_by']) or '—'} |")
    L.append("")
    L.append(f"Independent implementations that ran the conformance suite: "
             f"**{r['independent_implementations']['count']}**. "
             f"{'Organisations: ' + ', '.join(r['independent_implementations']['organisations']) if r['independent_implementations']['count'] else 'Every recorded reproduction is ours; a second machine of ours is not a second implementation.'}")
    L.append("")
    L.append("## Exit scenarios")
    L.append("")
    L.append("| scenario | state | rehearsed |")
    L.append("|---|---|---|")
    for key, s in r["exit_scenarios"].items():
        L.append(f"| {s['label']} | {s['state']} | {'yes' if s['rehearsed'] else 'no'} |")
    L.append("")
    L.append("## Exit security")
    L.append("")
    L.append("| item | state | note |")
    L.append("|---|---|---|")
    for k, s in r["exit_security"].items():
        L.append(f"| {k} | **{s['state']}** | {s['note']} |")
    L.append("")
    L.append("## Acceptance (order 22, section 7)")
    L.append("")
    L.append("| criterion | state | gap |")
    L.append("|---|---|---|")
    for k, s in r["acceptance"].items():
        L.append(f"| {s['question']} | **{s['state']}** | {s['gap']} |")
    L.append("")
    L.append("## What this page cannot claim")
    L.append("")
    L.append("- No outsider has parsed the bundle. The only reader so far is the "
             "function that wrote it.")
    L.append("- No second organisation has implemented a component. Until one does, "
             "`the official implementation is not the only viable one` is a design "
             "goal, not a fact.")
    L.append("- No component has been retired, so the deprecation route in "
             "`docs/DEPRECATION.md` is written and unexercised.")
    L.append("")
    L.append("History: see `governance/portability-history.json`; it grows only when a "
             "reading changes.")
    L.append("")
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))


def check(root="."):
    problems = []
    for rel in (BUNDLE, REPORT, PAGE):
        if not os.path.exists(os.path.join(root, rel)):
            problems.append(f"missing {rel}")
    if problems:
        print("PORTABILITY STALE: " + "; ".join(problems))
        return 1
    before = {rel: io.open(os.path.join(root, rel), encoding="utf-8").read()
              for rel in (BUNDLE, REPORT, PAGE)}
    hist = os.path.join(root, HIST)
    hist_before = io.open(hist, encoding="utf-8").read() if os.path.exists(hist) else None
    build(root)
    for rel in (BUNDLE, REPORT, PAGE):
        if io.open(os.path.join(root, rel), encoding="utf-8").read() != before[rel]:
            problems.append(f"{rel} does not match the tree")
    if hist_before is not None and io.open(hist, encoding="utf-8").read() != hist_before:
        problems.append(f"{HIST} was modified by --check")
    if problems:
        print("PORTABILITY STALE: " + "; ".join(problems))
        return 1
    r = _load(os.path.join(root, REPORT))
    print(summarise(r["verdict"]))
    return 0


def summarise(v):
    met = sum(1 for s in v["criteria"].values() if s == "MET")
    part = sum(1 for s in v["criteria"].values() if s == "PARTIAL")
    bad = sum(1 for s in v["criteria"].values() if s == "NOT_MET")
    return (f"PORTABILITY {v['state']}: {met} MET / {part} PARTIAL / {bad} NOT_MET, "
            f"{v['components_not_substitutable']} component(s) not yet replaceable, "
            f"absent sources: {v['absent_sources'] or 'none'}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if the committed pack no longer matches the tree")
    ap.add_argument("--require-ok", action="store_true",
                    help="exit 2 unless all six acceptance criteria are MET")
    ap.add_argument("--root", default=None,
                    help="read and write under this directory instead of the repository")
    ap.add_argument("--import", dest="import_path", default=None, metavar="BUNDLE",
                    help="verify a bundle written elsewhere and print the restore plan "
                         "(add --apply to write it; conflicts are never overwritten)")
    ap.add_argument("--apply", action="store_true",
                    help="with --import, actually create the missing files")
    ap.add_argument("--into", default=None,
                    help="with --import, restore under this directory "
                         "(defaults to the repository root)")
    args = ap.parse_args(argv)
    root = args.root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    if args.import_path:
        with io.open(args.import_path, encoding="utf-8") as fh:
            bundle = json.load(fh)
        plan = port.import_bundle(bundle, args.into or root, apply=args.apply)
        for row in plan["plan"]:
            if row["action"] != "identical":
                print(f"{row['action']:12} {row['path']}")
        print(f"IMPORT {'OK' if plan['ok'] else 'REFUSED'}: "
              f"{plan['counts']['create']} create, {plan['counts']['identical']} identical, "
              f"{plan['counts']['conflict']} conflict, "
              f"{plan['counts']['unavailable']} unavailable"
              f"{'' if args.apply else ' (dry run)'}")
        return 0 if plan["ok"] else 1

    if args.check:
        return check(root)
    report = build(root)
    print(summarise(report["verdict"]))
    if args.require_ok:
        if report["verdict"]["state"] != "MET":
            print("NOT OK: order 22 section 7 is not satisfied; see the gaps above.")
            return 2
        print("OK: every acceptance criterion is MET.")
    return 0


if __name__ == "__main__":
    sys.exit(main())