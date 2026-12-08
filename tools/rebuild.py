"""One command owns the order in which the generated documents are rebuilt.

Eleven documents in this repository are not written by hand: they are produced
from the tree by a tool, then a receipt is sealed over the result. Three rounds in
a row went red for the same reason, each time a different way:

  * 2026-12-06  `#732` landed after the standing page was rebuilt, so
                `our_standing --check` reported `test_functions 3675 -> 3682`;
  * 2026-12-07  the file inventory was written *before* the new document was
                staged, so `--inventory-check` reported one path git tracks and
                the inventory does not;
  * 2026-12-07  the corpus ledger was not rebuilt after a document moved the
                corpus digest, so two tests said so by name.

Each was fixed by remembering one more step. That is the defect: the order lived
in a person's head and in a paragraph of prose. This file makes it a command.

    python3 tools/rebuild.py --all      # rebuild everything, in order, and stop on failure
    python3 tools/rebuild.py --check    # assert nothing on disk is stale; exit 1 if it is
    python3 tools/rebuild.py --json     # the same check, machine-readable

Two rules the order encodes, which is why it cannot be sorted alphabetically:

  * the corpus ledger (`foreign_to_product`) runs **after** every other writer,
    because it records a digest of what they wrote;
  * the file inventory runs **after** files are staged, because it compares
    against `git ls-files` - `--all` therefore runs it last and says so when the
    index has moved since.

A step that exits 3 is this repository's "cannot judge here" (a missing library).
It is reported as `blocked`, never as green: a check that could not read the bytes
did not find them right.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# (name, argv, artifacts). Order is the point of this file; the tests assert it.
WRITERS = (
    ("index", ["tools/build_evidence_index.py", "--write"], ["docs/EVIDENCE-INDEX.md"]),
    ("reference", ["tools/build_checks_reference.py", "--stdout"], ["docs/CHECKS-REFERENCE.md"]),
    ("standing", ["tools/our_standing.py", "--write"],
     ["docs/OUR-STANDING.md", "docs/our-standing.json"]),
    ("trust", ["tools/trust_check.py", "--write"], ["TRUST-CHECK.md", "trust-check.json"]),
    ("matrix", ["tools/trust_matrix.py", "--write"], ["TRUST-MATRIX.md", "trust-matrix.json"]),
    # After every other writer: it records a digest of what they wrote.
    ("ledger", ["tools/foreign_to_product.py", "--write"], ["docs/foreign-to-product.json"]),
    ("inventory", ["tools/outsider_rerun.py", "--inventory-write"], ["docs/TRACKED-FILES.txt"]),
    # 2026-12-08: `--run` writes three files, not one. The page and the manifest were
    # missing from this list, so `conflict_policy` called them "not generated" and told a
    # human to decide about two files that `make reseal` rewrites anyway. A writer list
    # that under-claims sends exactly the wrong question to a person.
    ("rerun", ["tools/outsider_rerun.py", "--run"],
     ["docs/outsider-rerun-receipt.json", "docs/OUTSIDER-RERUN.md", "docs/OUTSIDER-FILES.txt"]),
    ("stamp", ["tools/outsider_rerun.py", "--stamp"], ["docs/outsider-rerun-receipt.json.ots"]),
    # After the receipt, which it renders.
    ("board", ["tools/render_outsider_board.py", "--write"], ["docs/OUTSIDER-BOARD.html"]),
    # 2026-12-08: the page of every place the suite decides not to run. A skip and a pass
    # print the same word; this writes down which is which, from the test tree's own AST.
    ("skips", ["tools/skip_ledger.py", "--write"], ["docs/SKIP-LEDGER.md"]),
    # 2026-12-09 (round 61): the page of what may move and why. Generated, so it cannot
    # drift from the table two other tools read.
    ("volatile", ["tools/declared_volatile.py", "--write"], ["docs/DECLARED-VOLATILE.md"]),
    ("facts", ["tools/check_doc_facts.py"], []),
)

# (name, argv or None for a stdout comparison, artifacts)
CHECKS = (
    ("index", ["tools/build_evidence_index.py", "--check"], ["docs/EVIDENCE-INDEX.md"]),
    ("reference", None, ["docs/CHECKS-REFERENCE.md"]),
    ("standing", ["tools/our_standing.py", "--check"],
     ["docs/OUR-STANDING.md", "docs/our-standing.json"]),
    ("trust", ["tools/trust_check.py", "--check"], ["TRUST-CHECK.md", "trust-check.json"]),
    ("matrix", ["tools/trust_matrix.py", "--check"], ["TRUST-MATRIX.md", "trust-matrix.json"]),
    ("ledger", ["tools/foreign_to_product.py", "--check"], ["docs/foreign-to-product.json"]),
    ("inventory", ["tools/outsider_rerun.py", "--inventory-check"], ["docs/TRACKED-FILES.txt"]),
    ("receipt", ["tools/outsider_rerun.py", "--check"], ["docs/outsider-rerun-receipt.json"]),
    ("board", ["tools/render_outsider_board.py", "--check"], ["docs/OUTSIDER-BOARD.html"]),
    ("skips", ["tools/skip_ledger.py", "--check"], ["docs/SKIP-LEDGER.md"]),
    ("volatile", ["tools/declared_volatile.py", "--check"], ["docs/DECLARED-VOLATILE.md"]),
    ("facts", ["tools/check_doc_facts.py"], []),
)


def _run(argv, cwd=None, capture=False):
    proc = subprocess.run(
        [sys.executable] + argv,
        cwd=cwd or ROOT,
        capture_output=True if capture else False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc


def compare_text(path: str, fresh: str):
    """None when the file is current, else the first line that differs.

    A separate function on purpose: a drift report that cannot be pointed at a
    line is a report nobody fixes.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            current = fh.read().replace("\r\n", "\n")
    except FileNotFoundError:
        return "missing: %s" % path
    if current == fresh:
        return None
    was, now = current.splitlines(), fresh.splitlines()
    for i, (a, b) in enumerate(zip(was, now), 1):
        if a != b:
            return "stale at line %d: in file %r, fresh %r" % (i, a[:120], b[:120])
    return "stale: file has %d lines, fresh has %d" % (len(was), len(now))


