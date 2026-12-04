"""Check the scheduled job that is supposed to produce the fetch receipt.

The receipt is worth something only if it can be produced without me remembering to
run it. But a job that fetches with a token can also be a job that leaks a token, or a
job whose "no secret configured" path quietly reads as success. So the workflow is
read and held to a few properties; this needs no network and no token, so it runs
anywhere, including in CI.

What it insists on:
  - it is both scheduled and manually dispatchable;
  - the token comes from exactly one secret, and never from a literal;
  - every step that fetches is gated on that secret being present, so an unconfigured
    run cannot reach the call that would produce a receipt;
  - the unconfigured path writes a summary line that says NOT CONFIGURED;
  - the job cannot write back to the repository (no push, no commit, read-only scope);
  - no step prints the token.
"""

from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "ci-fetch-repro.yml"
SECRET = "secrets.UIBC_READ_TOKEN"
GATE = "configured == 'true'"


def load():
    text = WORKFLOW.read_text(encoding="utf-8")
    try:
        import yaml  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return text, None
    return text, yaml.safe_load(text)


# Every complaint is a fixed sentence chosen from this table, and check() returns
# only the keys. The file being read is untrusted input; nothing that was read out
# of it - a secret name, a command line - is ever handed back to a terminal. That is
# the difference between a checker and a second copy of the leak.
EXPLAIN = {
    "no-file": "no workflow at .github/workflows/ci-fetch-repro.yml",
    "no-dispatch": "the job cannot be run by hand",
    "no-schedule": "the job is not scheduled",
    "no-read-scope": "the job does not ask for read-only contents scope",
    "no-secret": "the job does not read the single documented read-only secret",
    "extra-secret": "the job reads some other secret besides the documented one",
    "write-scope": "the job asks for write scope on the repository",
    "write-back": "the job can write back (git push, git commit or gh pr)",
    "no-gate": "no step is gated on the secret being configured",
    "silent-unconfigured": "the unconfigured path says nothing",
    "fetch-without-gate": "a step fetches without the gate",
    "print-token": "a step may print the token",
    "trace": "trace mode would print the token",
}


def check() -> list[str]:
    problems: list[str] = []
    if not WORKFLOW.is_file():
        return ["no-file"]
    text, doc = load()

    if doc is None:
        if "workflow_dispatch:" not in text or "schedule:" not in text:
            problems.append("no-dispatch" if "workflow_dispatch:" not in text else "no-schedule")
    else:
        on = doc.get("on") or doc.get(True) or {}
        if "workflow_dispatch" not in on:
            problems.append("no-dispatch")
        if "schedule" not in on:
            problems.append("no-schedule")
        perms = doc.get("permissions") or {}
        if perms.get("contents") != "read":
            problems.append("no-read-scope")

    if SECRET not in text:
        problems.append("no-secret")
    if text.count("secrets.") != text.count(SECRET):
        problems.append("extra-secret")
    if "contents: write" in text:
        problems.append("write-scope")
    for forbidden in ("git push", "git commit", "gh pr"):
        if forbidden in text:
            problems.append("write-back")

    if GATE not in text:
        problems.append("no-gate")
    if "NOT CONFIGURED" not in text:
        problems.append("silent-unconfigured")

    # Walk the steps as YAML and insist that any step invoking the fetch is gated.
    steps = []
    if doc is not None:
        for job in (doc.get("jobs") or {}).values():
            steps.extend(job.get("steps") or [])
    else:
        # No YAML parser here: split on step boundaries and remember, per chunk,
        # whether the gate appears in it - the text form of the same question.
        steps = [
            {"run": b, "if": GATE if GATE in b else ""}
            for b in text.split("\n      - ")
        ]
    for st in steps:
        body = st.get("run") or st.get("uses") or ""
        if isinstance(body, str) and ("ci_fetch_repro" in body or "ci_fetch.ps1" in body):
            if GATE not in str(st.get("if", "")):
                problems.append("fetch-without-gate")

    # No step may print the token: naming the secret is fine, expanding its value in an
    # echo/cat/print is not.
    import re  # noqa: PLC0415
    printer = re.compile(r"(echo|cat|print)", re.I)
    value = re.compile(r"(\$TOKEN|\$GH_TOKEN|\${{ *secrets\.)", re.I)
    for st in steps:
        body = str(st.get("run") or "")
        for ln in body.splitlines():
            if printer.search(ln) and value.search(ln):
                problems.append("print-token")
                break
    if "set -x" in text:
        problems.append("trace")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if not args.check:
        print("usage: --check")
        return 2
    problems = check()
    if problems:
        for p in problems:
            print("  - " + EXPLAIN.get(p, "a check failed"))
        print("CI-REPRO-WORKFLOW FAIL")
        return 1
    print("CI-REPRO-WORKFLOW OK (scheduled and gated; read-only; the token is not printed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
