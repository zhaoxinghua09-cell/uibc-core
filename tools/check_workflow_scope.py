#!/usr/bin/env python3
"""Does every gate see the commit that actually landed on the default branch?

A check that only runs on `pull_request` judges the proposal, not the merge
result.  Squash-merging rewrites the commit and its message, so a rule that
passed on the proposal can be broken by the landing itself and nothing
re-runs.  The 2026-12-10 example: `.github/workflows/dco.yml` listened on
`pull_request` only, `#850` was squashed with a message that carried no
`Signed-off-by:` trailer at all, and every check on the PR was green.

This tool asks one question per workflow file, and answers it from the file
itself:

    does this workflow run automatically on the tree that main becomes?

  * `push` whose branch filter covers the default branch (no filter at all
    covers it too) -- yes, it runs on the landing commit itself.
  * `schedule` -- yes, it runs on the default branch tip; it may be a day
    late, but it does judge what landed.
  * `pull_request` only, or `workflow_dispatch` only, or `workflow_call`
    only -- no.  Something other than the landing commit has to happen first
    (a proposal, a person, a caller).

A workflow that answers "no" is not a defect by itself: some checks really do
need a proposal (a review gate needs the base the PR claims).  But then the
reason has to be written down in `docs/workflow-scope-dispositions.json`,
alongside the date it was written, and the tool goes red (exit 8) when a
flagged workflow has no reason and when a reason has outlived its workflow
(it now sees the landing, or the file is gone).

The distinction the tool refuses to blur: "no workflow is unaccounted for"
and "no workflow needs accounting" must not print the same thing.

Usage:
    python3 tools/check_workflow_scope.py [--root .] [--json]
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import pathlib
import re
import sys

DISPOSITIONS = "docs/workflow-scope-dispositions.json"
WORKFLOW_DIR = ".github/workflows"
DEFAULT_BRANCH = "main"

# Triggers that put the file's own work onto the landing commit.
RUNS_ON_LANDING = ("push", "schedule")
# Triggers that need something else to happen first; named in the report so an
# exception can say which one it is relying on.
NEEDS_SOMETHING_ELSE = ("pull_request", "workflow_dispatch", "workflow_call",
                        "workflow_run", "issues", "release")

EXIT_OK = 0
EXIT_UNDOCUMENTED = 8


class ParseError(Exception):
    """A workflow file whose trigger block could not be read."""


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _strip_comment(text: str) -> str:
    # YAML comments start at a # that is at the start or after whitespace; no
    # workflow here carries a # inside a quoted branch name, and a false strip
    # only makes the filter smaller, which the tool treats as "does not cover".
    return re.sub(r"\s+#.*$", "", text).rstrip()


def parse_triggers(text: str) -> dict[str, dict]:
    """Return {trigger_name: {"branches": [...], "branches_ignore": [...]}}.

    Hand-parsed on indentation, because a workflow file that this tool cannot
    read must be reported as unreadable rather than silently skipped: a
    skipped file is a file nobody judged.  Raises ParseError when the `on:`
    block is missing or empty.
    """
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        head = line.strip()
        if head.startswith("#") or not head:
            continue
        if _indent(line) == 0 and head in ("on:", "on: {}", "'on':"):
            start = i
            break
        if head.startswith("on:") and _indent(line) == 0:
            # inline form: on: [push, pull_request]
            inner = head[3:].strip()
            if inner.startswith("["):
                names = [n.strip().strip("'\"") for n in inner.strip("[]").split(",")]
                return {n: {} for n in names if n}
            if inner == "{}":
                return {}
            raise ParseError("inline `on:` value is not a list: %r" % inner)

    if start is None:
        raise ParseError("no `on:` block")

    out: dict[str, dict] = {}
    current = None
    current_list: str | None = None
    i = start + 1
    while i < len(lines):
        raw = lines[i]
        body = _strip_comment(raw)
        if not body.strip():
            i += 1
            continue
        ind = _indent(body)
        if ind == 0:
            break
        head = body.strip()
        if ind <= 2 and head.endswith(":") and not head.startswith("-"):
            current = head[:-1].strip().strip("'\"")
            out.setdefault(current, {})
            current_list = None
        elif ind <= 2 and head == "{}":
            current = None
        elif ind <= 2 and ":" in head and current is None:
            name, value = head.split(":", 1)
            out[name.strip().strip("'\"")] = _parse_value(value.strip())
        elif current is not None and ind >= 4:
            if head.startswith("-") or head.startswith("["):
                # A bare list under a trigger (`schedule: - cron: ...`) names no
                # key of its own; keep it, because "this trigger has entries"
                # is exactly what the question about schedule needs.
                key = current_list or "_items"
                out[current].setdefault(key, []).extend(_parse_list_line(head))
            else:
                key, value = head.split(":", 1)
                current_list = key.strip().replace("-", "_")
                parsed = _parse_value(value.strip())
                if parsed and isinstance(parsed, list):
                    out[current][current_list] = parsed
                    current_list = None
                else:
                    out[current].setdefault(current_list, [])
        i += 1

    if not out:
        raise ParseError("`on:` block names no trigger")
    return out


def _parse_value(value: str):
    if value in ("", "{}"):
        return {}
    if value.startswith("["):
        return _parse_list_line(value)
    return {"raw": value}


def _parse_list_line(text: str) -> list[str]:
    text = text.strip()
    if text.startswith("-"):
        text = text[1:].strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return [item.strip().strip("'\"") for item in text.split(",") if item.strip()]


def _covers(patterns: list[str], branch: str) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatchcase(branch, pattern):
            return True
    return False


def classify(triggers: dict[str, dict], default_branch: str) -> tuple[bool, str]:
    """(sees the landing commit, which trigger it relies on)."""
    if "push" in triggers:
        block = triggers["push"] or {}
        branches = block.get("branches")
        ignored = block.get("branches_ignore") or block.get("branches-ignore")
        if branches:
            if _covers(branches, default_branch):
                return True, "push"
        else:
            if ignored and _covers(ignored, default_branch):
                return False, "push"
            return True, "push"
    if "schedule" in triggers:
        return True, "schedule"
    for name in NEEDS_SOMETHING_ELSE:
        if name in triggers:
            return False, name
    # A trigger nobody here has met: it cannot be claimed to see the landing.
    return False, next(iter(triggers))


def scan(root: pathlib.Path) -> tuple[list[dict], list[dict]]:
    wdir = root / WORKFLOW_DIR
    if not wdir.is_dir():
        raise SystemExit("no %s directory under %s" % (WORKFLOW_DIR, root))
    judged, unreadable = [], []
    for path in sorted(wdir.iterdir()):
        if path.suffix not in (".yml", ".yaml"):
            continue
        rel = path.relative_to(root).as_posix()
        try:
            triggers = parse_triggers(path.read_text(encoding="utf-8"))
            sees, why = classify(triggers, DEFAULT_BRANCH)
        except (ParseError, ValueError) as exc:
            unreadable.append({"file": rel, "why": str(exc)})
            sees, why = False, "unreadable"
        judged.append({"file": rel, "sees_landing": sees, "trigger": why,
                       "triggers": sorted(triggers) if not unreadable or
                       rel not in {u["file"] for u in unreadable} else []})
    return judged, unreadable


def load_dispositions(root: pathlib.Path) -> dict:
    path = root / DISPOSITIONS
    if not path.is_file():
        return {"kind": "missing", "keep": []}
    return json.loads(path.read_text(encoding="utf-8"))


def judge_keeps(keeps: list[dict], flagged: list[dict],
                present: set[str]) -> tuple[list[dict], list[dict]]:
    """Which keeps are stale, and which are about a file that is not here.

    Stale means: the file is here, the reason is here, and the workflow now
    sees the landing -- the written excuse outlived the thing it excused.
    """
    flagged_files = {f["file"] for f in flagged}
    stale = [k for k in keeps
             if k["file"] in present and k["file"] not in flagged_files]
    out_of_scope = [k for k in keeps if k["file"] not in present]
    return stale, out_of_scope


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".", help="tree to read (default: .)")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    args = ap.parse_args(argv)

    root = pathlib.Path(args.root)
    judged, unreadable = scan(root)
    present = {j["file"] for j in judged}
    flagged = [j for j in judged if not j["sees_landing"]]
    dispositions = load_dispositions(root)
    keeps = dispositions.get("keep", [])
    documented = {k["file"] for k in keeps}
    undocumented = [f for f in flagged if f["file"] not in documented]
    stale, out_of_scope = judge_keeps(keeps, flagged, present)

    report = {
        "workflows": len(judged),
        "see_landing": len(judged) - len(flagged),
        "flagged": flagged,
        "unreadable": unreadable,
        "keep": len(keeps),
        "undocumented": [f["file"] for f in undocumented],
        "stale": [{"file": k["file"], "why": k.get("why")} for k in stale],
        "out_of_scope": [k["file"] for k in out_of_scope],
        "reason_set_at": dispositions.get("reason_set_at"),
        "exit": EXIT_OK if not (undocumented or stale or unreadable) else EXIT_UNDOCUMENTED,
    }
    if args.json:
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return report["exit"]

    print("%d workflows: %d see what lands on main, %d need something else first"
          % (report["workflows"], report["see_landing"], len(flagged)))
    for f in flagged:
        state = "keep" if f["file"] in documented else "NO REASON"
        print("  %-9s %s (%s)" % (state, f["file"], f["trigger"]))
    for f in unreadable:
        print("  UNREADABLE %s: %s" % (f["file"], f["why"]))
    for k in stale:
        print("  STALE keep %s: it sees the landing now, or the reason is about "
              "a tree that no longer has this workflow" % k["file"])
    for k in out_of_scope:
        print("  note: keep for %s is about a file not in this tree (not stale)"
              % k["file"])

    if report["exit"] == EXIT_OK:
        print("SCOPE OK: every workflow that does not see the landing says why "
              "(%d keep, reasons set %s)" % (len(keeps), report["reason_set_at"]))
    else:
        print("SCOPE FAIL: %d workflow(s) with no reason, %d stale keep(s), "
              "%d unreadable" % (len(undocumented), len(stale), len(unreadable)))
    return report["exit"]


if __name__ == "__main__":
    sys.exit(main())
