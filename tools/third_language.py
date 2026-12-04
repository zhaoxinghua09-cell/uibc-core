"""The same two cases, judged by a checker written in another language.

A format is only as credible as the number of implementations that can disagree
with each other. Python and JavaScript already check this repository; this adds a
Go checker that reads the same four files and makes its own verdict.

What the reading claims, and only this: on the two shipped cases the Go checker
reaches the same verdict as the Python checker, and both match `expected.json`.
What it does not claim: that Go covers the format. It handles integers only, and
says so when it meets anything else rather than guessing.

If the Go toolchain is absent the reading records `skipped`, never `passed` - the
task-sheet rule that SKIPPED must not be counted as PASS applies here too.

Run: python tools/third_language.py [--write|--check]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GO_DIR = ROOT / "tools" / "verify-go"
BUNDLE = ROOT / "docs" / "outsider-bundle"
LOOP = ROOT / "docs" / "outsider-loop.json"
JSON_OUT = ROOT / "docs" / "verifier-languages.json"
MD_OUT = ROOT / "docs" / "VERIFIER-LANGUAGES.md"

CASES = [("01-allow", "valid"), ("04-tampered", "invalid")]


def _go_binary() -> str | None:
    for candidate in ("go", "/opt/go/bin/go", "/usr/local/go/bin/go"):
        path = shutil.which(candidate) if not candidate.startswith("/") else (
            candidate if Path(candidate).is_file() else None)
        if path:
            return path
    return None


def _run_go(go: str, case: str) -> dict:
    env = {**os.environ, "GO111MODULE": "off", "GOCACHE": "/tmp/go-build-cache"}
    proc = subprocess.run([go, "run", "main.go", "--case", str(BUNDLE / "cases" / case)],
                          cwd=str(GO_DIR), capture_output=True, text=True, timeout=300, env=env)
    verdict = None
    try:
        verdict = json.loads(proc.stdout)["verdict"]
    except (ValueError, KeyError):
        verdict = None
    return {"case": case, "exit_code": proc.returncode, "verdict": verdict,
            "stderr_tail": proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else ""}


def build() -> dict:
    go = _go_binary()
    python_verdicts = {}
    if LOOP.is_file():
        python_verdicts = {r["case"]: r["verdict"] for r in json.loads(LOOP.read_text(encoding="utf-8"))["runs"]}
    if not go:
        return {
            "languages": ["python", "javascript"],
            "go_toolchain": "absent",
            "status": "skipped",
            "why": "no go toolchain on this host; a language is not claimed unless it ran",
            "cases": [],
            "cross_check": {"agree_with_python": None},
            "limit": "the Go checker handles integers only; anything else it refuses rather than guesses",
        }
    runs = [_run_go(go, case) for case, _ in CASES]
    expected = dict(CASES)
    agree_python = all(r["verdict"] == python_verdicts.get(r["case"]) for r in runs)
    agree_expected = all(r["verdict"] == expected[r["case"]] for r in runs)
    return {
        "languages": ["python", "javascript", "go"],
        "go_toolchain": "present",
        "status": "ran",
        "cases": runs,
        "cross_check": {
            "agree_with_python": agree_python,
            "agree_with_expected": agree_expected,
            "python_verdicts": python_verdicts,
        },
        "scope": "the two cases in docs/outsider-bundle, canonicalisation + sha256 + Ed25519",
        "limit": "the Go checker handles integers only; anything else it refuses rather than guesses",
        "does_not_prove": (
            "three checkers that agree on two cases are one measurement repeated in three languages, "
            "not three independent confirmations of the format's behaviour on the whole corpus"
        ),
    }


def render_md(doc: dict) -> str:
    out = ["# Three checkers, two cases", ""]
    if doc["status"] == "skipped":
        out.append("**Skipped: %s.**" % doc["why"])
        out.append("")
        out.append(doc["limit"])
        out.append("")
        return "\n".join(out).rstrip("\n") + "\n"
    out.append("The Go checker reads the same four files as the Python one and makes its own verdict.")
    out.append("")
    out.append("| case | Go verdict | Python verdict | expected |")
    out.append("|---|---|---|---|")
    for run in doc["cases"]:
        out.append("| `%s` | `%s` | `%s` | `%s` |" % (
            run["case"], run["verdict"],
            doc["cross_check"]["python_verdicts"].get(run["case"]), "valid" if run["case"] == "01-allow" else "invalid"))
    out.append("")
    out.append("Agreement with Python: **%s**. Agreement with `expected.json`: **%s**." % (
        "yes" if doc["cross_check"]["agree_with_python"] else "no",
        "yes" if doc["cross_check"]["agree_with_expected"] else "no"))
    out.append("")
    out.append("## The limit, stated in the checker too")
    out.append("")
    out.append(doc["limit"] + ". The two shipped receipts write integral values as floats (`1750089600.0`); "
               "the Go checker renders those as integers, the same rule the Python one applies, and refuses "
               "a non-integral number instead of rounding it.")
    out.append("")
    out.append("## What three languages do not buy")
    out.append("")
    out.append(doc["does_not_prove"] + ".")
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    if args.write:
        JSON_OUT.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        MD_OUT.write_text(render_md(doc), encoding="utf-8")
        print("written: %s, %s" % (JSON_OUT.name, MD_OUT.name))
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("LANGS %s (status=%s)" % ("OK" if ok else "FAIL", doc["status"]))
        return 0 if ok else 1
    print("LANG status=%s" % doc["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
