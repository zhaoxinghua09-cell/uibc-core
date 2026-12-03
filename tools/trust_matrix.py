"""Run the whole chain on every interpreter this machine has, and print one grid.

The chain is only worth something if it holds on more than the interpreter it was
written on: a 3.12-only green is a statement about my laptop. This runs
`trust_check.py --all` under each Python it can find and writes the grid.

A version that is not installed is printed as `not run` and is never counted as
green. A version that ran says only what it saw - this host, these eight steps -
and the page says so next to the grid instead of claiming a platform matrix.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "trust-matrix.json"
PAGE = ROOT / "docs" / "TRUST-MATRIX.md"
VERSIONS = ("3.10", "3.11", "3.12", "3.13")
STEP_NAMES = ("bundle", "arrivals", "third_clock", "slot", "loop", "formula",
              "channels", "standing")


def find_python(version: str, override: dict[str, str]) -> str | None:
    if version in override:
        return override[version]
    for name in ("python3." + version, "python" + version):
        exe = shutil.which(name)
        if exe:
            return exe
    # setup-python puts an interpreter on PATH as `python`, not as `python3.12`,
    # so a CI job found nothing and reported "not caught on " with an empty list -
    # measured in run 47114958311. The interpreter running this tool is a valid
    # answer when its version matches.
    me = "%d.%d" % (sys.version_info[0], sys.version_info[1])
    if me == version and sys.executable:
        return sys.executable
    return None


def run_one(exe: str) -> dict:
    proc = subprocess.run([exe, "tools/trust_check.py", "--all", "--json"], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    line = (proc.stdout.strip().splitlines() or [""])[-1]
    try:
        doc = json.loads(line)
    except ValueError:
        return {"ok": False, "line": "could not read a reading from " + exe[:0] + "this interpreter",
                "steps": [{"step": n, "ok": False} for n in STEP_NAMES]}
    steps = [{"step": r["step"], "ok": bool(r["ok"])} for r in doc.get("steps", [])]
    return {"ok": bool(doc.get("pass")), "line": doc.get("verdict", ""), "steps": steps}


def ci_matrix() -> dict:
    """The same four versions, as GitHub reports them for the pushed commit.

    This used to be hard-wired false with "the commits have not been pushed yet".
    They have been, so the field is read from docs/ci-observed.json, which is
    derived from the API's own answer by tools/ci_observed.py. When that reading
    is absent the field says so instead of guessing green.
    """
    src = ROOT / "docs" / "ci-observed.json"
    if not src.is_file():
        return {"versions": list(VERSIONS), "observed": False,
                "why": "no docs/ci-observed.json on this tree"}
    doc = json.loads(src.read_text(encoding="utf-8"))
    return {"versions": list(VERSIONS), "observed": True, "sha": doc.get("sha"),
            "green_on": doc.get("chain_green_on"), "red_on": doc.get("chain_red_on"),
            "where": "docs/ci-observed.json, derived by tools/ci_observed.py from GitHub "
                     "check-runs for the pushed commit"}


def build(override: dict[str, str], run: bool = True) -> dict:
    envs = []
    for version in VERSIONS:
        exe = find_python(version, override)
        if not exe:
            envs.append({"version": version, "ran": False, "why_not": "not installed on this host"})
            continue
        if not run:
            envs.append({"version": version, "ran": True, "ok": None, "steps": [],
                         "why_not": "not re-run"})
            continue
        r = run_one(exe)
        envs.append({"version": version, "ran": True, "ok": r["ok"],
                     "line": r["line"], "steps": r["steps"]})
    ran = [e for e in envs if e["ran"] and e["ok"] is not None]
    all_ok = bool(ran) and all(e["ok"] for e in ran)
    return {
        "schema": "uibc-trust-matrix/1",
        "versions": list(VERSIONS),
        "environments": envs,
        "ran_count": len(ran),
        "all_green": all_ok,
        "verdict": ("green on %d of %d versions here" % (len(ran), len(VERSIONS)) if all_ok
                    else "red on " + ", ".join(e["version"] for e in ran if not e["ok"])),
        "ci_matrix": ci_matrix(),
        "what_this_is": ("the chain run on each interpreter found on this host, one column per "
                         "version; a missing interpreter is printed as not run, never as green"),
        "limit": ("this is not four platforms. It is one host, four interpreters. No stranger has "
                  "run it, and independent_party_runs stays 0"),
    }


def render_md(doc: dict) -> str:
    lines = ["# The chain on every interpreter this host has", ""]
    lines.append("A green chain on one Python is a statement about one Python. This runs "
                 "`tools/trust_check.py --all` under each version below.")
    lines.append("")
    head = "| step | " + " | ".join("Python %s" % e["version"] for e in doc["environments"]) + " |"
    lines.append(head)
    lines.append("|---|" + "---|" * len(doc["environments"]))
    for name in STEP_NAMES:
        cells = []
        for e in doc["environments"]:
            if not e["ran"]:
                cells.append("not run")
            elif e.get("ok") is None:
                cells.append("-")
            else:
                s = next((x for x in e["steps"] if x["step"] == name), None)
                cells.append("ok" if s and s["ok"] else "RED")
        lines.append("| %s | %s |" % (name, " | ".join(cells)))
    lines.append("")
    lines.append("Verdict: **%s**." % doc["verdict"])
    lines.append("")
    lines.append(doc["what_this_is"] + ".")
    lines.append("")
    ci = doc.get("ci_matrix") or {}
    if ci.get("observed"):
        lines.append("In CI (`.github/workflows/ci.yml`, job `trust-chain`) the same command runs on "
                     "3.10, 3.11, 3.12 and 3.13, and GitHub reports it green on %s for commit `%s` "
                     "(%s). That is one reading of one commit, not a platform claim." % (
                         ", ".join(ci.get("green_on") or []) or "-", ci.get("sha", "-"),
                         ci.get("where", "-")))
    else:
        lines.append("In CI (`.github/workflows/ci.yml`, job `trust-chain`) the same command runs on "
                     "3.10, 3.11, 3.12 and 3.13. Those runs are not observed on this tree: %s." % (
                         ci.get("why", "no reading")))
    lines.append("")
    lines.append(doc["limit"] + ".")
    lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def parse_overrides(items: list[str]) -> dict[str, str]:
    out = {}
    for item in items or []:
        if "=" not in item:
            raise SystemExit("--python takes VERSION=PATH, got %r" % item)
        k, v = item.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--python", action="append", metavar="VERSION=PATH")
    args = ap.parse_args()
    overrides = parse_overrides(args.python)
    if not (args.all or args.write or args.check):
        print("usage: --all | --write | --check")
        return 2
    doc = build(overrides)
    if args.write:
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: trust-matrix.json, TRUST-MATRIX.md (%s)" % doc["verdict"])
        return 0 if doc["all_green"] else 1
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ok = doc["all_green"] and doc["ran_count"] >= 1
        ok = ok and READING.is_file() and READING.read_text(encoding="utf-8") == fresh
        ok = ok and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        print("MATRIX %s (%s)" % ("OK" if ok else "FAIL", doc["verdict"]))
        return 0 if ok else 1
    print("MATRIX %s (%s)" % ("OK" if doc["all_green"] else "FAIL", doc["verdict"]))
    return 0 if doc["all_green"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
