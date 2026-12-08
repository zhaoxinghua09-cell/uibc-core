"""Mount the peer's corpora and run the tests that read them.

The seven environment variables in `docs/SKIP-LEDGER.md` are corpora this project refuses
to vendor: a corpus copied into our tree would stop being theirs. So the tests behind them
skip everywhere - in a checkout, in CI, in an sdist - unless somebody mounts the material
and points the variable at it.

Round 43 did that by hand, six variables and a long command line. This tool is that
command, so the next run is one line and the reading is the same shape every time.

    python tools/mount_corpora.py --clone     # clone into a temp dir, run, report
    python tools/mount_corpora.py --dir /path # use a clone already on disk
    python tools/mount_corpora.py --plan      # print what would run, touch nothing

It never claims more than it ran: a corpus that is not on disk is reported as NOT
MOUNTED, and the five tests that need `probity-records` say so - that package does not
answer an anonymous clone, so those five have never run here.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: variable -> (path inside the vectors repository, test file). The seventh points at
#: another repository, which is why it is singled out rather than mapped.
CORPORA = [
    ("UIBC_AGENT_CARD_RECEIPT_CORPUS", "corpora/vectors-agent-card-receipt",
     "tests/test_agent_card_receipt_corpus.py"),
    ("UIBC_AUTHORITY_AT_DISPATCH_CORPUS", "corpora/vectors-authority-at-dispatch",
     "tests/test_authority_at_dispatch_corpus.py"),
    ("UIBC_DELEGATION_CHAIN_CORPUS", "corpora/vectors-delegation-chain",
     "tests/test_delegation_chain_corpus.py"),
    ("UIBC_DELEGATOR_RIGHT_CORPUS", "corpora/vectors-delegator-right",
     "tests/test_delegator_right_corpus.py"),
    ("UIBC_KEY_REVOCATION_CORPUS", "corpora/vectors-key-revocation-list",
     "tests/test_key_revocation_list_corpus.py"),
    ("UIBC_REFUSAL_REASON_CORPUS", "corpora/vectors-refusal-reason-priority",
     "tests/test_refusal_reason_corpus.py"),
]

#: Named so the gap cannot disappear into the total.
NOT_MOUNTABLE = ("UIBC_REVOCATION_DELTA_CORPUS",
                 "probity-records/vectors/shared/revocation.json",
                 "tests/test_revocation_delta_corpus.py",
                 5,
                 "that repository does not answer an anonymous clone")

VECTORS_REPO = "https://github.com/probityai/agent-evidence-vectors"


def plan(directory=None):
    rows = []
    for var, rel, test in CORPORA:
        path = os.path.join(directory, rel) if directory else rel
        rows.append({"variable": var, "path": path, "test": test,
                     "mounted": bool(directory) and os.path.isdir(path)})
    return rows


def run(directory, python=None):
    python = python or sys.executable
    env = dict(os.environ)
    out = []
    for row in plan(directory):
        if not row["mounted"]:
            out.append(dict(row, status="NOT MOUNTED", passed=0, failed=0))
            continue
        env[row["variable"]] = row["path"]
        proc = subprocess.run([python, "-m", "pytest", row["test"], "-q"],
                              cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
        tail = (proc.stdout or "").strip().splitlines()
        counts = {}
        for line in reversed(tail):
            for word in ("passed", "failed", "skipped", "error"):
                if word in line:
                    counts[word] = int(line.split(word)[0].strip().split()[-1] or 0)
            if counts:
                break
        out.append(dict(row, status="PASS" if proc.returncode == 0 else "FAIL",
                        passed=counts.get("passed", 0), failed=counts.get("failed", 0),
                        tail=tail[-1] if tail else ""))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", help="a clone of the vectors repository already on disk")
    ap.add_argument("--clone", action="store_true", help="clone into a temporary directory")
    ap.add_argument("--plan", action="store_true", help="print the mapping, touch nothing")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.plan or not (a.dir or a.clone):
        rows = plan(a.dir)
        if a.json:
            print(json.dumps({"rows": rows, "not_mountable": NOT_MOUNTABLE}, indent=1))
            return 0
        else:
            for r in rows:
                print("%-34s %-46s %s" % (r["variable"], r["path"],
                                          "mounted" if r["mounted"] else "not mounted"))
            print("%-34s %-46s %s" % (NOT_MOUNTABLE[0], NOT_MOUNTABLE[1], NOT_MOUNTABLE[4]))
        print("\n%d corpora map to the vectors repository; %d tests need a package that "
              "does not answer an anonymous clone." % (len(CORPORA), NOT_MOUNTABLE[3]))
        return 0

    directory = a.dir
    if a.clone:
        directory = tempfile.mkdtemp(prefix="uibc-corpora-")
        proc = subprocess.run(["git", "clone", "--depth", "1", VECTORS_REPO, directory],
                              capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            print("could not clone %s: %s" % (VECTORS_REPO, (proc.stderr or "").strip()[:200]))
            return 2
        head = subprocess.run(["git", "-C", directory, "rev-parse", "HEAD"],
                              capture_output=True, text=True, encoding="utf-8").stdout.strip()
        print("mounted %s at %s" % (VECTORS_REPO, head))

    rows = run(directory)
    bad = 0
    for r in rows:
        mark = {"PASS": "ok  ", "FAIL": "FAIL", "NOT MOUNTED": "----"}[r["status"]]
        print("%s %-34s %3d passed %2d failed  %s" % (mark, r["variable"], r["passed"],
                                                     r["failed"], r["tail"] or r["status"]))
        if r["status"] == "FAIL":
            bad += 1
    print("\n%d of %d corpora mounted and green; %s not mounted (%d tests) - %s"
          % (sum(1 for r in rows if r["status"] == "PASS"), len(rows),
             NOT_MOUNTABLE[0], NOT_MOUNTABLE[3], NOT_MOUNTABLE[4]))
    return 0 if bad == 0 and any(r["status"] == "PASS" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
