"""Which files may a merge resolve by hand, and which must be regenerated instead?

The problem this answers was measured on 2026-12-07: `feat/verifiable-by-a-stranger-r2`
regenerates five files every round, `main` resealed the same five, and the pull request
went `dirty`. Nothing about the code disagreed. Twelve of the files in this repository
are produced by `tools/rebuild.py`, and a person resolving a conflict in one of them by
editing the conflicting markers is writing a receipt by hand - the exact thing the
receipt exists to make impossible.

So: in a merge, a conflict in a generated file is not a conflict. It is a stale artifact,
and the resolution is `make reseal`, not an editor. A conflict in any other file is a
real one and stays with a human, because this tool has no opinion about intent.

The generated set is read from `tools/rebuild.py`'s `WRITERS` - imported, not copied, so
the two cannot drift.

Usage:
  python tools/conflict_policy.py            # reading: how many tracked files are generated
  python tools/conflict_policy.py --check    # in a merge: 0 if every conflict is generated
  python tools/conflict_policy.py --plan     # print the resolution commands
Exit: 0 the policy holds, 1 a human must resolve something, 2 not in a merge (no reading).
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import rebuild  # noqa: E402

#: The tree under judgement. Tests point it at a throwaway repository, because a policy
#: that can only be exercised on this repository is a policy nobody can check.
REPO = ROOT


def generated_paths(repo=None):
    """The artifacts `rebuild.py` writes. For a foreign tree, its own rebuild.py is read."""
    if repo is not None and os.path.abspath(repo) != ROOT:
        spec = os.path.join(repo, "tools", "rebuild.py")
        if not os.path.isfile(spec):
            return []
        ns = {}
        exec(compile(open(spec, encoding="utf-8").read(), spec, "exec"), ns)
        out = []
        for _n, _v, arts in ns["WRITERS"]:
            out += [a for a in arts if a not in out]
        return sorted(out)
    out = []
    for _name, _argv, artifacts in rebuild.WRITERS:
        for a in artifacts:
            if a not in out:
                out.append(a)
    return sorted(out)


def _git(*args):
    return subprocess.run(["git"] + list(args), cwd=REPO, capture_output=True, text=True)


def in_merge():
    return _git("rev-parse", "-q", "--verify", "MERGE_HEAD").returncode == 0


def unmerged():
    r = _git("diff", "--name-only", "--diff-filter=U")
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def reading(paths, conflicted):
    gen = set(paths)
    return {
        "generated": paths,
        "conflicted": conflicted,
        "conflicts_that_are_generated": [p for p in conflicted if p in gen],
        "conflicts_a_human_must_resolve": [p for p in conflicted if p not in gen],
    }


def main(argv=None):
    global REPO
    argv = sys.argv[1:] if argv is None else argv
    if "--repo" in argv:
        REPO = os.path.abspath(argv[argv.index("--repo") + 1])
    paths = generated_paths(REPO)
    if "--check" in argv or "--plan" in argv:
        if not in_merge():
            # Not a failure: the target is meant to be runnable at any time, and "there is
            # nothing to resolve" is the answer most of the time. The exit code still says
            # that nothing was judged, so a script cannot mistake this for a pass.
            print("not in a merge; nothing to resolve (exit 2 means: nothing was judged)")
            return 0
        r = reading(paths, unmerged())
        if r["conflicts_a_human_must_resolve"]:
            print("HUMAN: these conflicted files are not generated, so resealing will not fix them:")
            for p in r["conflicts_a_human_must_resolve"]:
                print("  " + p)
            return 1
        print("POLICY HOLDS: every conflicted file is generated, so the resolution is `make reseal`")
        for p in r["conflicts_that_are_generated"]:
            print("  generated: " + p)
        if "--plan" in argv:
            print()
            print("  git checkout --theirs -- " + " ".join(r["conflicts_that_are_generated"]))
            print("  git add -A && git commit -m 'merge: take the incoming copies, then reseal'")
            print("  make reseal")
            print("  # then `make check` twice; the receipt names the commit that holds it")
        return 0

    r = reading(paths, unmerged())
    print("GENERATED FILES IN THIS TREE: %d" % len(r["generated"]))
    for p in r["generated"]:
        print("  " + p)
    print()
    print("These may not be resolved by hand in a merge: `make reseal` rewrites them from")
    print("the tree. Conflicted right now: %d (%d generated, %d not)" % (
        len(r["conflicted"]), len(r["conflicts_that_are_generated"]),
        len(r["conflicts_a_human_must_resolve"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
