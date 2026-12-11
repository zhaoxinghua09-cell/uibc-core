"""One command that names the obligation you forgot, instead of a red CI.

Four checks in this repository go stale for the same reason: a file changed and
something that describes the file set was not re-made. The failure always
arrives later, on a machine that cannot explain it:

* `docs/TRACKED-FILES.txt` lists git-tracked paths; a new tracked file that is
  not in it is a membership mismatch (`MEMBERSHIP DISAGREES` in the outsider
  check);
* `docs/EVIDENCE-INDEX.md` counts `def test_*`; adding tests moves the count and
  the page goes stale (`test_evidence_index`, `test_doc_facts_cite`);
* `docs/outsider-rerun-receipt.json` describes a commit's blobs, so it is only
  current until the next commit that touches a digested file;
* and none of the three describe an uncommitted edit at all - they read HEAD, so
  a swallowed commit leaves all three certifying a tree that is not on disk.

On 2026-12-01 two of these cost five red CI jobs apiece, twice, because the
order was remembered and not enforced. This tool is the enforcement: it runs the
checks that already exist and prints the exact command that repairs each one.

    python tools/check_prepush_obligations.py           # report, exit 0/1
    python tools/check_prepush_obligations.py --verbose # show every check

Nothing here re-implements a check. Each entry delegates, so the authority stays
where it already was.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACKED = os.path.join(HERE, "docs", "TRACKED-FILES.txt")
INVENTORY_NOTE = "docs/TRACKED-FILES.txt"


def tracked_paths(root: str) -> list[str]:
    """Tracked paths, unquoted and NUL-separated.

    `git ls-files` quotes non-ASCII names by default (`"docs/LGD-MedAI_\\351..."`),
    which does not match the UTF-8 names the inventory holds - a comparison that
    reported three invented mismatches on 2026-12-01 before this was pinned.
    `-z` plus `core.quotepath=false` gives the bytes the inventory stores.
    """
    out = subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", "ls-files", "-z"],
                         capture_output=True)
    if out.returncode != 0:
        return []
    text = out.stdout.decode("utf-8", errors="replace")
    return [p for p in text.split("\0") if p.strip()]


def listed_paths():
    if not os.path.exists(TRACKED):
        return []
    with open(TRACKED, encoding="utf-8") as fh:
        return [line.strip() for line in fh if line.strip()]


def membership_gap(root: str):
    """Return (missing_from_list, listed_but_gone)."""
    now = set(tracked_paths(root))
    listed = set(listed_paths())
    return sorted(now - listed), sorted(listed - now)


def uncommitted(root: str):
    """Paths git reports as changed but not committed, `-z` so names stay literal.

    `-uall` because the default collapses a new directory to `docs/`, which hides
    however many files are actually inside it.
    """
    proc = subprocess.run(["git", "status", "--porcelain", "-z", "-uall"], cwd=root,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return []
    return [p[3:] for p in proc.stdout.split("\0") if p.strip()]


def delegate(cmd):
    proc = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    tail = (proc.stdout or proc.stderr or "").strip().splitlines()
    return proc.returncode, (tail[-1][:160] if tail else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=HERE)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--skip-slow", action="store_true",
                    help="skip the receipt check (it walks the whole tree)")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)

    problems = []

    # 0. Is there anything to push at all? On 2026-12-01 this tool printed
    #    "PREPUSH OK" while four edited files sat uncommitted: a `git commit`
    #    argument was swallowed by a shell wrapper, nothing was recorded, and the
    #    gate happily certified the previous commit. Every check below reads HEAD,
    #    so a dirty tree makes them all describe a commit that is about to be
    #    contradicted by the one you meant to push.
    changed = uncommitted(root)
    if changed:
        problems.append(("working tree",
                         f"{len(changed)} uncommitted change(s): {', '.join(changed[:5])}"
                         + (" ..." if len(changed) > 5 else ""),
                         ["git add -A", "git commit -m '<what you changed and why>'",
                          "python tools/check_prepush_obligations.py"]))
    elif args.verbose:
        print("OK   working tree: clean (these checks certify HEAD)")

    missing, gone = membership_gap(root)
    if missing or gone:
        detail = ", ".join((missing[:5] or gone[:5]))
        tail = " ..." if len(missing) + len(gone) > 5 else ""
        problems.append(
            ("membership", f"git tracks {len(missing)} path(s) not listed and "
                           f"{len(gone)} listed path(s) gone: {detail}{tail}",
             ["python tools/outsider_rerun.py --inventory-write",
              "git add " + INVENTORY_NOTE, "git commit -m 'docs: inventory'"]))
    else:
        if args.verbose:
            print("OK   membership: git-tracked paths and %s agree" % INVENTORY_NOTE)

    rc, tail = delegate([sys.executable, "tools/build_evidence_index.py", "--check"])
    if rc != 0:
        problems.append(("evidence index",
                         f"docs/EVIDENCE-INDEX.md is stale ({tail})",
                         ["python tools/build_evidence_index.py --write",
                          "git add docs/EVIDENCE-INDEX.md", "git commit -m 'docs: rebuild index'"]))
    elif args.verbose:
        print("OK   evidence index: current")

    rc, tail = delegate([sys.executable, "tools/bundle_tamper_check.py", "--check"])
    if rc != 0:
        problems.append(("tamper corpus",
                         f"the tamper matrix no longer matches the format ({tail})",
                         ["python tools/bundle_tamper_check.py --write",
                          "git add docs/bundle-tamper.json docs/BUNDLE-TAMPER.md",
                          "git commit -m 'docs: rebuild tamper corpus'"]))
    elif args.verbose:
        print("OK   tamper corpus: current")

    rc, tail = delegate([sys.executable, "tools/access_gate.py", "--check"])
    if rc != 0:
        problems.append(("accessibility report",
                         f"the access report no longer matches the tree ({tail})",
                         ["python tools/access_gate.py",
                          "git add governance/access-report.json docs/ACCESSIBILITY.md",
                          "git commit -m 'docs: rebuild access report'"]))
    elif args.verbose:
        print("OK   accessibility report: current")

    rc, tail = delegate([sys.executable, "tools/econ_gate.py", "--check"])
    if rc != 0:
        problems.append(("economics report",
                         f"the ecosystem report no longer matches the tree ({tail})",
                         ["python tools/econ_gate.py",
                          "git add governance/econ-report.json docs/ECOSYSTEM.md",
                          "git commit -m 'docs: rebuild ecosystem report'"]))
    elif args.verbose:
        print("OK   economics report: current")

    rc, tail = delegate([sys.executable, "tools/autonomy_gate.py", "--check"])
    if rc != 0:
        problems.append(("autonomy report",
                         f"the autonomy report no longer matches the tree ({tail})",
                         ["python tools/autonomy_gate.py",
                          "git add governance/autonomy-report.json docs/AUTONOMY.md",
                          "git commit -m 'docs: rebuild autonomy report'"]))
    elif args.verbose:
        print("OK   autonomy report: current")

    if not args.skip_slow:
        rc, tail = delegate([sys.executable, "tools/outsider_rerun.py", "--check"])
        if rc != 0:
            problems.append(("receipt",
                             f"the outsider receipt no longer describes this commit ({tail})",
                             ["python tools/outsider_rerun.py --run",
                              "python tools/outsider_rerun.py --stamp",
                              "python tools/render_outsider_board.py --write",
                              "git add -A", "git commit -m 'docs: re-seal'"]))
        elif args.verbose:
            print("OK   receipt: matches this commit")

    if not problems:
        print("PREPUSH OK: nothing here would go stale on the next push.")
        return 0

    print(f"PREPUSH {len(problems)} obligation(s) unmet")
    for i, (name, why, fix) in enumerate(problems, 1):
        print(f"\n{i}. {name}: {why}")
        print("   HOW TO FIX, in this order:")
        for cmd in fix:
            print(f"     {cmd}")
    print("\nOrder matters: the inventory is digested, so seal the receipt after "
          "its commit, then commit only the excluded docs.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
