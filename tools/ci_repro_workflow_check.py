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


def check() -> list[str]:
    problems: list[str] = []
    if not WORKFLOW.is_file():
        return ["no workflow at .github/workflows/ci-fetch-repro.yml"]
    text, doc = load()

    if doc is None:
        if "workflow_dispatch:" not in text or "schedule:" not in text:
            problems.append("missing dispatch or schedule")
    else:
        on = doc.get("on") or doc.get(True) or {}
        if "workflow_dispatch" not in on:
            problems.append("the job cannot be run by hand")
        if "schedule" not in on:
            problems.append("the job is not scheduled")
        perms = (doc.get("permissions") or {})
        if perms.get("contents") != "read":
            problems.append("the job does not ask for read-only contents scope")

    if SECRET not in text:
        problems.append("the job does not read %s" % SECRET)
    if text.count("secrets.") != text.count(SECRET):
        problems.append("the job reads some other secret besides %s" % SECRET)
    if "contents: write" in text:
        problems.append("the job asks for write scope on the repository")
    for forbidden in ("git push", "git commit", "gh pr"):
        if forbidden in text:
            problems.append("the job can write back (%r)" % forbidden)

    if GATE not in text:
        problems.append("no step is gated on the secret being configured")
    if "NOT CONFIGURED" not in text:
        problems.append("the unconfigured path says nothing")

    # Walk the steps as YAML and insist that any step invoking the fetch is gated.
    steps = []
    if doc is not None:
        for job in (doc.get("jobs") or {}).values():
            steps.extend(job.get("steps") or [])
    else:
        steps = [{"run": b} for b in text.split("\n      - ")]
    for st in steps:
        body = st.get("run") or st.get("uses") or ""
        if isinstance(body, str) and ("ci_fetch_repro" in body or "ci_fetch.ps1" in body):
            if GATE not in str(st.get("if", "")):
                problems.append("a step fetches without the gate")

    # No step may print the token: naming the secret is fine, expanding its value in an
    # echo/cat/print is not.
    import re  # noqa: PLC0415
    printer = re.compile(r"(echo|cat|print)", re.I)
    value = re.compile(r"(\$TOKEN|\$GH_TOKEN|\${{ *secrets\.)", re.I)
    for n, st in enumerate(steps):
        body = str(st.get("run") or "")
        for k, ln in enumerate(body.splitlines()):
            if printer.search(ln) and value.search(ln):
                # Report where, never what: echoing the offending line is how a
                # checker becomes a second copy of the leak it is looking for.
                problems.append("a step may print the token: step %d, line %d" % (n, k + 1))
    if "set -x" in text:
        problems.append("trace mode would print the token")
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
            print("  - " + p)
        print("CI-REPRO-WORKFLOW FAIL")
        return 1
    print("CI-REPRO-WORKFLOW OK (scheduled and gated; read-only; the token is not printed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
