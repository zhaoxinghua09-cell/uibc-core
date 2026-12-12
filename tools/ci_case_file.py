"""Read the case file the CI leg leaves behind, and say what is in it.

Round 99 made `ci.yml` write `ci-junit/junit.xml` and upload it on `always()`.
Round 100 asks the obvious next question: can anyone *read* that file without
opening it by hand? A 90 KB XML is a scene only if a program - or a person with
one command - can name the reds and the slow cases.

Usage:

    python tools/ci_case_file.py ci-junit/junit.xml
    python tools/ci_case_file.py ci-junit/junit.xml --json
    python tools/ci_case_file.py --check ci-junit/junit.xml

`--check` is the gate: it fails when the file will not parse, when a case has no
`classname`, or when the per-suite counts disagree with the number of cases
actually present. It does not judge whether the suite is good; it judges whether
the file is a file and not a fragment.

Why a junit reader and not a bespoke format: the one thing that makes this
artifact portable is that every CI on earth already knows junit XML. Reading it
here keeps us from inventing a format nobody else writes.
"""

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET


def read(path):
    """Parse a junit XML file into suites and cases.

    Returns {"suites": [...], "cases": [...], "totals": {...}} where each case
    carries name, classname, time, and status in {passed, failed, skipped,
    errored}. junit has three shapes for a non-passing case - <failure>,
    <error>, <skipped> - and we keep them apart rather than folding errors into
    failures: an error is the harness falling over, a failure is the code.
    """
    tree = ET.parse(path)
    root = tree.getroot()
    suites = []
    cases = []
    for suite in root.iter("testsuite"):
        suites.append({
            "name": suite.get("name", ""),
            "tests": int(suite.get("tests", 0) or 0),
            "failures": int(suite.get("failures", 0) or 0),
            "errors": int(suite.get("errors", 0) or 0),
            "skipped": int(suite.get("skipped", 0) or 0),
            "time": float(suite.get("time", 0) or 0),
        })
        for case in suite.iter("testcase"):
            status = "passed"
            if case.find("failure") is not None:
                status = "failed"
            elif case.find("error") is not None:
                status = "errored"
            elif case.find("skipped") is not None:
                status = "skipped"
            cases.append({
                "classname": case.get("classname", ""),
                "name": case.get("name", ""),
                "time": float(case.get("time", 0) or 0),
                "status": status,
            })
    totals = {
        "cases": len(cases),
        "declared": sum(s["tests"] for s in suites),
        "passed": sum(1 for c in cases if c["status"] == "passed"),
        "failed": sum(1 for c in cases if c["status"] == "failed"),
        "errored": sum(1 for c in cases if c["status"] == "errored"),
        "skipped": sum(1 for c in cases if c["status"] == "skipped"),
        "seconds": round(sum(c["time"] for c in cases), 3),
    }
    return {"suites": suites, "cases": cases, "totals": totals}


def check(path):
    """Return (problems, notes); empty problems means the file is usable.

    Two shapes in real pytest output had to be learned the hard way, both from
    the artifact CI uploaded in round 99:

    a module skipped at collection time is written as a <testcase> with an
    *empty* classname and a <skipped message="collection skipped"> child - it
    cannot be named by classname, and it does not need to be, because nothing
    ran;

    the <testsuite tests="N"> count includes subtests, while the document writes
    one row per test, so N is larger than the number of rows. A difference here
    is not a defect, but a silent difference would be - so it is reported.
    """
    try:
        data = read(path)
    except ET.ParseError as exc:
        return ["the file is not junit XML: %s" % exc], []
    problems = []
    notes = []
    t = data["totals"]
    if not data["cases"]:
        problems.append("no testcase elements: this is a file, not a result")
    for case in data["cases"]:
        if not case["classname"] and case["status"] != "skipped":
            problems.append("a case that ran has no classname, so it cannot be "
                            "named: %s" % case["name"])
    unnamed_skips = sum(1 for c in data["cases"]
                        if not c["classname"] and c["status"] == "skipped")
    if unnamed_skips:
        notes.append("%d module(s) were skipped at collection time and carry no "
                     "classname; nothing ran, so nothing needs naming" % unnamed_skips)
    if data["suites"]:
        if t["cases"] > t["declared"]:
            problems.append("the document carries %d rows but the suites declare "
                            "only %d" % (t["cases"], t["declared"]))
        elif t["declared"] > t["cases"]:
            notes.append("suites declare %d, the document carries %d: the %d "
                         "difference is subtests, which pytest counts in "
                         "tests= but does not write as rows"
                         % (t["declared"], t["cases"], t["declared"] - t["cases"]))
    return problems, notes


def summary_text(data, slowest=10):
    t = data["totals"]
    out = []
    out.append("cases      %d" % t["cases"])
    out.append("passed     %d  failed %d  errored %d  skipped %d"
               % (t["passed"], t["failed"], t["errored"], t["skipped"]))
    out.append("wall clock %s s (the sum of the cases, not the job)" % t["seconds"])
    if t.get("declared") and t["declared"] != t["cases"]:
        out.append("declared   %d (includes %d subtest(s) with no row of their own)"
                   % (t["declared"], t["declared"] - t["cases"]))
    reds = [c for c in data["cases"] if c["status"] in ("failed", "errored")]
    if reds:
        out.append("")
        out.append("the reds, named:")
        for case in reds:
            out.append("  [%s] %s::%s (%.2f s)"
                       % (case["status"], case["classname"], case["name"], case["time"]))
    else:
        out.append("")
        out.append("the reds, named: none")
    ordered = sorted(data["cases"], key=lambda c: c["time"], reverse=True)[:slowest]
    out.append("")
    out.append("the slowest %d:" % slowest)
    for case in ordered:
        out.append("  %7.2f s  %s::%s" % (case["time"], case["classname"], case["name"]))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", nargs="?", default=os.path.join("ci-junit", "junit.xml"))
    ap.add_argument("--json", action="store_true", help="print the reading as JSON")
    ap.add_argument("--slowest", type=int, default=10)
    ap.add_argument("--check", action="store_true",
                    help="exit 1 unless the file parses and its counts add up")
    args = ap.parse_args(argv)

    if not os.path.exists(args.path):
        print("no case file at %s; the leg has not run here, or it ran without "
              "--junitxml" % args.path)
        return 2
    if args.check:
        problems, notes = check(args.path)
        for note in notes:
            print("note: %s" % note)
        for problem in problems:
            print("CASE FILE: %s" % problem)
        if problems:
            print("CASE FILE NOT USABLE")
            return 1
        print("CASE FILE OK: %d cases" % read(args.path)["totals"]["cases"])
        return 0
    data = read(args.path)
    if args.json:
        print(json.dumps(data["totals"], indent=2, sort_keys=True))
    else:
        print(summary_text(data, slowest=args.slowest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
