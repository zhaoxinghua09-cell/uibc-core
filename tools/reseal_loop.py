"""One command that owns the reseal loop, because a person owning it cost ten commits.

Measured 2026-12-09 (round 59): one change to the interpreter grid took ten commits,
eight of them `chore: reseal`. The tool was right - `make chase` read "0 fields moved" -
and the human loop was wrong: `--all`, commit, `--all`, commit, again, because the receipt
names the last commit that touched a hashed path and every commit asks for one more seal.

`make reseal` used to print that loop as three lines of advice:

    rebuild --all ; git add -A && git commit ; rebuild --all ; git add -A && git commit

Advice is not a command. This is the command. It runs the loop itself, with two refusals:

  * it will not commit a path that is not a generated artifact - a hand edit cannot
    ride into a `chore: reseal` commit unnoticed;
  * it stops after `--max` passes and says UNSTABLE rather than committing forever.

The reading it prints is the number that was ten: `RESEAL CONVERGED after 2 pass(es)`.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import rebuild  # noqa: E402

# Everything the writers own. A change outside this set is a change to a source file,
# and a source change belongs in its own commit with its own message.
GENERATED = tuple(sorted({art for _n, _a, arts in rebuild.WRITERS for art in arts}))

# The files that cannot settle by committing. Measured 2026-12-09 (round 60): with the loop
# committing, the first run's four passes still moved two paths each time -
# `docs/outsider-rerun-receipt.json` (it names the commit that will carry it) and its
# `.ots` (a stamp over those bytes, so it moves whenever the receipt does). A receipt
# cannot name a commit that does not exist yet; that is the declared limit, not drift.
# Round 61: the list lives in `tools/declared_volatile.py`, one table, so that this tool
# and `chase` cannot disagree about which paths are excused.
import declared_volatile  # noqa: E402

VOLATILE_PATHS = declared_volatile.paths()


def only_declared_volatile(paths: list[str]) -> bool:
    return bool(paths) and all(p in VOLATILE_PATHS for p in paths)


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def changed_paths() -> list[str]:
    """Paths git reports as modified, staged, untracked, renamed-from or deleted."""
    out = _git("status", "--porcelain")
    if out.returncode != 0:
        raise SystemExit("RESEAL FAIL: git status did not answer: %s" % out.stderr.strip()[-200:])
    paths = []
    for line in out.stdout.splitlines():
        if not line.strip():
            continue
        # XY <path>, and "R  old -> new" for renames.
        rest = line[3:]
        if "->" in rest:
            rest = rest.split("->", 1)[1].strip()
        paths.append(rest.strip().strip('"'))
    return paths


def outside_generated(paths: list[str]) -> list[str]:
    return [p for p in paths if p not in GENERATED]


def reseal(max_passes: int = 4, commit: bool = True, run=subprocess.run, say=print) -> int:
    for attempt in range(1, max_passes + 1):
        proc = run([sys.executable, "tools/rebuild.py", "--all"], cwd=ROOT)
        if proc.returncode != 0:
            say("RESEAL FAIL: rebuild --all returned %d on pass %d; nothing committed"
                % (proc.returncode, attempt))
            return 1
        paths = changed_paths()
        if not paths:
            say("RESEAL CONVERGED after %d pass(es): the tree was already sealed" % attempt)
            return 0
        if only_declared_volatile(paths):
            # Put them back rather than commit a receipt that names its own parent: the
            # next run would move them again, which is what four passes proved.
            run(["git", "checkout", "--", *paths], cwd=ROOT)
            say("RESEAL CONVERGED after %d pass(es): what moved is the declared pair - the "
                "receipt naming the commit before it, and the stamp over those bytes; "
                "both restored, tree clean" % attempt)
            return 0
        stray = outside_generated(paths)
        if stray:
            say("RESEAL REFUSED: %d changed path(s) are not generated, so this is not a reseal:"
                % len(stray))
            for p in stray[:8]:
                say("  not generated  " + p)
            say("  commit them with a message of their own, then run this again")
            return 1
        if not commit:
            say("RESEAL DRY: pass %d would commit %d generated path(s):" % (attempt, len(paths)))
            for p in paths[:8]:
                say("  generated  " + p)
            return 0
        add = run(["git", "add", "--", *paths], cwd=ROOT)
        if add.returncode != 0:
            say("RESEAL FAIL: git add refused: pass %d" % attempt)
            return 1
        msg = ("chore: reseal (the documents)" if attempt == 1
               else "chore: reseal (the receipt and the board)")
        com = run(["git", "commit", "-q", "-m", msg], cwd=ROOT)
        if com.returncode != 0:
            say("RESEAL FAIL: git commit refused on pass %d" % attempt)
            return 1
        say("reseal pass %d: committed %d generated path(s)" % (attempt, len(paths)))
    say("RESEAL UNSTABLE: still moving after %d passes; the loop did not converge, "
        "and a fifth commit is not an answer" % max_passes)
    return 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true", help="say what would be committed")
    ap.add_argument("--no-commit", action="store_true", help="rebuild once, commit nothing")
    args = ap.parse_args(argv)
    if args.dry_run:
        paths = changed_paths()
        stray = outside_generated(paths)
        print("RESEAL PLAN: %d changed path(s), %d not generated" % (len(paths), len(stray)))
        for p in paths[:12]:
            print(("  not generated  " if p in stray else "  generated      ") + p)
        return 0 if not stray else 1
    return reseal(max_passes=args.max, commit=not args.no_commit)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
