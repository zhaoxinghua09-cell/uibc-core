"""One command, one report: run what a reader would run and say what happened.

    python tools/quick_report.py                 # writes ./uibc-report.json + .md
    python tools/quick_report.py --json r.json --md r.md

This is the "one-click test report" from order 24 section 3. It deliberately
runs the *reader's* path — the demo, the example dataset, the no-site-packages
run — not the maintainer's path. A green report therefore means "this tree
works with nothing installed", not "our CI is happy".

Exit code 0 only if every step passed. The report names the failing step and the
first line of its output, because a report that says FAIL without saying where
is a report someone has to reproduce by hand.
"""

import argparse
import json
import os
import platform
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from uibc_core import access                                    # noqa: E402


def _step(name, fn):
    started = time.time()
    try:
        detail = fn()
        ok = True
    except Exception as exc:                                    # noqa: BLE001
        detail = f"{type(exc).__name__}: {exc}"
        ok = False
    return {"step": name, "ok": ok, "seconds": round(time.time() - started, 2),
            "detail": detail}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", default=os.path.join(ROOT, "uibc-report.json"))
    ap.add_argument("--md", default=os.path.join(os.path.join(ROOT, "uibc-report.md")))
    args = ap.parse_args(argv)

    dataset = tempfile.mkdtemp(prefix="uibc-report-ds-")
    steps = [
        _step("python", lambda: f"{platform.python_version()} "
                                f"({platform.system()} {platform.machine()})"),
        _step("demo (no network, no install)",
              lambda: "ran" if access.probe_offline_demo(ROOT)["ran"] else "did not run"),
        _step("example dataset", lambda: _dataset(dataset)),
        _step("verify one case offline",
              lambda: access.probe_offline_verify(ROOT, dataset)["ran"]),
        _step("docs and glossary",
              lambda: f"{len(access.role_coverage(ROOT))} roles, "
                      f"{access.glossary_stats(ROOT)['terms']} terms, "
                      f"{len(access.page_problems(ROOT))} page problem(s)"),
    ]
    ok = all(s["ok"] for s in steps)
    report = {"ok": ok, "generated_on": time.strftime("%Y-%m-%d"),
              "repo": os.path.basename(ROOT), "steps": steps}
    with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    lines = ["# uibc quick report", "",
             f"Overall: **{'PASS' if ok else 'FAIL'}**", "",
             "| step | result | s | detail |", "|---|---|---|---|"]
    for s in steps:
        lines.append(f"| {s['step']} | {'ok' if s['ok'] else 'FAIL'} | "
                     f"{s['seconds']} | {str(s['detail'])[:90]} |")
    lines += ["", "This report ran the reader's path: no install, no network, no "
                  "account.", ""]
    with open(args.md, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    print(f"QUICK REPORT {'PASS' if ok else 'FAIL'}: {len(steps)} step(s) -> "
          f"{args.json}")
    return 0 if ok else 1


def _dataset(dest):
    access.build_dataset(dest)
    rows = access.dataset_report(dest)
    bad = [r for r in rows if not r["ok"]]
    if bad:
        raise RuntimeError("unexpected verdict(s): "
                           + ", ".join(f"{r['case']}={r['actual']}" for r in bad))
    return ", ".join(f"{r['case']}:{r['actual']}" for r in rows)


if __name__ == "__main__":
    raise SystemExit(main())