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

Round 73 evaluates the filters, so the list is no longer an upper bound for a named push.
`predict()` takes a branch, a tag and the paths the push changed, applies `branches`, `tags`,
`paths` and `paths-ignore` the way GitHub documents them, and returns the workflow names that
should start. The record keeps two real pushes with their changed-path lists, so the prediction
can be compared with what GitHub actually did - and, being offline, recomputed by anyone.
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


def _glob(pattern):
    """A GitHub-style path pattern as a regex. `*` stops at `/`, `**` crosses it."""
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if c == "*":
            if pattern[i:i + 2] == "**":
                if pattern[i:i + 3] == "**/":
                    out.append(r"(?:[^/]+/)*")
                    i += 3
                    continue
                out.append(r".*")
                i += 2
                continue
            out.append(r"[^/]*")
            i += 1
            continue
        if c == "?":
            out.append(r"[^/]")
            i += 1
            continue
        out.append(re.escape(c))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def matches(patterns, value):
    """True if `value` matches `patterns`, honouring `!` negations.

    GitHub's rule for a negated list: a name matches if it matches at least one positive
    pattern and none of the negatives. A list of only negatives matches everything else.
    """
    positives = [p for p in patterns if not p.startswith("!")]
    negatives = [p[1:] for p in patterns if p.startswith("!")]
    if any(p.startswith("+") for p in patterns):
        raise SystemExit("extended globs (`+`) are not evaluated here: %r" % (patterns,))
    if positives:
        if not any(_glob(p).match(value) for p in positives):
            return False
    if any(_glob(n).match(value) for n in negatives):
        return False
    return True


def _items(body, key):
    """The value of `key:` under a trigger as a list of strings, for both spellings."""
    lines = "\n".join(body)
    m = re.search(r"^\s{4}%s:\s*(.*)$" % re.escape(key), lines, re.M)
    if not m:
        return None
    rest = m.group(1).strip()
    if rest.startswith("["):
        inner = rest.strip("[]")
        return [part.strip().strip("'\"") for part in inner.split(",") if part.strip()]
    if rest:
        return [rest.strip("'\"")]
    out = []
    tail = lines[m.end():]
    for line in tail.splitlines():
        item = re.match(r"^\s*-\s*(.+)$", line)
        if item:
            out.append(item.group(1).strip().strip("'\""))
            continue
        if line.strip() and not line.startswith((" ", "\t")):
            break
    return out or None


def declarations(directory=WORKFLOWS):
    """{file: {"name": str, "push": {"branches"|"tags"|"paths"|"paths_ignore": [str]}}}"""
    out = {}
    for entry in sorted(os.listdir(directory)):
        if not entry.endswith((".yml", ".yaml")):
            continue
        path = os.path.join(directory, entry)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        m = re.search(r"^name:\s*(.+)$", text, re.M)
        name = m.group(1).strip().strip("'\"") if m else entry
        push_block = None
        for key, body in _blocks(text):
            if key != "on":
                continue
            lines = "\n".join(body)
            if not re.search(r"^  push:", lines, re.M):
                continue
            sub = []
            inside = False
            for line in body:
                if re.match(r"^  push:", line):
                    inside = True
                    tail = line.split(":", 1)[1].strip()
                    if tail:
                        sub.append("    branches: " + tail)
                    continue
                if inside and re.match(r"^  [A-Za-z_]+:", line):
                    inside = False
                    continue
                if inside:
                    sub.append(line)
            push_block = sub
        if push_block is None:
            continue
        out[entry] = {
            "name": name,
            "push": {
                "branches": _items(push_block, "branches"),
                "tags": _items(push_block, "tags"),
                "paths": _items(push_block, "paths"),
                "paths_ignore": _items(push_block, "paths-ignore"),
            },
        }
    return out


def predict(branch, changed_paths, tag=None, directory=WORKFLOWS):
    """Names of the workflows that should start for this push.

    A branch push meets a workflow when: it declares `push`; if it lists `branches`, the branch
    matches; if it lists only `tags`, it does not run on a branch; and if it lists `paths`,
    at least one changed path matches (with `paths-ignore` subtracting).

    A tag push is different in one way that cost a wrong prediction before it was measured:
    GitHub does not evaluate `paths` for tag pushes at all. A workflow that filters only by
    paths therefore runs on every tag push, whatever changed. Round 74 learned this the
    expensive way - predicted 2 runs for the probe tag, GitHub started 3, and the third was
    `draft-xml`, the paths-only workflow. See docs/push-workflows.json (tag_probe).
    """
    out = []
    for entry, decl in declarations(directory).items():
        push = decl["push"]
        if tag is None:
            if push["branches"] is not None:
                if not matches(push["branches"], branch):
                    continue
            elif push["tags"] is not None:
                continue
            if push["paths"] is not None:
                if not any(matches(push["paths"], p) for p in changed_paths):
                    continue
            if push["paths_ignore"] is not None:
                if all(matches(push["paths_ignore"], p) for p in changed_paths):
                    continue
        else:
            if push["tags"] is not None:
                if not matches(push["tags"], tag):
                    continue
            elif push["branches"] is not None:
                continue
            # paths and paths-ignore are not evaluated for tag pushes.
        out.append(decl["name"])
    return sorted(out)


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


def _diff(range_):
    """Changed paths between two commits, as git reports them."""
    import subprocess
    out = subprocess.run(["git", "diff", "--name-only", range_], cwd=ROOT,
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("git diff %s failed: %s" % (range_, out.stderr.strip()))
    return [line.strip() for line in out.stdout.splitlines() if line.strip()]


def recorded(path=RECORD):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if docs/push-workflows.json no longer lists what the tree declares")
    ap.add_argument("--for-push", action="store_true",
                    help="print the workflows this push should start, filters evaluated")
    ap.add_argument("--branch", help="the branch being pushed to")
    ap.add_argument("--tag", help="a tag being pushed (omit for a branch push)")
    ap.add_argument("--diff", help="a git range, e.g. fb8270a..e950f1d; changed paths come from it")
    ap.add_argument("--paths", help="a file with one changed path per line (instead of --diff)")
    ap.add_argument("--json", action="store_true", help="print the list as JSON")
    args = ap.parse_args()
    if args.for_push or args.diff or args.paths:
        if not args.branch and not args.tag:
            print("--for-push needs --branch or --tag", file=sys.stderr)
            return 2
        changed = []
        if args.diff:
            changed = _diff(args.diff)
        elif args.paths:
            with open(args.paths, encoding="utf-8") as fh:
                changed = [line.strip() for line in fh if line.strip()]
        names = predict(args.branch or "", changed, tag=args.tag)
        if args.json:
            print(json.dumps({"branch": args.branch, "tag": args.tag, "changed_paths": len(changed),
                              "names": names, "count": len(names)}, indent=2, sort_keys=True))
        else:
            print("%d workflow(s) for this %s, %d changed path(s):\n%s"
                  % (len(names), "tag" if args.tag else "branch", len(changed),
                     "\n".join("  " + n for n in names)))
        return 0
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