def receipt_hint(blob: str) -> str:
    """The rule that cost three rounds, said at the place the failure is read.

    A receipt hashes HEAD blobs rather than the working tree, so adding one tracked
    path moves `file count` and the next stamp is a pass short. That was written in
    a document and skipped by a person three times; it is appended to the failure
    line now. Empty string when the failure is something else - a hint that shows up
    on every red is noise, and noise is how the real one gets skipped.
    """
    if "file count moved" in blob:
        return (" | next step: one extra `rebuild.py --all` after committing - a tracked path moved, "
                "and the receipt counts paths from HEAD")
    if "receipt describes" in blob:
        return (" | next step: commit the documents, then `rebuild.py --all` again - the receipt names "
                "a commit, not the disk")
    return ""


def check() -> dict:
    rows = []
    for name, argv, artifacts in CHECKS:
        if argv is None:
            # The reference sheet has no --check of its own: it writes to stdout.
            proc = _run(["-c", "import runpy,sys; runpy.run_path('tools/build_checks_reference.py', run_name='__main__')"],
                        capture=True)
            fresh = proc.stdout
            drift = compare_text(os.path.join(ROOT, artifacts[0]), fresh)
            rows.append({"step": name, "ok": drift is None, "blocked": False,
                         "detail": drift or "current", "artifacts": list(artifacts)})
            continue
        proc = _run(argv, capture=True)
        out = (proc.stdout or "").strip().splitlines()
        err = (proc.stderr or "").strip().splitlines()
        detail = (out or err or [""])[-1][:300]
        if proc.returncode != 0 and name == "receipt":
            detail = detail + receipt_hint("\n".join(out + err))
        rows.append({
            "step": name,
            "ok": proc.returncode == 0,
            "blocked": proc.returncode == 3,
            "detail": detail,
            "artifacts": list(artifacts),
        })
    failed = [r["step"] for r in rows if not r["ok"] and not r["blocked"]]
    blocked = [r["step"] for r in rows if r["blocked"]]
    if failed:
        verdict = "stale: " + ", ".join(failed)
    elif blocked:
        verdict = "blocked: " + ", ".join(blocked) + " (could not judge here)"
    else:
        verdict = "every generated document is current"
    return {"schema": "uibc-rebuild/1", "steps": rows, "failed": failed,
            "blocked": blocked, "verdict": verdict,
            "pass": not failed,
            "what_this_is": ("the eleven generated documents, checked in the order they have "
                             "to be rebuilt in, by the tools that own them"),
            "limit": ("green means the files on disk agree with this tree; it does not mean "
                      "the receipt was stamped, and it does not make the tree green")}


