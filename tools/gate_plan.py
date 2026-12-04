"""Which tests should run before a push, derived from what actually changed.

Why this exists
---------------
Round 177 measured the reason this branch is permanently `dirty`: the full suite
takes ~25 minutes locally and rebuilding the derived chain another 5-8, while
`main` takes 2-4 commits in the same window. Using "the whole suite is green" as
the pre-push gate guarantees the branch is stale before it is pushed, so GitHub
computes no merge ref, so no `pull_request` workflow starts, so nobody tested it.

This tool does not change any gate. It answers the question the gate decision
needs: *for this diff, how much of the suite is even implicated?* It selects
test files by textual reference to the changed modules, prints the count against
the total, and states plainly that a textual match is not a proof of coverage.

    python3 tools/gate_plan.py --from origin/main      # advisory only

Exit codes: 0 planned, 3 nothing changed (nothing to plan, not a pass).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
PAGE = ROOT / "docs" / "GATE-PLAN.md"


def changed_paths(base: str) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", "%s...HEAD" % base],
                         cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        out = subprocess.run(["git", "diff", "--name-only", base],
                             cwd=ROOT, capture_output=True, text=True, check=True)
    return [line.strip() for line in out.stdout.splitlines() if line.strip()]


def corpus() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8", errors="replace") for p in sorted(TESTS.glob("test_*.py"))}


def plan(changed: list[str], tests: dict[str, str]) -> dict:
    """Pure, so the selection can be tested without touching the repository."""
    selected: list[str] = []
    reasons: dict[str, list[str]] = {}
    unmatched: list[str] = []
    for path in changed:
        hit = False
        if path.startswith("tests/") and path in ["tests/" + t for t in tests]:
            name = path.split("/")[-1]
            selected.append(name)
            reasons.setdefault(name, []).append("%s (the test itself)" % path)
            continue
        stem = pathlib.PurePosixPath(path).stem
        needle = re.compile(r"\b%s\b" % re.escape(stem))
        for name, text in tests.items():
            if needle.search(text):
                selected.append(name)
                reasons.setdefault(name, []).append(path)
                hit = True
        if not hit:
            unmatched.append(path)
    ordered = sorted(set(selected))
    return {
        "changed": sorted(changed),
        "selected": ordered,
        "reasons": {k: sorted(set(v)) for k, v in reasons.items()},
        "unmatched": sorted(unmatched),
        "total_tests": len(tests),
        "ratio": round(len(ordered) / max(len(tests), 1), 3),
        "command": "python3 -m pytest -q " + " ".join("tests/" + t for t in ordered) if ordered else "",
        "caveat": ("a textual reference is not proof of coverage, and a change nobody references is not "
                   "a change nobody uses; this is an advisory selection, not a gate"),
    }


def render(p: dict) -> str:
    lines = [
        "# Gate plan (advisory)",
        "",
        "For this diff: **%d of %d test files** mention something that changed (%.1f%%)."
        % (len(p["selected"]), p["total_tests"], p["ratio"] * 100),
        "",
        "| test | because |",
        "|---|---|",
    ]
    for name in p["selected"]:
        rs = p["reasons"].get(name, [])
        shown = ", ".join("`%s`" % r for r in rs[:2])
        if len(rs) > 2:
            shown += " +%d more" % (len(rs) - 2)
        lines.append("| `%s` | %s |" % (name, shown))
    lines.append("")
    if p["unmatched"]:
        lines.append("Changed with no test mentioning it (read this before believing the subset is enough):")
        lines.append("")
        for u in p["unmatched"]:
            lines.append("- `%s`" % u)
        lines.append("")
    lines += [
        "## What this is not",
        "",
        p["caveat"] + ".",
        "",
        "It also does not decide anything: the pre-push gate stays whatever it is until a human changes it.",
        "",
    ]
    if p["command"]:
        lines += ["```", p["command"], "```", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="base", default="origin/main")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    changed = changed_paths(args.base)
    if not changed:
        print("nothing changed against %s - nothing to plan (exit 3, not a pass)" % args.base)
        return 3
    p = plan(changed, corpus())
    if args.json:
        print(json.dumps(p, indent=2))
    else:
        print(render(p))
    if args.write:
        PAGE.write_text(render(p).rstrip() + "\n", encoding="utf-8")
        print("written: %s" % PAGE.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
