"""One command that runs the whole chain, so a stranger does not have to know the order.

Every rule added over the last rounds lives in its own tool, and each of them can be
green on its own while the chain as a whole is wrong: the slot trusts an arrival log,
the formula trusts the slot, the standing page trusts the formula. This runs them in
dependency order and prints one verdict.

    python tools/trust_check.py --all          # run every step, exit 1 if any is red
    python tools/trust_check.py --write|--check # record what this machine saw

The page it writes is a report of a run, not a proof: it says which steps passed here
and on which interpreter, and it deliberately stores no timings - a reading that
changes every run cannot be compared between machines.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "trust-check.json"
PAGE = ROOT / "docs" / "TRUST-CHECK.md"

STEPS = (
    ("bundle", "tools/outsider_bundle.py"),
    ("arrivals", "tools/record_arrival.py"),
    ("third_clock", "tools/arrival_third_clock.py"),
    ("slot", "tools/independent_run_slot.py"),
    ("loop", "tools/outsider_loop.py"),
    ("formula", "tools/standing_formula.py"),
    ("channels", "tools/mail_channel.py"),
    ("standing", "tools/our_standing.py"),
)


def run_step(name: str, script: str) -> dict:
    proc = subprocess.run([sys.executable, script, "--check"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    last = (proc.stdout.strip().splitlines() or [""])[-1]
    ok = proc.returncode == 0
    # Exit 3 is this repository's own "cannot judge here" (BUNDLE BLOCKED, INDEX
    # BLOCKED, a missing library). A step that could not read the bytes did not find
    # them wrong, so it must not be counted as red. Measured on bare 3.11 and 3.13
    # interpreters that lack `cryptography`.
    blocked = proc.returncode == 3
    return {"step": name, "ok": ok, "blocked": blocked, "line": last,
            "why_not": "" if ok else ((proc.stderr.strip().splitlines() or [last])[-1][:200])}


def run_all() -> dict:
    rows = [run_step(name, script) for name, script in STEPS]
    failed = [r["step"] for r in rows if not r["ok"] and not r.get("blocked")]
    blocked = [r["step"] for r in rows if r.get("blocked")]
    if failed:
        verdict = "red: " + ", ".join(failed)
    elif blocked:
        verdict = "blocked: " + ", ".join(blocked) + " (could not judge here)"
    else:
        verdict = "all steps agree"
    return {
        "schema": "uibc-trust-check/1",
        "steps": rows,
        "failed": failed,
        "blocked": blocked,
        "verdict": verdict,
        "pass": not failed and not blocked,
        "what_this_is": ("the chain run in dependency order on one machine: bundle, arrivals, "
                         "the provider window, the slot, the loop, the formula, the two channels, "
                         "the standing page"),
        "limit": ("green here means the steps agree with each other on this interpreter; it does "
                  "not mean a stranger ran anything, and independent_party_runs stays 0"),
    }


def render_md(doc: dict) -> str:
    out = ["# One command, the whole chain", ""]
    out.append("Each rule lives in its own tool, and each can be green alone while the chain is "
               "wrong. This runs them in order and prints one verdict. Run it yourself:")
    out.append("")
    out.append("```")
    out.append("python tools/trust_check.py --all")
    out.append("```")
    out.append("")
    out.append("| step | what it guards | verdict |")
    out.append("|---|---|---|")
    guards = {
        "bundle": "the shipped zip still unpacks and its own verify.py still answers both cases",
        "arrivals": "every receipt on disk has an arrival, and every arrival has a receipt",
        "third_clock": "arrivals recorded through a pull request sit inside its window",
        "slot": "shape, challenge, times and window rule, all in one place",
        "loop": "the bundle's own output fed to the slot, as a subprocess",
        "formula": "counted = accepted ∧ bracketed ∧ not ours, recomputed from the files",
        "channels": "pull-request runs and mail runs are two numbers, never summed",
        "standing": "the standing page prints a count the formula supports",
    }
    for row in doc["steps"]:
        out.append("| %s | %s | **%s** |" % (row["step"], guards.get(row["step"], "-"),
                                             "ok" if row["ok"] else
                                             ("blocked" if row.get("blocked") else "RED")))
    out.append("")
    out.append("Verdict: **%s**." % doc["verdict"])
    out.append("")
    out.append(doc["what_this_is"] + ".")
    out.append("")
    out.append(doc["limit"] + ".")
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true",
                    help="print the reading as JSON instead of one line, for trust_matrix.py")
    args = ap.parse_args()
    doc = run_all() if (args.all or args.write or args.check) else None
    if doc is None:
        print("usage: --all | --write | --check")
        return 2
    if args.write:
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: trust-check.json, TRUST-CHECK.md (%s)" % doc["verdict"])
        return 0 if doc["pass"] else 1
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ok = doc["pass"]
        ok = ok and READING.is_file() and READING.read_text(encoding="utf-8") == fresh
        ok = ok and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        print("TRUST %s (%s)" % ("OK" if ok else "FAIL", doc["verdict"]))
        return 0 if ok else 1
    if args.json:
        print(json.dumps(doc, ensure_ascii=False, sort_keys=True))
    else:
        print("TRUST %s (%s)" % ("OK" if doc["pass"] else "FAIL", doc["verdict"]))
    return 0 if doc["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
