"""A tree change must arrive with a re-sealed receipt, in the same pull request.

Measured 2026-12-07 on `main` at `97a1625b`. PR #750 added eleven lines to
`docs/SPEC-PROPOSAL-v0.1.md`; every check on that pull request was green, so it
merged. The merge commit then failed five jobs at once -- `test (3.11)`,
`test-macos`, `test-with-extras`, `second-implementation` and `docker-verify` --
all of them reading the same three lines:

    DRIFT docs/SPEC-PROPOSAL-v0.1.md: receipt 982856df063e now a3595e636616
    FAIL CONTENT: receipt describes tree a9d31786facd but this tree hashes to 163cb31f59ab

Nothing was broken. The receipt describes a tree by content, so *any* edit to a
hashed file makes it describe a tree that no longer exists. The rule was
understood by whoever last re-sealed it and written down nowhere, which is the
same as not having a rule: the person who edits a document cannot see the
coupling from inside the edit.

So this check names it at the only moment it can still be fixed cheaply -- on the
pull request, before the merge that turns `main` red. It does not re-seal
anything and it does not judge whether the re-sealed receipt is correct; the
receipt-to-tree equality is already enforced by `--check` and by
`tests/test_outsider_rerun.py`. It only asks whether the two arrived together.

Exit 0 when the pull request is consistent, 1 when a hashed file moved alone.
Outside a pull request (a push to `main`) it exits 0 and says so: the equality
check is the one that should speak there.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECEIPT = "docs/outsider-rerun-receipt.json"


def git(*args):
    return subprocess.run(["git", "-C", HERE, *args],
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def resolve_base(base):
    """`origin/<base>` when it exists, else `<base>`; None if neither does."""
    for cand in ("origin/" + base, base):
        if git("rev-parse", "--verify", "--quiet", cand + "^{commit}").returncode == 0:
            return cand
    return None


def changed_paths(base):
    r = git("diff", "--name-only", "--no-renames", base + "...HEAD")
    if r.returncode != 0:
        raise SystemExit("FAIL git could not diff %s...HEAD: %s" % (base, r.stderr.strip()))
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def hashed_set():
    """The paths the receipt answers for: its manifest, minus its own outputs.

    A path added by this pull request is not in the manifest yet, so membership is
    decided by the exclusion list only -- the same list the receipt records, read
    from the same file, so the two cannot drift apart silently.
    """
    with open(os.path.join(HERE, RECEIPT), encoding="utf-8") as f:
        receipt = json.load(f)
    return set(receipt.get("files_manifest", {})), set(receipt.get("digest_excludes", []))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default=None,
                    help="branch to compare against (default: $GITHUB_BASE_REF, else main)")
    args = ap.parse_args()

    if git("rev-parse", "--is-inside-work-tree").returncode != 0:
        print("SKIP no git here; this check only speaks inside a clone")
        return 0

    base_name = args.base or os.environ.get("GITHUB_BASE_REF") or ""
    if not base_name:
        print("SKIP not a pull request (no GITHUB_BASE_REF); "
              "the receipt-to-tree equality check speaks on main")
        return 0
    base = resolve_base(base_name)
    if base is None:
        git("fetch", "--quiet", "--no-tags", "origin", base_name)
        base = resolve_base(base_name)
    if base is None:
        print("FAIL cannot resolve the base branch %r, so this pull request cannot be "
              "checked. Fetch it (`git fetch origin %s`) and rerun." % (base_name, base_name))
        return 1

    manifest, excludes = hashed_set()
    changed = changed_paths(base)
    touched = [p for p in changed if p not in excludes]
    resealed = RECEIPT in changed

    if not touched:
        print("PASS this pull request only touches files the receipt does not hash "
              "(%d changed, all excluded)" % len(changed))
        return 0

    if resealed:
        print("PASS %d hashed file(s) changed and the receipt was re-sealed in the same "
              "pull request" % len(touched))
        return 0

    print("FAIL RESEAL: this pull request changes %d hashed file(s) and does not touch %s.\n"
          % (len(touched), RECEIPT))
    for p in touched[:40]:
        print("    %s" % p)
    if len(touched) > 40:
        print("    ... and %d more" % (len(touched) - 40))
    print("""
The receipt describes a tree by content. Editing one hashed file makes it describe
a tree that no longer exists, and every job that reads it goes red on the merge
commit -- not on this pull request, where it could still be fixed. That is what
happened to `main` on 2026-12-07 (PR #750, five jobs, one root cause).

Re-seal in this branch, so the merge arrives consistent:

    git add -A && git commit -m "wip: reseal point"
    python tools/outsider_rerun.py --inventory-write   # membership, if files were added
    python tools/outsider_rerun.py --run               # four steps, writes the receipt
    python tools/render_outsider_board.py --write       # the board reads the receipt
    python tools/outsider_rerun.py --stamp              # anchor the new receipt
    git add -A && git commit --amend --no-edit

If the change is documentation only and you would rather not re-seal, split it:
land the re-seal together with whatever else moved the tree, and keep the prose
edit out of a tree the receipt answers for.
""")
    return 1


if __name__ == "__main__":
    sys.exit(main())
