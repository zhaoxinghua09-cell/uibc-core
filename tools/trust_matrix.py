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
PIN = ROOT / "docs" / "py-pin.json"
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
    # A step that exited 3 could not read the bytes here (missing library). That is
    # not the same finding as a step that read them and disagreed, so this column
    # is neither green nor red: it is blocked.
    reasons = [{"step": r["step"], "line": r.get("line") or r.get("why_not") or ""}
               for r in doc.get("steps", []) if not r.get("ok")]
    return {"ok": bool(doc.get("pass")), "blocked": bool(doc.get("blocked")),
            "line": doc.get("verdict", ""), "steps": steps, "reasons": reasons}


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


def read_pin(path: Path = None) -> dict:
    """The set of interpreters this grid is allowed to be written on.

    Measured 2026-12-09: the same tree produced two different `docs/trust-matrix.json`
    on two hosts (CI reported three of four versions green, this machine four), and
    `docs/foreign-to-product.json` records that reading's `reading_sha256` - so the
    ledger inherited a fact about the runner. A grid that describes the machine cannot
    be a committed artefact unless the machine is declared. This file is the declaration.
    """
    src = Path(path) if path else PIN
    if not src.is_file():
        return {"versions": list(VERSIONS), "must_run": list(VERSIONS), "sha256": None,
                "why": "no pin on this tree; every version is required"}
    doc = json.loads(src.read_text(encoding="utf-8"))
    must = [str(v) for v in doc.get("must_run") or []]
    raw = src.read_bytes()
    import hashlib
    return {"versions": must or list(VERSIONS), "must_run": must or list(VERSIONS),
            "sha256": hashlib.sha256(raw).hexdigest(), "why": doc.get("why", ""),
            "schema": doc.get("schema")}


def pin_report(pin: dict, envs: list) -> dict:
    """Which pinned versions this host cannot run. Empty list means the grid may be written."""
    ran = {e["version"] for e in envs if e.get("ran")}
    blind = {e["version"] for e in envs if e.get("ran") and (e.get("blocked") or e.get("ok") is False)}
    absent = [v for v in pin["must_run"] if v not in ran]
    # A column that ran and could not read the bytes is the same answer to "may this
    # grid be written here?" as a column that is not installed: no. Otherwise two hosts
    # with the same four interpreters and different site-packages write different bytes,
    # which is the defect this pin exists to stop.
    cannot = [v for v in pin["must_run"] if v in ran and v in blind]
    return {"must_run": list(pin["must_run"]), "absent": absent, "cannot_judge": cannot,
            "sha256": pin.get("sha256"), "ok": not absent and not cannot}


def build(override: dict[str, str], run: bool = True, pin: dict = None) -> dict:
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
                     "blocked": r.get("blocked", False),
                     "line": r["line"], "steps": r["steps"],
                     "reasons": r.get("reasons", [])})
    ran = [e for e in envs if e["ran"] and e["ok"] is not None]
    red = [e["version"] for e in ran if not e["ok"] and not e.get("blocked")]
    blocked = [e["version"] for e in ran if e.get("blocked")]
    judged = [e for e in ran if e["ok"]]
    all_ok = bool(ran) and not red and not blocked
    if not ran:
        verdict = "not run on this host (no interpreter found)"
    elif all_ok:
        verdict = "green on %d of %d versions here" % (len(judged), len(VERSIONS))
    elif red:
        verdict = "red on " + ", ".join(red)
    else:
        # A blocked column used to say only "could not read the bytes here", which is
        # true and useless: the reader could not tell a missing library from a corrupt
        # fixture. Name the step and repeat its own sentence.
        why = []
        for e in ran:
            if e.get("blocked") and e.get("reasons"):
                why.append("%s on %s: %s" % (
                    e["reasons"][0]["step"], e["version"], e["reasons"][0]["line"]))
        named = "; ".join(why) if why else "no step said why"
        verdict = ("could not judge on %s (%s), green on %d of %d versions"
                   % (", ".join(blocked), named, len(judged), len(VERSIONS)))
    doc = {
        "schema": "uibc-trust-matrix/1",
        "versions": list(VERSIONS),
        "environments": envs,
        "ran_count": len(ran),
        "all_green": all_ok,
        "blocked_on": blocked,
        "verdict": verdict,
        "ci_matrix": ci_matrix(),
        "what_this_is": ("the chain run on each interpreter found on this host, one column per "
                         "version; a missing interpreter is printed as not run, never as green"),
        "limit": ("this is not four platforms. It is one host, four interpreters. No stranger has "
                  "run it, and independent_party_runs stays 0"),
    }
    pin = pin or read_pin()
    doc["pin"] = pin_report(pin, envs)
    doc["pin"]["sha256"] = pin.get("sha256")
    doc["pin"]["why"] = pin.get("why", "")
    return doc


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
            elif e.get("blocked"):
                cells.append("blocked")
            else:
                s = next((x for x in e["steps"] if x["step"] == name), None)
                cells.append("ok" if s and s["ok"] else "RED")
        lines.append("| %s | %s |" % (name, " | ".join(cells)))
    lines.append("")
    lines.append("Verdict: **%s**." % doc["verdict"])
    lines.append("")
    explanations = [(e["version"], r) for e in doc["environments"]
                     if e.get("ran") and not e.get("ok") for r in (e.get("reasons") or [])]
    if explanations:
        lines.append("Why a column is not green - each line is the step's own sentence:")
        lines.append("")
        for version, r in explanations:
            lines.append("- Python %s, step `%s`: %s" % (version, r["step"], r["line"]))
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


