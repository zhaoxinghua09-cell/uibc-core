"""Was this commit ever tested? A missing run is not a passing run.

Why this exists
---------------
Round 176 measured something the project had been guessing at for several rounds:
four pushes to a *dirty* pull request produced **zero** `pull_request` workflow
runs, while two pushes on a clean branch produced 14 each. GitHub needs the merge
ref (head x base) before the `pull_request` event fires, so a conflicted base means
no merge ref means nothing starts.

The dangerous part is the shape of the absence: a branch with no runs looks exactly
like a branch with no problems. Every reading tool in this repository (`trust_check`,
`ci_observed`, `trust_matrix`) starts from runs that exist, so all of them are blind
to "there were no runs". This tool answers that one question and nothing else:

    for a commit, did a CI workflow actually run, was it about this branch
    (pull_request) and not just a push to main, and what did the checks say?

It never turns a missing run into a green one. Exit codes mirror `trust_check`:

    0  tested and green
    1  tested and red (a failing job is named)
    3  nothing ran here, or still running - could not judge, which is not green

How it gets its bytes
---------------------
`--from <json>` reads a payload fetched on the machine that holds the token
(`tools/push_guard.ps1`); the payload holds names, conclusions and job ids, no
token. `--write` freezes the reading into `docs/push-guard.json` and
`docs/PUSH-GUARD.md`; `--check` recomputes and refuses a stale reading, and the
`--at` guard refuses a payload about a different commit - the same contract
`ci_observed.py` uses, for the same reason.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "push-guard.json"
PAGE = ROOT / "docs" / "PUSH-GUARD.md"
PAYLOAD = ROOT / "docs" / "push-guard-payload.json"

GREEN = "tested and green"
RED = "tested and red"
NOT_RUN = "nothing ran here"
RUNNING = "still running (cannot judge)"
STALE = "tested and green, but the base has moved (that green does not describe today's merge)"

# Checks that are red on purpose under the current floor. Named, not assumed: a
# red here is still printed, it just does not get called a surprise.
DESIGNED_RED = {"trusted-verify"}


def _is_designed(name: str) -> bool:
    """The same check appears as `trusted-verify` (check-runs) and as
    `Trusted verify (base-owned oracle)` (a workflow run). One job, two spellings -
    matching only one of them counted a red-on-purpose job as a surprise."""
    n = _norm(name)
    return n in DESIGNED_RED or n.startswith("trusted verify")


def _norm(name: str) -> str:
    """Job names appear as 'CI / test (3.11)' and as 'test (3.11)'. Compare on the tail."""
    return name.split(" / ")[-1].strip().lower()


def _is_pr_run(run: dict) -> bool:
    return run.get("event") == "pull_request"


def classify(payload: dict) -> dict:
    """The whole judgement, pure, so the tests need no network."""
    sha = payload.get("sha", "")
    pr = payload.get("pr") or {}
    runs = payload.get("runs") or []
    checks = (payload.get("check_runs") or {}).get("check_runs") or []

    pr_runs = [r for r in runs if _is_pr_run(r)]
    other_runs = [r for r in runs if not _is_pr_run(r)]
    running = [r for r in runs if r.get("status") != "completed"]

    failed_jobs: list[str] = []
    designed: list[str] = []
    for c in checks:
        if c.get("conclusion") in ("success", "skipped", None):
            continue
        name = c.get("name", "")
        (designed if _is_designed(name) else failed_jobs).append(name)
    for r in pr_runs:
        if r.get("status") == "completed" and r.get("conclusion") == "failure":
            name = r.get("name", "")
            if _is_designed(name):
                if name not in designed:
                    designed.append(name)
            elif name not in failed_jobs:
                failed_jobs.append(name)

    # A run that is still going but of another event does not make this commit
    # tested: the question is about the pull_request run. Only a pull_request run
    # in flight makes the answer "not finished yet".
    running_pr = [r for r in pr_runs if r.get("status") != "completed"]
    if not pr_runs:
        verdict = NOT_RUN
    elif running_pr:
        verdict = RUNNING
    elif failed_jobs:
        verdict = RED
    else:
        verdict = GREEN

    merge_state = pr.get("mergeable_state") or "unknown"
    # A green run describes the head it ran on. If the base has moved since, the
    # merge that would ship is a different tree and nobody has tested it. Calling
    # that "green" is the same error as calling a missing run green, one step later.
    if verdict == GREEN and merge_state == "dirty":
        verdict = STALE
    explanation = ""
    if verdict == NOT_RUN and merge_state == "dirty":
        explanation = ("the base branch had moved and the pull request could not be "
                       "merged into it, so GitHub had no merge ref and started no "
                       "pull_request workflow")
    elif verdict == NOT_RUN:
        explanation = ("no pull_request workflow ran for this commit; the only runs "
                       "are %s" % (", ".join(sorted({r.get("event", "?") for r in other_runs})) or "none"))
    elif verdict == STALE:
        explanation = ("the pull_request workflows that ran here were green, but the base "
                       "branch has moved since and this head no longer merges into it cleanly; "
                       "the tree that would ship has not been tested")

    return {
        "schema": "uibc-push-guard/1",
        "sha": sha[:7] if sha else "",
        "full_sha": sha,
        "branch": payload.get("branch", ""),
        "pr": payload.get("pr_number"),
        "mergeable": pr.get("mergeable"),
        "mergeable_state": merge_state,
        "pull_request_runs": len(pr_runs),
        "other_runs": len(other_runs),
        "other_events": sorted({r.get("event", "?") for r in other_runs}),
        "running": [r.get("name") for r in running],
        "failed_jobs": failed_jobs,
        "designed_red": designed,
        "check_runs_total": len(checks),
        "verdict": verdict,
        "why": explanation,
        "what_this_is": ("whether a workflow ran for this commit and what its checks said; "
                         "it does not say the code is correct, and it does not say a "
                         "stranger reproduced anything"),
        "what_this_would_miss": ("a workflow that ran before the commit existed, a push "
                                 "event check standing in for a pull_request run, and a "
                                 "second run of the same workflow"),
        "how_to_refresh": ("pwsh tools/push_guard.ps1 -Sha <sha> -Branch <branch> -Out docs/push-guard-payload.json "
                           "on the host that holds the token, then python3 tools/push_guard.py --from "
                           "docs/push-guard-payload.json --at <sha> --write"),
    }


def render(reading: dict) -> str:
    lines = [
        "# Push guard",
        "",
        "One question, answered from GitHub's own records: **was this commit ever tested?**",
        "",
        "| field | value |",
        "|---|---|",
        "| commit | `%s` |" % reading["sha"],
        "| branch | `%s` |" % (reading["branch"] or "-"),
        "| pull request | %s |" % (reading["pr"] if reading["pr"] is not None else "-"),
        "| mergeable state | `%s` |" % reading["mergeable_state"],
        "| pull_request runs | %d |" % reading["pull_request_runs"],
        "| other runs (events %s) | %d |" % (", ".join(reading["other_events"]) or "-", reading["other_runs"]),
        "| **verdict** | **%s** |" % reading["verdict"],
        "",
    ]
    if reading["why"]:
        lines += ["Why: %s." % reading["why"], ""]
    if reading["failed_jobs"]:
        lines += ["Failing jobs: " + ", ".join("`%s`" % j for j in reading["failed_jobs"]) + ".", ""]
    if reading["designed_red"]:
        lines += ["Red on purpose (below the 0.5.9 floor): "
                  + ", ".join("`%s`" % j for j in reading["designed_red"]) + ".", ""]
    lines += [
        "## What this buys, and what it does not",
        "",
        "`nothing ran here` is exit 3, the same code `trust_check` uses for *could not judge*. "
        "It is deliberately not a shade of green: a branch nobody tested is the failure mode "
        "this tool was built for.",
        "",
        "What this is: " + reading["what_this_is"] + ".",
        "",
        "**Would miss:** " + reading["what_this_would_miss"] + ".",
        "",
    ]
    return "\n".join(lines)


def build(payload: dict) -> dict:
    return classify(payload)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", default=str(PAYLOAD))
    ap.add_argument("--at", default=None, help="the commit this reading claims to describe")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    src = pathlib.Path(args.src)
    if not src.is_file():
        print("no payload at %s - fetch it on the host that holds the token" % src)
        return 3
    payload = json.loads(src.read_text(encoding="utf-8"))
    reading = build(payload)

    if args.at:
        want = args.at.lower().strip()
        have = str(reading["full_sha"]).lower()
        if not (have.startswith(want) or reading["sha"] == want[:7]):
            print("FAIL this payload is about %s, not %s" % (reading["sha"] or "an unnamed commit", args.at))
            return 1

    if args.json:
        print(json.dumps(reading, indent=2))
    else:
        print(render(reading))

    if args.write:
        READING.write_text(json.dumps(reading, indent=2) + "\n", encoding="utf-8")
        PAGE.write_text(render(reading).rstrip() + "\n", encoding="utf-8")
        print("written: %s, %s" % (READING.relative_to(ROOT), PAGE.relative_to(ROOT)))

    if args.check:
        if not READING.is_file():
            print("FAIL no committed reading to check")
            return 1
        committed = json.loads(READING.read_text(encoding="utf-8"))
        if committed != reading:
            keys = [k for k in reading if committed.get(k) != reading[k]]
            print("FAIL the committed reading differs on %s" % ", ".join(keys))
            return 1
        print("CHECK OK: the committed reading describes this payload")

    return {GREEN: 0, RED: 1}.get(reading["verdict"], 3)


if __name__ == "__main__":
    sys.exit(main())
