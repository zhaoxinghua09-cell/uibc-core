"""Does a reseal converge, or does it chase its own tail?

The defect this measures: on 2026-12-08 one reseal needed five commits. Each `rebuild.py
--all` rewrote the same four documents, `git status` was never clean, and the fix looked
like "commit again until it stops moving" - a habit, not a property, and one nobody could
tell from "the tree is genuinely still changing".

Three fields were moving: the clock stamp, each step's exact seconds, and the commit the
receipt names. Two of those are not facts about the tree; they are facts about the hour
the tool ran, and they are now derived from something a stranger can recompute
(`$SOURCE_DATE_EPOCH`, else HEAD's committer date) or reported as a bucket instead of a
fraction. The third cannot be fixed by any tool: a receipt cannot name the commit that
will carry it.

So run the pipeline twice on a clean tree and print what actually moved:

    0 fields move   the reseal converges; one commit is enough
    n fields move   the names, so the next reader does not have to guess

Exit code 1 when anything moves that is not on the declared list. The list is short and
argued for; adding to it is a claim, not a convenience.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

# Values that a second run may legitimately change, and why. Everything else moving is
# the thing this tool exists to catch. The table is not here: it is in
# `tools/declared_volatile.py`, because round 61 found the same exception written out in
# three places - this mapping, the reseal loop's path list, and prose in the receipt.
import declared_volatile  # noqa: E402  (tools/ is on sys.path a few lines above)

VOLATILE = {p: declared_volatile.fields(p) for p in declared_volatile.paths()
            if declared_volatile.fields(p)}

ARTEFACTS = [
    "docs/outsider-rerun-receipt.json",
    "docs/OUTSIDER-RERUN.md",
]

# --fast leaves five writers out, for three different reasons:
#   rerun   runs the whole suite (about ten minutes here)
#   stamp   asks a timestamp service (network)
#   board   renders the receipt the fast mode does not build
#   matrix  depends on which interpreters the runner happens to have (measured 2026-12-09:
#           the CI runner reported 3 of 4 versions green where this machine reported 4,
#           so its output is a fact about the machine, not about the tree)
#   ledger  records `reading_sha256` of that matrix, so it inherits the same dependence
#
# What is left is the writers whose output is a function of the tree alone: the index,
# the reference sheet, standing, the trust check, the inventory and the skip ledger.
# Judging those is a smaller claim and the mode says so in its first line.
FAST_SKIP = ("rerun", "stamp", "board", "matrix", "ledger")
FAST_ARTEFACTS = [
    "docs/EVIDENCE-INDEX.md",
    "docs/CHECKS-REFERENCE.md",
    "docs/OUR-STANDING.md",
    "docs/our-standing.json",
    "TRUST-CHECK.md",
    "trust-check.json",
    "docs/TRACKED-FILES.txt",
    "docs/SKIP-LEDGER.md",
]

# Judged: the two above. Restored: every file the pipeline writes, or `restore` would
# leave the board, the inventory and the timestamp dirty while claiming to clean up.
RESTORED = ARTEFACTS + [
    "docs/OUTSIDER-FILES.txt",
    "docs/OUTSIDER-BOARD.html",
    "docs/outsider-rerun-receipt.json.ots",
]


def _python():
    return os.path.basename(sys.executable) if sys.executable else "python3"


def run_rebuild(times=1, skip=()):
    argv = [_python(), "tools/rebuild.py", "--all"]
    if skip:
        argv += ["--skip", ",".join(skip)]
    for _ in range(times):
        proc = subprocess.run(argv, cwd=ROOT,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=1800)
        if proc.returncode != 0:
            return proc
    return proc


def snapshot(judged=None):
    """Bytes of everything to restore, plus everything to judge.

    Measured 2026-12-09: `snapshot` read only `RESTORED` (the five documents the receipt
    pipeline writes) while `--fast` judges nine different ones, so `moved_fields` was
    handed a dict that did not contain the index at all - and a hand-edited index passed
    the check. A measuring tool whose view is narrower than its question reports zero
    moves for a file it never opened.
    """
    out = {}
    for rel in sorted(set(RESTORED) | set(judged or ARTEFACTS)):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        with open(path, "rb") as fh:
            out[rel] = fh.read()
    return out


def flatten(obj, prefix=""):
    """Every leaf of a JSON document as `path=value`, so keys can be compared by name."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from flatten(v, prefix + ("." if prefix else "") + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from flatten(v, prefix + "[%d]" % i)
    else:
        yield prefix, obj


def moved_fields(before, after, judged=None):
    """JSON leaves that differ, by name. Lines are compared whole when they are not JSON."""
    moved = []
    judged = judged or ARTEFACTS
    for rel in before:
        if rel not in judged:
            continue
        a, b = before.get(rel), after.get(rel)
        if a == b:
            continue
        if a is None or b is None:
            moved.append(rel + ":bytes")
            continue
        try:
            ja = json.loads(a.decode("utf-8"))
            jb = json.loads(b.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            moved.append(rel + ":bytes")
            continue
        fa = dict(flatten(ja))
        fb = dict(flatten(jb))
        for key in sorted(set(fa) | set(fb)):
            if fa.get(key) != fb.get(key):
                moved.append(rel + ":" + key)
    return moved


def unexplained(moved):
    out = []
    for item in moved:
        rel, _, field = item.partition(":")
        if field in VOLATILE.get(rel, []):
            continue
        out.append(item)
    return out


def restore(before):
    """Put the measured-over copies back: a measuring tool must not leave a diff behind.

    Without this the tool itself was the next thing to commit: every run rewrote the
    receipt to name HEAD and left two dirty files, which is the same "commit again"
    habit it exists to remove. `--keep` is for the case where the caller *wants* the
    rebuild output on disk.
    """
    for rel, data in before.items():
        with open(os.path.join(ROOT, rel), "wb") as fh:
            fh.write(data)


def main(argv):
    keep = "--keep" in argv
    fast = "--fast" in argv
    judged = FAST_ARTEFACTS if fast else ARTEFACTS
    skip = FAST_SKIP if fast else ()
    if fast:
        print("CHASE --fast: rebuild the writers that depend on the tree alone and name "
              "what moved (receipt, page, timestamp, matrix and ledger are not rebuilt; "
              "this says nothing about them)")
    else:
        print("CHASE: run tools/rebuild.py --all once more on this tree and name what moved")
    first = snapshot(judged)
    proc = run_rebuild(1, skip)
    if proc.returncode != 0:
        restore(first)
        print("CHASE FAIL: the first run did not finish clean")
        print((proc.stdout or "")[-800:])
        return 1
    second = snapshot(judged)
    if not keep:
        restore(first)
    moved = moved_fields(first, second, judged)
    if not moved:
        print("CHASE OK: 0 field(s) moved - a second rebuild is a no-op, so the reseal "
              "converges and one commit is enough")
        return 0
    bad = unexplained(moved)
    for item in moved:
        print(("  moved  " if item in bad else "  known  ") + item)
    if bad:
        print("CHASE FAIL: %d field(s) moved that are not declared volatile" % len(bad))
        print("  each of these is either a tool that reads the clock, or a claim that "
              "changed and should be named")
        return 1
    print("CHASE OK-WITH-NAMES: %d field(s) moved, all declared (the commit a receipt "
          "cannot name before it is committed)" % len(moved))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