def _rc(doc: dict) -> int:
    """0 green, 3 could not judge here, 1 red - the same three answers the rest uses."""
    if doc["all_green"] and doc["ran_count"] >= 1:
        return 0
    if doc.get("blocked_on") and not any(
            e["ran"] and e["ok"] is False and not e.get("blocked") for e in doc["environments"]):
        return 3
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--python", action="append", metavar="VERSION=PATH")
    ap.add_argument("--pin", metavar="PATH", help="the interpreter set to hold this grid to")
    args = ap.parse_args()
    overrides = parse_overrides(args.python)
    if not (args.all or args.write or args.check):
        print("usage: --all | --write | --check")
        return 2
    doc = build(overrides, pin=read_pin(args.pin))
    if args.write:
        if doc["pin"]["absent"] or doc["pin"]["cannot_judge"]:
            # Fail closed and write nothing. A grid over a smaller set is a different
            # claim, and the ledger records its digest: writing it silently is how the
            # two hosts disagreed in the first place.
            why = []
            if doc["pin"]["absent"]:
                why.append("does not have " + ", ".join(doc["pin"]["absent"]))
            if doc["pin"]["cannot_judge"]:
                why.append("cannot judge on " + ", ".join(doc["pin"]["cannot_judge"]))
            print("MATRIX CANNOT WRITE: this host %s, which the pin (%s) requires; "
                  "nothing written" % (" and ".join(why),
                                       doc["pin"].get("sha256") or "none"))
            return 3
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: trust-matrix.json, TRUST-MATRIX.md (%s)" % doc["verdict"])
        return _rc(doc)
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        same = (READING.is_file() and READING.read_text(encoding="utf-8") == fresh
                and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc))
        if not same:
            # A grid over four interpreters cannot be re-derived where the interpreters
            # are present but the libraries are not: measured 2026-12-07 in CI, where
            # three of the four ran and reported "could not read the bytes here", so
            # the fresh grid differed from the page and the job failed on a page that
            # was right. A version that is absent and a version that is blind are the
            # same answer to this question: cannot judge here.
            absent = [e["version"] for e in doc["environments"] if not e.get("ran")]
            blind = [e["version"] for e in doc["environments"]
                     if e.get("ran") and not e.get("ok") and e.get("blocked")]
            if absent or blind or doc.get("blocked_on"):
                print("MATRIX BLOCKED (this host cannot re-derive the page: %s; absent: %s; "
                      "could not read the bytes: %s)"
                      % (doc["verdict"], ", ".join(absent) or "-", ", ".join(blind) or "-"))
                return 3
            print("MATRIX FAIL (the page does not match what this host sees: %s)" % doc["verdict"])
            return 1
        rc = _rc(doc)
        print("MATRIX %s (%s)" % ({0: "OK", 3: "BLOCKED"}.get(rc, "FAIL"), doc["verdict"]))
        return rc
    # --all used to answer FAIL for a grid that --check called BLOCKED. One grid, two
    # verdicts: whoever picked the second entry point got a different word for the same
    # state. Both go through _rc now, so "could not judge here" is exit 3 either way.
    rc = _rc(doc)
    print("MATRIX %s (%s)" % ({0: "OK", 3: "BLOCKED"}.get(rc, "FAIL"), doc["verdict"]))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
