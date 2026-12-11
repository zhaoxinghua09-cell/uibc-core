#!/usr/bin/env python
"""Ask GitHub whether `main` is protected the way the receipt depends on.

The receipt answers for a *tree*. A pull request that was opened against an
older main and merged without rebasing lands a tree nobody sealed: the squash
commit is the old tree plus whatever moved in between. That is not a
hypothetical - on 2026-12-08 main went red twice for exactly this:

    FAIL CONTENT: receipt describes tree 973d67e5c913 but this tree hashes to
    da674355bcad

after a commit that only touched README.md. `reseal-gate` (ci.yml) catches it
on the pull request, but only for a pull request that is being checked against
the main it will actually be merged into. GitHub's "require branches to be up
to date" is what makes those the same main; without it the gate is advisory.

This tool reads the setting rather than trusting that somebody once set it.
It needs a token with `administration` read on the repository:

    GH_TOKEN=... python tools/check_branch_policy.py
    GH_TOKEN=... python tools/check_branch_policy.py --json

Exit codes: 0 the repository is protected the way the receipt needs;
1 a required property is missing (each one is named);
3 no token, so the question was not asked - not a pass.

Nothing here writes. Turning the setting on is a repository administration
action, deliberately not automated by this tool.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

REPO = os.environ.get("UIBC_REPO") or "UIBC/uibc-core"
BRANCH = "main"
# The contexts that carry a promise, and the promise each one carries. All must be
# required: a job that runs but is not required is advisory, and an advisory job can
# be red on the merge commit while the merge goes through.
#
# Measured 2026-12-08: `sdist-self-check` was red on pull request #776 -- the version
# gate had been pointed at a page the sdist never carried -- and that pull request
# merged anyway, because only `test (3.13)` and `second-implementation` were required.
# Main was then red for one job. The list below is the set of jobs whose failure
# means the repository is claiming something it cannot deliver.
# Measured 2026-12-11: this list said four, which was the reading on 2026-12-08.
# #864 added `sign-off` and `lint`, and this file was not updated -- so the tool
# that asks GitHub "is main protected the way the receipt depends on" would have
# answered PASS for a branch that had lost both. A checker that pins the policy
# of a previous day is worse than no checker: it reports a reading nobody asked
# for and calls it agreement.
PROMISED_CONTEXTS = (
    ("test (3.13)", "the suite the published numbers are measured from"),
    ("second-implementation", "a second implementation agreeing on the receipt"),
    ("container-check", "the same tree reproducing in the pinned container"),
    ("sdist-self-check", "the package an installer receives being able to check itself"),
    ("sign-off", "the commit that lands naming who wrote it"),
    ("lint", "the tree the numbers are read from being the tree that is published"),
)
REQUIRED_CONTEXTS = tuple(c for c, _ in PROMISED_CONTEXTS)


def fetch(repo: str = REPO, branch: str = BRANCH, token: str | None = None):
    token = token or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        return None, "no GH_TOKEN/GITHUB_TOKEN in the environment"
    url = f"https://api.github.com/repos/{repo}/branches/{branch}/protection"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "uibc-branch-policy",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r), None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:200]
        return None, f"HTTP {e.code} {body}"
    except urllib.error.URLError as e:
        return None, f"network: {e.reason}"


def judge(payload: dict) -> list[str]:
    """Return the problems, in the order a reader would want to fix them.

    Kept separate from the network call so the judgement can be tested
    without a token, and so a stranger can feed it a saved payload.
    """
    problems = []
    rsc = payload.get("required_status_checks")
    if rsc is None:
        return ["main has no required status checks at all"]
    if not rsc.get("strict"):
        problems.append(
            "up-to-date requirement is off: a pull request opened against an older "
            "main can merge and land a tree nobody resealed")
    # Admins bypass every required check when enforcement is off. Measured
    # 2026-12-10: a deliberately unsigned pull request (#861) reported
    # sign-off=failure and merged anyway, because the token merging it is an
    # admin and `enforce_admins` was false. A policy that the only person with
    # the button is exempt from is a description of intent, not of behaviour.
    if not (payload.get("enforce_admins") or {}).get("enabled"):
        problems.append(
            "admins are exempt from the required checks (enforce_admins is off), so a "
            "red required check does not stop the only accounts that can merge")

    contexts = list(rsc.get("contexts") or [])
    for c in (rsc.get("checks") or []):
        if isinstance(c, dict) and c.get("context"):
            contexts.append(c["context"])
    for want, promise in PROMISED_CONTEXTS:
        if want not in contexts:
            problems.append(
                f"required check {want!r} is not required, so {promise} can be red on "
                f"the merge commit and the merge still goes through (have: "
                f"{', '.join(contexts) or 'none'})")
    for extra in contexts:
        if extra not in REQUIRED_CONTEXTS:
            problems.append(
                f"required check {extra!r} is not in PROMISED_CONTEXTS: either it keeps a "
                "promise that should be named here, or it is blocking merges without one")
    return problems


def main(argv: list[str]) -> int:
    as_json = "--json" in argv
    payload, err = fetch()
    if payload is None:
        print(f"CANNOT ASK: {err}")
        print("  This is not a pass. Set GH_TOKEN (needs administration:read on the repo).")
        return 3
    problems = judge(payload)
    if as_json:
        print(json.dumps({
            "repo": REPO,
            "branch": BRANCH,
            "strict": bool((payload.get("required_status_checks") or {}).get("strict")),
            "contexts": (payload.get("required_status_checks") or {}).get("contexts") or [],
            "problems": problems,
        }, indent=2))
    else:
        rsc = payload.get("required_status_checks") or {}
        print(f"repo {REPO} branch {BRANCH}")
        print(f"  {'PASS' if rsc.get('strict') else 'FAIL'}  branches must be up to date")
        have = list(rsc.get("contexts") or [])
        for want, promise in PROMISED_CONTEXTS:
            print(f"  {'PASS' if want in have else 'FAIL'}  {want} :: {promise}")
        for p in problems:
            print(f"FAIL {p}")
    if problems:
        print(f"\nVERDICT: NOT AS EXPECTED ({len(problems)} problem(s))")
        return 1
    print("\nVERDICT: AS EXPECTED (a merge cannot land a tree it did not see)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
