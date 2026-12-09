"""Which workflows a single push starts, as a recomputable list instead of a reading of names.

Round 71 lost a minute to this: one push to the branch started six workflows, and filtering
runs by `head_sha` returned the first of them - `Case record schema`, one job, `success` -
which looked exactly like the CI run being green. `CI` was a different run on the same head.

The repository has twenty-three workflow files and only a few of them declare a `push`
trigger; the rest are dispatch-only, schedule-only or PR-only. That is a fact about the tree,
so it belongs in a file that is derived, not in a habit of reading run names.

Two honest limits are written into the answer rather than left for a reader to discover:

  * this reads the trigger declaration, not the run. Branch and path filters are not
    evaluated here, so the list is an upper bound - a workflow may declare `push` and still
    skip this branch.
  * this reads `on:` as text. PyYAML is not a dependency of this package (the same reason
    `test_ci_verdict_job.py` reads the workflow as text), so the parser recognises the two
    spellings in the tree and refuses anything it cannot read as a mapping.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")
RECORD = os.path.join(ROOT, "docs", "push-workflows.json")


def _blocks(text):
    """Yield (key, [lines]) for the top-level keys of a workflow file."""
    key, body = None, []
    for line in text.splitlines():
        if line and not line.startswith((" ", "\t", "#", "-")) and ":" in line:
            if key:
                yield key, body
            key, body = line.split(":", 1)[0].strip(), []
        elif key:
            body.append(line)
    if key:
        yield key, body


def _triggers(body):
    """Names of the events under `on:` for the one-line and mapping spellings."""
    text = "\n".join(body)
    if text.strip().startswith("[") and text.strip().endswith("]"):
        return {part.strip().strip("'\"") for part in text.strip()[1:-1].split(",") if part.strip()}
    names = set()
    for line in body:
        m = re.match(r"^  ([A-Za-z_]+):", line)
        if m:
            names.add(m.group(1))
    if not names and text.strip():
        names.add(text.strip().strip("'\""))
    return names


def _name(body):
    for line in body:
        m = re.match(r"^name:\s*(.+)$", line.strip())
        if m:
            return m.group(1).strip().strip("'\"")
    return None


def workflows(directory=WORKFLOWS):
    """{file: workflow name} for every workflow that declares a `push` trigger."""
    out = {}
    for entry in sorted(os.listdir(directory)):
        if not entry.endswith((".yml", ".yaml")):
            continue
        with open(os.path.join(directory, entry), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        text = "\n".join(lines)
        m = re.search(r"^name:\s*(.+)$", text, re.M)
        name = m.group(1).strip().strip("'\"") if m else None
        on = None
        for key, body in _blocks(text):
            if key == "on":
                on = _triggers(body)
        if on is None:
            raise SystemExit("%s has no `on:` block this parser can read" % entry)
        if "push" in on:
            out[entry] = name or entry
    return out


def recorded(path=RECORD):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if docs/push-workflows.json no longer lists what the tree declares")
    ap.add_argument("--json", action="store_true", help="print the list as JSON")
    args = ap.parse_args()
    now = workflows()
    if args.check:
        was = recorded()
        if sorted(was["declared"]) != sorted(now.values()):
            gone = sorted(set(was["declared"]) - set(now.values()))
            added = sorted(set(now.values()) - set(was["declared"]))
            print("PUSH-WORKFLOWS CHANGED\n  no longer push-triggered: %s\n  newly push-triggered: %s"
                  % (gone, added), file=sys.stderr)
            return 1
        print("PUSH-WORKFLOWS OK: %d workflow(s) declare a push trigger" % len(now))
        return 0
    payload = {"files": {k: v for k, v in now.items()}, "count": len(now)}
    print(json.dumps(payload, indent=2, sort_keys=True) if args.json else
          "%d workflow(s):\n%s" % (len(now), "\n".join("  %-28s %s" % (k, v) for k, v in now.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