def rebuild(skip=(), refuse_empty_stdout: bool = False) -> int:
    """Rebuild every writer, minus the names in `skip`.

    `skip` exists because two of the eleven steps cost what they cost for a reason
    that is not about this file: `rerun` runs the whole test suite (about ten minutes
    here), `stamp` asks a timestamp service over the network. A convergence question
    ("does a second pass change anything?") does not need either to answer, and CI
    cannot have neither. Skipping one of them is named loudly, never silent: the
    caller prints what it left out.
    """
    ran = 0
    for name, argv, artifacts in WRITERS:
        if name in skip:
            print("skipped: %s (asked for by the caller; it does not run here)" % name)
            continue
        ran += 1
        if argv[-1] == "--stdout":
            # Always the same shell habit that produced the drift: redirect stdout.
            proc = _run(["-c", "import runpy; runpy.run_path('tools/build_checks_reference.py', run_name='__main__')"],
                        capture=True)
            if proc.returncode == 3:
                print("blocked: %s (cannot judge here; nothing written by it)" % name)
                continue
            if proc.returncode != 0:
                print("FAILED %s (rc=%d): %s" % (name, proc.returncode,
                                                 (proc.stderr or "").strip()[-300:]))
                return 1
            if refuse_empty_stdout and not proc.stdout.strip():
                # 2026-12-09: docs/CHECKS-REFERENCE.md was found at 0 bytes twice on one
                # afternoon, both times with the suite running in the same tree. The
                # writer had exited 0 and printed nothing, and the redirect below wrote
                # that nothing over a 6407-byte tracked document - the tree then looked
                # edited with no tool admitting it. A writer that prints nothing has not
                # judged anything; refuse to record it.
                print("REFUSED %s: it printed nothing, and an empty sheet is not a finding "
                      "(nothing written)" % name)
                return 1
            path = os.path.join(ROOT, artifacts[0])
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(proc.stdout)
            print("written: %s (%d bytes)" % (path, len(proc.stdout.encode("utf-8"))))
            continue
        proc = _run(argv, capture=False)
        if proc.returncode == 3:
            print("blocked: %s (cannot judge here; nothing written by it)" % name)
            continue
        if proc.returncode != 0:
            print("FAILED %s (rc=%d) - stopping: the rest would be built on a broken step"
                  % (name, proc.returncode))
            return 1
    print("REBUILD OK (%d steps)" % ran)
    return 0


LOCK_NAME = ".rebuild.lock"


def acquire_lock(path: str = LOCK_NAME):
    """Only one writer at a time. Returns the open handle, or None if taken.

    Reads never lock: `--check` only compares bytes, and two readers cannot
    corrupt each other. Writers do: on 2026-12-07 a full suite and a `--all`
    ran side by side, the suite read a half-written page, and the run was
    reported as a repository defect rather than as two commands sharing one
    working tree.

    The lock is advisory and per working tree. It says nothing about another
    clone on another machine - the project has no shared filesystem to lock.
    """
    fh = open(path, "w")
    try:
        if os.name == "nt":  # Windows: byte-range lock, same contract
            import msvcrt

            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def release_lock(fh) -> None:
    if fh is None:
        return
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def plan(head=None, as_json=False):
    """Print the sequence a human has to run, and what is stale right now.

    The order is the part people get wrong: the receipt reads blobs from HEAD, so the
    documents must be committed before the receipt is stamped, and a new tracked path
    needs one extra stamp after that. Printed, not performed - a tool that commits on
    its own is a tool that can hide what it changed.
    """
    doc = check()
    stale = [r["step"] for r in doc["steps"] if not r["ok"] and not r["blocked"]]
    blocked = [r["step"] for r in doc["steps"] if r["blocked"]]
    # Only stale steps: a blocked step is one this machine cannot judge, and listing its
    # files as "would change" would promise a write that will not happen.
    moved = [a for r in doc["steps"] if not r["ok"] and not r["blocked"] for a in r.get("artifacts", [])]
    if as_json:
        # The same plan, for a machine. `writes` is stated rather than implied: a caller
        # that pipes this into something must be able to see that the plan made no writes.
        # `stale` and `blocked` stay separate for the same reason they do in the text: a
        # blocked step is one this machine cannot judge, and calling it stale would invite
        # someone to "fix" a step that was never wrong.
        print(json.dumps({
            "head": head or _head_sha(),
            # `ok` means what `--check` returning 0 means: every step this machine can
            # judge is up to date. A blocked step is one it cannot judge, so it is not a
            # reason to call the tree stale - the first version of this field called it
            # not ok while --check exited 0, and the json was the one that was wrong.
            "ok": not stale,
            "stale": stale,
            "blocked": blocked,
            "would_change": list(dict.fromkeys(moved)),
            "steps": [
                {"order": 1, "run": "%s tools/rebuild.py --all" % _python(),
                 "then": 'git add -A && git commit -m "docs: rebuild (<what moved>)"'},
                {"order": 2, "run": "%s tools/rebuild.py --all" % _python(),
                 "then": 'git add -A && git commit -m "chore: reseal after the file count moved"'},
                {"order": 3, "run": "%s tools/rebuild.py --stable" % _python(),
                 "then": "two consecutive green checks, or UNSTABLE"},
            ],
            "writes": False,
        }, indent=1))
        return 0
    print("REBUILD PLAN (nothing is written by this command)")
    print("  head            %s" % (head or _head_sha()))
    print("  stale now       %s" % (", ".join(stale) if stale else "none"))
    print("  blocked here    %s" % (", ".join(blocked) if blocked else "none"))
    print("  artefacts that would change:")
    for a in dict.fromkeys(moved):
        print("    %s" % a)
    print("  then, by hand:")
    print("    1  %s tools/rebuild.py --all" % _python())
    print("       git add -A && git commit -m \"docs: rebuild (<what moved>)\"")
    print("    2  %s tools/rebuild.py --all        # the receipt names the commit above" % _python())
    print("       git add -A && git commit -m \"chore: reseal after the file count moved\"")
    print("    3  %s tools/rebuild.py --stable      # two consecutive green checks, or UNSTABLE" % _python())
    print("  if step 3 says the receipt is stale, a tracked path moved: repeat step 2 once.")
    return 0


