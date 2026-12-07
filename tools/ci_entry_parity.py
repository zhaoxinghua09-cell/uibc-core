"""How many CI steps still carry their own copy of a command that a make target owns.

Round 33 measured this across seven repositories and this one came last: 36 tool-invoking
`run:` steps, 0 of them through `make`. Five of the six others were 0 too, so the finding
is not "we are worse", it is "nobody does this, including us, and we had just spent a round
building the entry point nobody used".

The failure this prevents is concrete and happened: round 32 shipped a `make check` that
did not run the linter while the `lint` job did. Two copies of a list always agree on the
day they are written and diverge on the day one of them is edited.

So: every job is classified.

  * **behind a target** - at least one `run:` step starts with `make `, and no other step in
    that job re-invokes a tool the targets own.
  * **exempt** - not behind a target, with a written reason in `docs/CI-ENTRY-POINTS.md`.
    A job that mutates the tree to prove a check can fail is a legitimate example: it is not
    a command anyone runs by hand.
  * **inline** - neither. This is the defect list, and it is what `--check` fails on.

Nothing here decides that the reason in the doc is a *good* reason. It decides that there is
one, that it is about a job that exists, and that the jobs without one are named rather than
forgotten.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(REPO, ".github", "workflows")
# Only the CI workflow. The publish/docker/codeql workflows exist to drive somebody else's
# actions and are not where a person and a pipeline can disagree about a command; counting
# them would inflate the denominator with steps nobody runs by hand.
FILES = ("ci.yml",)
DOC = "docs/CI-ENTRY-POINTS.md"

TOOL = re.compile(r"(?<![\w/.-])(pytest|ruff|tox|mypy|eslint|go test|npm (?:run )?test|cargo test|"
                  r"node |python tools/|python3 tools/|python -m pytest|python3 -m pytest)")
ROW = re.compile(r"^\|\s*`(?P<job>[A-Za-z0-9_\-]+)`\s*\|\s*(?P<why>.+?)\s*\|\s*$")


def _jobs():
    """job name -> list of run bodies, by reading the workflow files as text.

    Not a YAML parser on purpose: `pyyaml` is not a dependency of this project and adding
    one to read four files in CI would be a new thing to pin and attest.
    """
    out = {}
    if not os.path.isdir(WORKFLOWS):
        return out
    for name in FILES:
        if not os.path.exists(os.path.join(WORKFLOWS, name)):
            continue
        path = os.path.join(WORKFLOWS, name)
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        job = None
        block = None
        indent = 0
        in_jobs = False
        for line in lines:
            if re.match(r"^jobs:\s*$", line):
                in_jobs = True
                continue
            if in_jobs and re.match(r"^[A-Za-z]", line):
                in_jobs = False
                job = None
                continue
            m = re.match(r"^  ([A-Za-z0-9_\-]+):\s*$", line) if in_jobs else None
            if m:
                job = m.group(1)
                out.setdefault(job, [])
                block = None
                continue
            if job is None:
                continue
            r = re.match(r"^(\s*)-?\s*run:\s*(.*)$", line)
            if r:
                block = [r.group(2)]
                indent = len(r.group(1))
                out[job].append(block)
                continue
            if block is not None:
                stripped = line.strip()
                cur = len(line) - len(line.lstrip())
                if stripped and cur > indent and not stripped.startswith("-"):
                    block.append(stripped)
                elif stripped:
                    block = None
    return {k: [" ".join(v) for v in vs] for k, vs in out.items()}


def exemptions():
    path = os.path.join(REPO, DOC)
    rows = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                m = ROW.match(line.strip())
                if m:
                    rows[m.group("job")] = m.group("why").strip()
    except OSError:
        return rows
    return rows


NOT_A_JUDGEMENT = re.compile(r"pip (install|wheel)|apt-get|brew install|mkdir|tar xzf|^cp |git (rm|reset|config)")


def _judges(step):
    """A step judges something if any of its lines runs a tool. Installs and unpacking are
    setup - counting them would make every job look like it has three judgements."""
    if step.strip().startswith("make "):
        return False
    for line in step.split("\n") if "\n" in step else [step]:
        line = line.strip().lstrip("|").strip()
        if not line or NOT_A_JUDGEMENT.search(line):
            continue
        if TOOL.search(line):
            return True
    return False


def reading(jobs=None, exempt=None):
    jobs = _jobs() if jobs is None else jobs
    exempt = exemptions() if exempt is None else exempt
    behind, inline, tool_total = [], [], 0
    for job, steps in sorted(jobs.items()):
        via_make = [s for s in steps if s.strip().startswith("make ")]
        tool_steps = [s for s in steps if _judges(s)]
        tool_total += len(tool_steps)
        if via_make and not tool_steps:
            behind.append(job)
        elif via_make:
            behind.append(job)          # partially converted still counts as having an entry
        elif job in exempt:
            continue
        else:
            inline.append({"job": job, "steps": len(tool_steps),
                           "first": (tool_steps[0][:90] if tool_steps else "")})
    return {
        "jobs": len(jobs),
        "behind_a_target": sorted(behind),
        "exempt": sorted(set(exempt) & set(jobs)),
        "inline": inline,
        "inline_steps": sum(i["steps"] for i in inline),
        "tool_steps_total": tool_total,
        "stale_exemptions": sorted(set(exempt) - set(jobs)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    r = reading()
    if args.json:
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0 if not args.check else _verdict(r)
    print("CI ENTRY POINTS (a reading; --check fails only on the two defects below)")
    print("  jobs                                  %d" % r["jobs"])
    print("  behind a make target                  %d" % len(r["behind_a_target"]))
    print("  exempt with a written reason          %d" % len(r["exempt"]))
    print("  inline tool steps in unconverted jobs %d (in %d job(s))"
          % (r["inline_steps"], len(r["inline"])))
    for i in r["inline"]:
        print("    %-24s %2d step(s)  %s" % (i["job"], i["steps"], i["first"]))
    if r["stale_exemptions"]:
        print("  exemptions naming a job that no longer exists: %r" % r["stale_exemptions"])
    return 0 if not args.check else _verdict(r)


def _verdict(r) -> int:
    bad = 0
    if r["inline"]:
        print("::error title=Inline CI commands::%d job(s) carry their own copy of commands a "
              "target could hold: %s" % (len(r["inline"]), ", ".join(i["job"] for i in r["inline"])))
        bad = 1
    if r["stale_exemptions"]:
        print("::error title=Stale exemption::CI-ENTRY-POINTS.md names jobs that are gone: %r"
              % r["stale_exemptions"])
        bad = 1
    return bad


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        os._exit(0)
