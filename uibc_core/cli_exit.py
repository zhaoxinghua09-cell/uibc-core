"""The CLI exit code and the JSON envelope must say the same thing.

Two consumers read this runner: CI gates read the **process exit code**, and reports read
the **JSON envelope**. Nothing checked that they agree. A runner could emit `ok: false` and
still exit 0, or report every row `ok` and exit 1; a gate keyed on the exit code would
see a different answer than the report keyed on the JSON. The two must be derived from the
same rows, not two independent summaries.

This module runs `tools/run_conformance.py --json`, captures its return code and parses
its envelope, and audits the agreement:

* the envelope parses and carries a `rows` list;
* `ok` is a boolean;
* `ok` equals `all(row["ok"])` over the rows - the summary cannot disagree with its own rows;
* `passed` counts the rows that are `ok`, `refused` counts the rows that are refused;
* the exit code is 0 exactly when the envelope says `ok` is true, and 1 otherwise.

Controls on a synthetic envelope: a summary `ok` that disagrees with the rows, a `passed`
or `refused` count that disagrees with the rows, and an exit code that disagrees with the
summary are each named.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "run_cli", "summary"]

RUNNER = "tools/run_conformance.py"


def run_cli(root: pathlib.Path) -> dict:
    """Run the runner with `--json`; return parsed envelope plus the return code."""
    root = pathlib.Path(root)
    proc = subprocess.run(
        [sys.executable, RUNNER, "--json"],
        cwd=root, capture_output=True, text=True, check=False, timeout=300)
    env = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return {"env": env, "rc": proc.returncode, "stderr": proc.stderr}


def audit(root: pathlib.Path, env: dict | None = None, rc: int | None = None) -> tuple[str, list[Check]]:
    if env is None:
        run = run_cli(root)
        env, rc = run["env"], run["rc"]
    if rc is None:
        rc = 0 if env.get("ok") else 1

    checks: list[Check] = []
    rows = env.get("rows")
    if not isinstance(rows, list):
        return BLOCKED, [Check("envelope:parses", FAIL,
                               "runner stdout did not parse to an envelope with rows")]

    ok_value = env.get("ok")
    checks.append(Check("ok:boolean", PASS if isinstance(ok_value, bool) else FAIL,
                        "summary ok is a boolean%s" % ("" if isinstance(ok_value, bool)
                                                       else "; got %r" % ok_value)))

    row_ok = [bool(r.get("ok")) for r in rows]
    summary_ok = bool(ok_value) if isinstance(ok_value, bool) else False
    matches = summary_ok == all(row_ok)
    checks.append(Check("ok:matches-rows", PASS if matches else FAIL,
                        "summary ok matches all row ok values%s" % (
                            "" if matches else "; summary %s but rows %s" % (
                                summary_ok, row_ok))))

    passed = env.get("passed")
    passed_ok = isinstance(passed, int) and passed == sum(row_ok)
    checks.append(Check("counts:passed-matches", PASS if passed_ok else FAIL,
                        "passed counts the ok rows (%d)%s" % (
                            sum(row_ok), "" if passed_ok else "; passed=%r" % passed)))

    refused = env.get("refused")
    refused_rows = sum(1 for r in rows if r.get("refused"))
    refused_ok = isinstance(refused, int) and refused == refused_rows
    checks.append(Check("counts:refused-matches", PASS if refused_ok else FAIL,
                        "refused counts the refused rows (%d)%s" % (
                            refused_rows, "" if refused_ok else "; refused=%r" % refused)))

    exit_expected = 0 if summary_ok else 1
    exit_ok = int(rc) == exit_expected
    checks.append(Check("exit:agrees-ok", PASS if exit_ok else FAIL,
                        "exit code %s the summary ok (expected %d)%s" % (
                            "agrees with" if exit_ok else "disagrees with", exit_expected,
                            "" if exit_ok else "; rc=%r" % rc)))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    run = run_cli(root)
    env = run["env"]
    return json.dumps({"rows": len(env.get("rows", [])), "ok": env.get("ok"),
                       "passed": env.get("passed"), "refused": env.get("refused"),
                       "rc": run["rc"]}, sort_keys=True)
