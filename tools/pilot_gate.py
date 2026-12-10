"""Check the trial, pilot and operations records (order 20, v29).

    python tools/pilot_gate.py --check     # validate, then say what is missing
    python tools/pilot_gate.py --write     # also render docs/PILOTS.md and the report
    python tools/pilot_gate.py --require-pilot   # exit 1 unless a real pilot exists

`--check` exits 0 when the record is *internally honest* -- every trial has its
five facts, no pilot claims to be complete while a field is blank, every
operations answer points at a file that exists. It does not exit 0 because a
pilot exists: today none does, and the verdict says so. `--require-pilot` is
the acceptance switch, and it fails, which is the correct reading.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core import adoption as A  # noqa: E402
from uibc_core import pilot as P  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRIALS = os.path.join(HERE, "governance", "trials.json")
PILOTS = os.path.join(HERE, "governance", "pilots.json")
OPS = os.path.join(HERE, "governance", "operations.json")
REPORT = os.path.join(HERE, "governance", "pilot-report.json")
PAGE = os.path.join(HERE, "docs", "PILOTS.md")
LEDGER = os.path.join(HERE, "governance", "adoption.json")

# A field is only an answer when it names something a stranger can open. Short
# prose ("v", "none") is left alone; anything shaped like a path has to exist.
REFERENCE_FIELDS = ("deployment_record", "risk_assessment", "test_and_run_log",
                    "exit_and_erasure", "migration_note", "backup_and_restore")

PATH_SUFFIXES = (".md", ".json", ".txt", ".log", ".pdf", ".html")


def looks_like_a_path(value):
    if not isinstance(value, str) or not value:
        return False
    return ("/" in value or "\\" in value) or value.lower().endswith(PATH_SUFFIXES)


def load(path, key):
    with open(path, encoding="utf-8") as f:
        return json.load(f).get(key, [])


def load_ops():
    with open(OPS, encoding="utf-8") as f:
        return json.load(f).get("releases", {})


def check(repo=HERE, verbose=True):
    problems = []
    trials = load(TRIALS, "trials")
    pilots = load(PILOTS, "pilots")
    releases = load_ops()

    for i, t in enumerate(trials):
        missing = P.gaps(P.TRIAL_FIELDS + ("who",), t)
        if missing:
            problems.append("trial[%d] missing: %s" % (i, ", ".join(missing)))
        if t.get("kind") not in P.TRIAL_KINDS:
            problems.append("trial[%d] has an unknown kind: %r" % (i, t.get("kind")))

    for p in pilots:
        gaps = P.gaps(P.PILOT_FIELDS, p)
        if gaps:
            problems.append("pilot %s missing: %s" % (p.get("name"), ", ".join(gaps)))
        for field in P.PILOT_FIELDS:
            value = p.get(field)
            if field in REFERENCE_FIELDS and looks_like_a_path(value):
                if not os.path.exists(os.path.join(repo, value)):
                    problems.append("pilot %s: %s points at %s, which is not here"
                                    % (p.get("name"), field, value))

    for version, r in releases.items():
        gaps = P.gaps(P.OPERATIONS_FIELDS, r)
        if gaps:
            problems.append("release %s missing: %s" % (version, ", ".join(gaps)))
        for field in ("migration_note", "backup_and_restore"):
            value = r.get(field)
            if looks_like_a_path(value):
                if not os.path.exists(os.path.join(repo, value)):
                    problems.append("release %s: %s points at %s, which is not here"
                                    % (version, field, value))

    v = P.verdict(pilots)
    independent = P.independence(trials)
    with open(LEDGER, encoding="utf-8") as f:
        ledger = A.metrics_from_ledger(json.load(f))
    adoption_line = A.summarise(ledger)
    if independent and not trials:
        problems.append("independent trials counted without any trial")
    state = v["state"]
    summary = P.summarise(trials, pilots, {k: {"complete": not P.gaps(P.OPERATIONS_FIELDS, r)}
                                           for k, r in releases.items()})
    verdict = "FAIL" if problems else "OK"
    line = "PILOT %s: %s, independent_trials=%d%s" % (
        verdict, summary.replace("PILOT %s: " % state, ""), independent,
        "" if not problems else ", %d problem(s)" % len(problems))
    rep = {
        "kind": "uibc-pilot-report-v0",
        "verdict": verdict,
        "state": state,
        "independent_trials": independent,
        "summary": summary,
        "problems": problems,
        "trials": len(trials),
        "pilots": len(pilots),
        "releases": sorted(releases),
        "reasons": v["reasons"],
        "adoption": adoption_line,
        "adoption_verdict": A.verdict(ledger),
    }
    if verbose:
        for problem in problems:
            print("FINDING %s" % problem)
        for reason in v["reasons"]:
            print("FINDING %s" % reason)
        print(line)
        print(adoption_line)
    return (0 if not problems else 1), rep


def render(rep):
    lines = [
        "# Trials, pilots and release operations",
        "",
        "Generated by `python tools/pilot_gate.py --write`. Order 20 asks for real",
        "users, production pilots and a standing operations duty. This page records",
        "what exists, which today is nothing but the shape and one release's answers.",
        "",
        "Verdict: **%s** (%s)." % (rep["verdict"], rep["state"]),
        "",
        "| what | count |",
        "|---|---|",
        "| trial records | %d |" % rep["trials"],
        "| of which by a non-maintainer | %d |" % rep["independent_trials"],
        "| production pilots | %d |" % rep["pilots"],
        "| releases with all seven answers | %d |" % len(rep["releases"]),
        "",
        "A pilot needs nine facts before it is a pilot (order 20, section 3).",
        "None of them may be a test-environment result: a staging pass is not",
        "production safety.",
        "",
    ]
    for reason in rep["reasons"]:
        lines.append("- %s" % reason)
    with open(PAGE, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--require-pilot", action="store_true")
    args = ap.parse_args(argv)
    code, rep = check()
    if args.write:
        with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
            json.dump(rep, f, indent=2, ensure_ascii=False)
            f.write("\n")
        render(rep)
        print("written: %s %s" % (os.path.relpath(REPORT, HERE), os.path.relpath(PAGE, HERE)))
    if args.require_pilot and rep["state"] != P.PILOT_READY:
        print("REFUSING: no complete production pilot (state %s)" % rep["state"])
        return 1
    return code


if __name__ == "__main__":
    raise SystemExit(main())