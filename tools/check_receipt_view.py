#!/usr/bin/env python3
"""Say which view a receipt was measured in, before anyone quotes it as proof.

`tools/outsider_rerun.py` hashes a tree three ways, and only one of them answers
the question a reviewer is actually asking ("is what I pushed what I got?"):

* **clone** - `.git` is a directory; membership comes from the commit's blobs;
* **worktree** - `.git` is a *file* (a linked worktree); the tree is real but the
  membership list is not the published one;
* **archive** - no `.git` at all; whatever the extractor produced is the tree.

On 2026-12-01 a reseal was judged green inside a linked worktree while CI, on a
full clone, refused the same commit. Nothing was wrong with either run: they
measured different views, and only the clone view can be quoted as "pushed and
verifiable". The hand-run conclusion was right about bytes and wrong about
membership.

This tool refuses to let that mistake stay a matter of memory. It classifies a
checkout, and `--require-clone` exits non-zero for anything else so a script that
wants to quote a receipt cannot quietly do it from the wrong view.

    python tools/check_receipt_view.py --check      # report
    python tools/check_receipt_view.py --require-clone
"""

from __future__ import annotations

import argparse
import os
import sys

VIEW_CLONE = "clone"
VIEW_WORKTREE = "worktree"
VIEW_ARCHIVE = "archive"

WHAT_EACH_VIEW_PROVES = {
    VIEW_CLONE: "membership and bytes both answer to the pushed commit",
    VIEW_WORKTREE: "bytes only; the membership list is this disk's, not the published one",
    VIEW_ARCHIVE: "bytes only, as the extractor wrote them; names may be mangled",
}


def git_kind(root: str) -> str:
    """Return 'clone', 'worktree' or 'archive' for a directory."""
    dot_git = os.path.join(root, ".git")
    if os.path.isdir(dot_git):
        return VIEW_CLONE
    if os.path.isfile(dot_git):
        return VIEW_WORKTREE
    return VIEW_ARCHIVE


def check(root: str) -> int:
    view = git_kind(root)
    print(f"VIEW: {view}")
    print(f"PROVES: {WHAT_EACH_VIEW_PROVES[view]}")
    if view == VIEW_CLONE:
        print("OK a receipt measured here can be quoted as pushed-and-verifiable.")
        return 0
    print("NOT-A-CLONE a receipt measured here describes this disk, not the push.")
    print("HOW TO FIX: clone the branch into a fresh directory (`.git` must be a "
          "directory, not a file) and re-seal there; `git worktree` is not a clone.")
    return 3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".", help="checkout to classify")
    ap.add_argument("--check", action="store_true", help="report the view (default)")
    ap.add_argument("--require-clone", action="store_true",
                    help="exit 3 unless this is a full clone")
    args = ap.parse_args(argv)
    rc = check(os.path.abspath(args.root))
    if args.require_clone and rc != 0:
        print("\nREFUSE: --require-clone was asked and this is not a clone.")
        return 3
    return rc


if __name__ == "__main__":
    sys.exit(main())
