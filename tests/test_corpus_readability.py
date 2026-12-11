"""A corpus that cannot be assembled, and a line whose exit contradicts its own verdict.

Two findings, both measured on 683cfedf before this file existed.

1. Three `--dir` readers crashed when the corpus had no readable `MANIFEST.json`:
`verify-delegation-chain`, `verify-delegator-right` and `verify-refusal-reason`
each printed a `FileNotFoundError` traceback and exited 1. Refusal-reason crashed
the same way on a *member* whose `record.json` was not there.

2. `verify-revocation-delta --suite` wrote a report line for a case whose answer
key expects a refusal like this::

    {"decision": "reject", "result": "FAIL", "exit": 0}

while `interop/revocation-delta-report.schema.json` says "0 for accept, 1 for
reject... A refusal never exits 0". The same loop in `verify-delegation-chain`
did it with deny. A gate reading the line saw an approval.

The rule these tests pin: a line's exit follows the verdict on the same line, and
a corpus that could not be assembled is 3 -- never a traceback, never 1.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)


def _run(*argv):
    return subprocess.run([sys.executable, "-m", "uibc_core.cli", *argv],
                          cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")


def _delegation_corpus(members):
    """members: list of (id, expected). No member directory is created."""
    work = tempfile.mkdtemp(prefix="dc-")
    with open(os.path.join(work, "MANIFEST.json"), "w", encoding="utf-8") as fh:
        json.dump({"suite": "delegation-chain/v1",
                   "vectors": [{"id": ident, "path": os.path.join("cases", ident),
                                "expected": expected}
                               for ident, expected in members]}, fh)
    return work


def _delegator_corpus(members):
    work = tempfile.mkdtemp(prefix="dr-")
    vectors = [{"id": ident, "path": os.path.join("cases", ident), "expected": expected,
                "files": {}} for ident, expected in members]
    rendered = (json.dumps(vectors, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode()
    with open(os.path.join(work, "MANIFEST.json"), "w", encoding="utf-8") as fh:
        json.dump({"suite": "delegator-right/v1", "vectors": vectors,
                   "corpusDigest": hashlib.sha256(rendered).hexdigest()}, fh)
    return work


def _refusal_corpus(members):
    work = tempfile.mkdtemp(prefix="rr-")
    with open(os.path.join(work, "MANIFEST.json"), "w", encoding="utf-8") as fh:
        json.dump({"suite": "refusal-reason-priority/v1",
                   "vectors": [{"id": ident, "path": os.path.join("cases", ident),
                                "expected": expected, "retained": {}, "files": {}}
                               for ident, expected in members]}, fh)
    return work


DENY = {"decision": "deny", "reason": "malformed_record"}


class ACorpusThatCannotBeAssembled(unittest.TestCase):
    def test_delegation_chain_without_a_manifest_is_three_not_a_traceback(self):
        proc = _run("verify-delegation-chain", "--dir", tempfile.mkdtemp(prefix="dc-empty-"))
        self.assertEqual(proc.returncode, 3, proc.stderr[-400:])
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("cannot read the corpus", proc.stderr)

    def test_delegator_right_without_a_manifest_is_three_not_a_traceback(self):
        proc = _run("verify-delegator-right", "--dir", tempfile.mkdtemp(prefix="dr-empty-"))
        self.assertEqual(proc.returncode, 3, proc.stderr[-400:])
        self.assertNotIn("Traceback", proc.stderr)

    def test_refusal_reason_without_a_manifest_is_three_not_a_traceback(self):
        proc = _run("verify-refusal-reason", "--dir", tempfile.mkdtemp(prefix="rr-empty-"))
        self.assertEqual(proc.returncode, 3, proc.stderr[-400:])
        self.assertNotIn("Traceback", proc.stderr)

    def test_a_member_whose_record_is_not_there_is_three_and_named(self):
        for command, work in (
            ("verify-delegation-chain", _delegation_corpus([("ghost", DENY)])),
            ("verify-delegator-right", _delegator_corpus([("ghost", DENY)])),
            ("verify-refusal-reason", _refusal_corpus([("ghost", DENY)])),
        ):
            with self.subTest(command=command):
                proc = _run(command, "--dir", work)
                self.assertEqual(proc.returncode, 3, proc.stderr[-400:])
                self.assertNotIn("Traceback", proc.stderr)
                self.assertIn("could not be judged", proc.stderr)


class ALineWhoseExitContradictsItsVerdict(unittest.TestCase):
    def test_a_conforming_refusal_still_writes_one_delta(self):
        work = tempfile.mkdtemp(prefix="rd-")
        suite = os.path.join(work, "suite.json")
        with open(suite, "w", encoding="utf-8") as fh:
            json.dump([{"id": "r1", "roots": ["AA"], "lists": [{}],
                        "expected": {"refused": "revocation_list_shape", "index": 0}}], fh)
        report = os.path.join(work, "report.jsonl")
        proc = _run("verify-revocation-delta", "--suite", suite, "--report", report)
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
        with open(report, encoding="utf-8") as fh:
            line = json.loads(next(ln for ln in fh if ln.strip()))
        self.assertEqual(line["decision"], "reject")
        self.assertEqual(line["exit"], 1)

    def test_an_unreadable_suite_is_three_delta(self):
        proc = _run("verify-revocation-delta", "--suite",
                    os.path.join(tempfile.mkdtemp(prefix="rd-"), "absent.json"))
        self.assertEqual(proc.returncode, 3, proc.stderr[-400:])


if __name__ == "__main__":
    unittest.main()