def _head_sha():
    import subprocess

    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).decode().strip()
    except Exception:
        return "(unknown)"


def _python():
    import sys

    return os.path.basename(sys.executable) if sys.executable else "python3"


def stable_line(blocked=None):
    """What `--stable` may say after two agreeing passes.

    Measured 2026-12-08: this printed "REBUILD STABLE: two consecutive checks green"
    while the grid it had just judged was `blocked: matrix (could not judge here)` -
    Python 3.13 on a host with no `cryptography`. The two passes did agree, so the
    stability claim was true; the word "green" was not, and it is the word people quote.
    Stability and green are two different claims, and this line now makes only the
    one it can pay for.
    """
    blocked = list(blocked or [])
    if not blocked:
        return "REBUILD STABLE: two consecutive checks green"
    return ("REBUILD STABLE: two consecutive checks agree, but %d step(s) were blocked here "
            "(%s) - stability is not a verdict, and this run is not green"
            % (len(blocked), ", ".join(blocked)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--skip", default="",
                    help="comma-separated writer names to leave out of --all (e.g. rerun,stamp)")
    ap.add_argument("--plan", action="store_true",
                    help="print the reseal sequence and what is stale; writes nothing")
    ap.add_argument("--stable", action="store_true",
                    help="run --check twice; two consecutive green runs are the convergence rule")
    args = ap.parse_args()
    if args.plan:
        return plan(as_json=args.json)
    if args.all:
        lock = acquire_lock()
        if lock is None:
            print("REBUILD BUSY: another rebuild holds %s - one writer per working tree" % LOCK_NAME)
            return 4
        skip = tuple(n.strip() for n in (args.skip or "").split(",") if n.strip())
        unknown = [n for n in skip if n not in {w[0] for w in WRITERS}]
        if unknown:
            print("REBUILD FAIL: --skip names no writer: %s" % ", ".join(unknown))
            release_lock(lock)
            return 2
        try:
            rc = rebuild(skip, refuse_empty_stdout=True)
        finally:
            release_lock(lock)
        return rc
    if args.stable:
        blocked = []
        for attempt in (1, 2):
            doc = check()
            print("stable pass %d: %s" % (attempt, doc["verdict"]))
            blocked = [r["step"] for r in doc["steps"] if r.get("blocked")]
            if not doc["pass"]:
                print("REBUILD UNSTABLE: pass %d failed; two consecutive green runs are required" % attempt)
                return 1
        print(stable_line(blocked))
        return 0
    if args.check or args.json:
        doc = check()
        if args.json:
            print(json.dumps(doc, indent=2, ensure_ascii=False))
        else:
            for r in doc["steps"]:
                mark = "ok" if r["ok"] else ("blocked" if r["blocked"] else "STALE")
                print("%-10s %-8s %s" % (r["step"], mark, r["detail"]))
            print("REBUILD %s: %s" % ("OK" if doc["pass"] else "FAIL", doc["verdict"]))
        return 0 if doc["pass"] else 1
    ap.print_usage()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
