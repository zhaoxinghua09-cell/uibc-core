#!/usr/bin/env python3
"""Does the exit code agree with the documented contract?

`docs/EXIT-CODES.md` fixes six codes across the tool family:

    0 VERIFIED / 1 FAILED / 2 INVALID_INPUT / 3 INCONCLUSIVE /
    4 EXPIRED / 5 REVOKED / 6 ERROR

and one hard rule: **0 only when the checks really ran and really passed.**
That rule is worth nothing unless something exercises it. This matrix runs a
real command for each code the local toolchain can reach, and compares the
number it got against the number the document promises.

Every entry point that speaks this contract is in here, because any of them is
something a stranger might wire into a gate:

  * the Python CLI (`uibc verify`)
  * the JavaScript verifier (`tools/verify-js/verify.mjs`)
  * the Rekor inclusion verifier (`tools/verify_rekor_inclusion.py`)
  * the corpus judges that answer a directory: `uibc verify-mcp-authz --dir`,
    `verify-revocation-list --dir`, `verify-delegation-chain --dir`,
    `verify-refusal-reason --dir`
  * the suite judge `uibc verify-revocation-delta --suite`

Until this file existed, the second one printed `"result": "FAIL"` for a
tampered package and exited **0**. A pipeline that keys on the exit code -- which
is what `EXIT-CODES.md` exists for -- would have waved the tampered package
through while the human-readable report said FAIL. That is the defect this
matrix was written to catch, and it caught it on the first run.

Usage:
    python tools/exit_matrix.py            # table, exit 1 on any disagreement
    python tools/exit_matrix.py --json     # machine-readable
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DOCUMENTED = {
    0: "VERIFIED",
    1: "FAILED",
    2: "INVALID_INPUT",
    3: "INCONCLUSIVE",
    4: "EXPIRED",
    5: "REVOKED",
    6: "ERROR",
}


def _env():
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.pop("PYTHONWARNINGS", None)
    return env


def run(args, timeout=180):
    proc = subprocess.run(
        args, cwd=ROOT, env=_env(), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def py_cli(*args):
    return run([sys.executable, "-m", "uibc_core.cli", *args])


def node(*args):
    exe = shutil.which("node")
    if not exe:
        return None, "node not on PATH"
    return run([exe, *args])


def main(argv):
    as_json = "--json" in argv
    tmp = tempfile.mkdtemp(prefix="uibc-exit-")
    try:
        rc, out = py_cli("demo")
        if rc != 0:
            print("could not build the demo package:\n" + out[-2000:])
            return 6
        # demo prints its own paths; find the parent it used
        parent = None
        for line in out.splitlines():
            if "verify" in line and ("demo" in line):
                parent = os.path.dirname(line.split("verify", 1)[1].strip().split()[0])
                break
        if not parent:
            print("could not read the demo layout from its output")
            return 6

        rows = []
        rows.append((0, "py", "pristine package verifies",
                     py_cli("verify", os.path.join(parent, "demo"))))
        rows.append((1, "py", "tampered package is refused",
                     py_cli("verify", os.path.join(parent, "tampered"))))
        rows.append((3, "py", "path does not exist (a harness still gets a line)",
                     py_cli("verify", os.path.join(parent, "no-such-dir"))))
        rows.append((2, "py", "usage error (unknown subcommand)", py_cli("no-such-verb")))
        # The third reachable code, and the one that was wrong until 2026-12-09:
        # the shipped clean fixture has nothing failing and no seal, so the
        # report says INCONCLUSIVE and the CLI used to exit 1 - "failed" - for it.
        rows.append((3, "py", "sound package, seal absent (was: exit 1)",
                     py_cli("verify", os.path.join("fixtures", "clean.uibc"))))

        # The third program. Its own docstring promises 2 for "the entry could
        # not be read", and it keeps that: the argument here is an input file to
        # read, not a package to judge, so there is no verdict to report and
        # nothing for a harness to collect. That is why it differs from the two
        # above, which both answer 3 for an absent path.
        bad = os.path.join(tmp, "no-entry.json")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("{}\n")
        rows.append((2, "rekor", "entry file does not exist",
                     run([sys.executable, os.path.join("tools", "verify_rekor_inclusion.py"),
                          "--file", os.path.join(tmp, "no-such-entry.json")])))
        rows.append((2, "rekor", "a JSON document with no entry in it (was: traceback, exit 1)",
                     run([sys.executable, os.path.join("tools", "verify_rekor_inclusion.py"),
                          "--file", bad])))
        rows.append((2, "rekor", "usage error (--consistency without --from)",
                     run([sys.executable, os.path.join("tools", "verify_rekor_inclusion.py"),
                          "--consistency"])))

        # The fourth program. Both rows below were measured before this row
        # existed: a corpus whose member file is missing printed "1/1 conform"
        # and exited 0, while its own report line for that member said 3.
        obs = {"schema": "mcp-authz-observation/v1"}
        corpus = os.path.join(tmp, "corpus-unreadable")
        os.makedirs(corpus, exist_ok=True)
        with open(os.path.join(corpus, "readable.json"), "w", encoding="utf-8") as fh:
            json.dump(obs, fh)
        with open(os.path.join(corpus, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"vectors": [
                {"id": "readable", "file": "readable.json",
                 "expected": {"verdict": "invalid", "codes": ["config-resource-url-missing"]}},
                {"id": "ghost", "file": "ghost.json", "expected": {"verdict": "valid", "codes": []}},
            ]}, fh)
        rows.append((3, "authz", "a member could not be read (was: exit 0)",
                     py_cli("verify-mcp-authz", "--dir", corpus)))

        disagree = os.path.join(tmp, "corpus-disagree")
        os.makedirs(disagree, exist_ok=True)
        with open(os.path.join(disagree, "member.json"), "w", encoding="utf-8") as fh:
            json.dump(obs, fh)
        with open(os.path.join(disagree, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"vectors": [
                {"id": "member", "file": "member.json",
                 "expected": {"verdict": "valid", "codes": []}},
            ]}, fh)
        rows.append((1, "authz", "a judged member disagrees with the answer key",
                     py_cli("verify-mcp-authz", "--dir", disagree)))

        # The fifth and sixth rows are the same question asked of the revocation
        # list corpus judge: a member whose `roots.json` is not there used to
        # raise out of `judge_corpus`, so the CLI printed a traceback and exited
        # 1 for a corpus nobody had judged.
        state = {"head": "", "issuedAt": "", "listId": "",
                 "revoked": {"agent": [], "build": [], "grant": [], "key": [],
                             "permit": [], "sponsor": [], "stream": []},
                 "roots": ["AA"], "seq": 0}
        conforms = {"decision": "accept", "index": None, "reason": "in_force",
                    "listDigests": [], "state": state}
        rl_corpus = os.path.join(tmp, "rl-corpus")
        os.makedirs(os.path.join(rl_corpus, "cases", "good"), exist_ok=True)
        with open(os.path.join(rl_corpus, "cases", "good", "roots.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"roots": ["AA"]}, fh)
        with open(os.path.join(rl_corpus, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"vectors": [
                {"id": "good", "path": os.path.join("cases", "good"), "lists": [],
                 "expected": conforms},
                {"id": "ghost", "path": os.path.join("cases", "ghost"), "lists": [],
                 "expected": conforms},
            ]}, fh)
        rows.append((3, "rl", "a member's roots.json is not there (was: traceback, exit 1)",
                     py_cli("verify-revocation-list", "--dir", rl_corpus)))

        rl_all = os.path.join(tmp, "rl-all")
        os.makedirs(os.path.join(rl_all, "cases", "good"), exist_ok=True)
        with open(os.path.join(rl_all, "cases", "good", "roots.json"), "w",
                  encoding="utf-8") as fh:
            json.dump({"roots": ["AA"]}, fh)
        with open(os.path.join(rl_all, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"vectors": [
                {"id": "good", "path": os.path.join("cases", "good"), "lists": [],
                 "expected": conforms},
            ]}, fh)
        rows.append((0, "rl", "every member judged and agreed",
                     py_cli("verify-revocation-list", "--dir", rl_all)))

        # Four more rows for the readers that answer their corpus from a manifest:
        # a corpus whose manifest is not there, a member whose record is not there,
        # and a suite file that cannot be read. All three used to exit 1 (one of
        # them after a traceback), which reads as "we judged it and said no".
        empty = os.path.join(tmp, "corpus-empty")
        os.makedirs(empty, exist_ok=True)
        rows.append((3, "dc", "the corpus carries no MANIFEST.json (was: traceback, exit 1)",
                     py_cli("verify-delegation-chain", "--dir", empty)))
        void = os.path.join(tmp, "corpus-void")
        os.makedirs(void, exist_ok=True)
        with open(os.path.join(void, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"suite": "delegation-chain/v1",
                       "vectors": [{"id": "ghost", "path": os.path.join("cases", "ghost"),
                                    "expected": {"decision": "deny",
                                                 "reason": "malformed_record"}}]}, fh)
        rows.append((3, "dc", "a member's record.json is not there (was: reported as a disagreement)",
                     py_cli("verify-delegation-chain", "--dir", void)))
        rows.append((3, "rr", "the corpus carries no MANIFEST.json (was: traceback, exit 1)",
                     py_cli("verify-refusal-reason", "--dir", empty)))
        rows.append((3, "rd", "the suite file cannot be read (was: exit 1)",
                     py_cli("verify-revocation-delta", "--suite",
                            os.path.join(tmp, "no-such-suite.json"))))

        mjs = os.path.join("tools", "verify-js", "verify.mjs")
        if shutil.which("node"):
            rows.append((1, "node", "tampered package is refused",
                         node(mjs, os.path.join(parent, "tampered"))))
            rows.append((3, "node", "path does not exist",
                         node(mjs, os.path.join(parent, "no-such-dir"))))
            rows.append((3, "node", "sound package, signatures out of scope",
                         node(mjs, os.path.join(parent, "demo"))))
        else:
            rows.append((3, "node", "verifier not run", (None, "node not on PATH")))

        failures = 0
        table = []
        for expected, impl, what, (got, text) in rows:
            ok = got == expected
            failures += 0 if ok else 1
            table.append({
                "expected": expected,
                "expected_name": DOCUMENTED[expected],
                "implementation": impl,
                "case": what,
                "actual": got,
                "agrees": ok,
                "detail": (text or "").strip().splitlines()[:1][0] if text else "",
            })

        if as_json:
            print(json.dumps({"cases": table, "failures": failures}, indent=2, ensure_ascii=False))
        else:
            print("EXIT MATRIX  (docs/EXIT-CODES.md 对实测)")
            print()
            print(f"{'impl':5} {'expected':>8} {'actual':>7}  case")
            for row in table:
                mark = "ok " if row["agrees"] else "NO "
                got = "n/a" if row["actual"] is None else row["actual"]
                print(f"{mark} {row['implementation']:5} {row['expected']:>2} {row['expected_name']:<14}"
                      f" {str(got):>3}  {row['case']}")
            print()
            print("not exercised here: 4 EXPIRED, 5 REVOKED -- no package in this "
                  "repository can express either state, so building them would be "
                  "inventing the reading the contract forbids; 6 ERROR is reachable "
                  "in the JavaScript verifier only (it exits 6 on a thrown exception) "
                  "and has no cheap fixture here")
            print("the table itself is pinned by tests/test_verify_report.py:"
                  " EXIT_FOR_RESULT is imported by the CLI and by its own assertions")
            print("also not exercised: rekor 0 and 1 (they need a log entry this matrix "
                  "does not ship); the two malformed-input rows are the ones that used "
                  "to crash")
            print(f"FAILURES: {failures}")
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
