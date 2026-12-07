"""Read the reseal plan and say what is outstanding. Exit non-zero only on a lie.

Round 32 gave `tools/rebuild.py --plan --json` a test that said it may not drift from
`--check`, and then nothing in the pipeline read it. A plan no job looks at is a plan
nobody follows - the same failure as an entry point that does not run the linter, one
level up.

This step is deliberately not a gate:

  * **stale is normal.** Between a change and its reseal commit the generated files are
    behind by construction. Blocking a merge on that makes the reseal commit the only way
    to land anything, which is how a check teaches people to bypass it.
  * **what it does block on is a plan that writes.** `writes` must be `false`. A planner
    that touches the tree while telling you what to do next is a trap: the thing you are
    confused about changes under you. That is a fact about the tool, not a taste.

Everything else is printed so that whoever reads the log knows what the next two commands
are, and so that a plan that has been stale for four rounds is visible rather than ticking.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

REPO = None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--plan-file", help="read a saved plan instead of running one (for the tests)")
    args = ap.parse_args()
    if args.plan_file:
        try:
            with open(args.plan_file, encoding="utf-8") as fh:
                plan = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            print("::error title=The plan is not JSON::%s" % exc)
            return 1
        return _judge(plan)
    out = subprocess.run([args.python, "tools/rebuild.py", "--plan", "--json"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        print("::error title=The plan itself failed::rebuild.py --plan exited %d" % out.returncode)
        print(out.stderr[-2000:])
        return 1
    try:
        plan = json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        print("::error title=The plan is not JSON::%s" % exc)
        print(out.stdout[:2000])
        return 1
    return _judge(plan)


def _judge(plan) -> int:
    stale = plan.get("stale") or []
    blocked = plan.get("blocked") or []
    print("head=%s ok=%s stale=%d blocked=%s writes=%s"
          % (plan.get("head"), plan.get("ok"), len(stale), blocked, plan.get("writes")))
    for s in stale:
        print("  stale: %s" % s)
    if plan.get("writes") is not False:
        print("::error title=--plan writes::a planner that edits the tree is not a plan (writes=%r)"
              % plan.get("writes"))
        return 1
    if stale:
        print("::warning title=Reseal outstanding::%d generated file(s) are stale; "
              "`make reseal` before merge" % len(stale))
    steps = plan.get("steps") or []
    for s in steps[:3]:
        print("  next %s: %s" % (s.get("order"), s.get("run")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
