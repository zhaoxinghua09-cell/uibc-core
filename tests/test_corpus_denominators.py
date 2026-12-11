"""What a corpus denominator does with a member it could not read.

Three corpus readers take members from the disk, so a member can be missing in
ways the answer key never describes: a `roots.json` that is not there, a
`card.json` that is not there. Measured before this file existed:

  * `verify-revocation-list --dir` raised `FileNotFoundError` out of
    `judge_corpus` and the CLI printed a traceback and exited **1** -- "FAILED"
    for a corpus nobody had actually judged, plus a stack trace instead of a
    sentence.
  * `verify-agent-card-receipt --dir` already recorded the member as an error
    but still exited **1**, the code for FAILED.

The rule these tests pin: 1 means a member was judged and disagreed; 3 means a
member was never judged; 0 only when every member was judged and agreed.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from uibc_core import revocation_list as rl  # noqa: E402


STATE_NOTHING_REVOKED = {
    "head": "",
    "issuedAt": "",
    "listId": "",
    "revoked": {"agent": [], "build": [], "grant": [], "key": [], "permit": [],
                "sponsor": [], "stream": []},
    "roots": ["AA"],
    "seq": 0,
}


def _revocation_corpus(work, members):
    """members: list of (id, present, expected). A missing one gets no directory."""
    vectors = []
    for ident, present, expected in members:
        case_dir = os.path.join(work, "cases", ident)
        os.makedirs(case_dir, exist_ok=True)
        if present:
            with open(os.path.join(case_dir, "roots.json"), "w", encoding="utf-8") as fh:
                json.dump({"roots": ["AA"]}, fh)
        vectors.append({"id": ident, "path": os.path.join("cases", ident),
                        "lists": [], "expected": expected})
    with open(os.path.join(work, "MANIFEST.json"), "w", encoding="utf-8") as fh:
        json.dump({"vectors": vectors}, fh)
    return work


CONFORMS = {"decision": "accept", "index": None, "reason": "in_force",
            "listDigests": [], "state": STATE_NOTHING_REVOKED}


def _run(*argv):
    return subprocess.run([sys.executable, "-m", "uibc_core.cli", *argv],
                          cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")


class ARevocationMemberThatIsNotThere(unittest.TestCase):
    def test_it_is_a_record_with_an_error_not_a_traceback(self):
        work = _revocation_corpus(tempfile.mkdtemp(prefix="rl-"),
                                 [("ghost", False, CONFORMS)])
        summary = rl.judge_corpus(work)
        self.assertEqual(summary["members"], 1)
        self.assertEqual(summary["unjudged"], 1)
        self.assertEqual(summary["conforming"], 0)
        self.assertIn("error", summary["records"][0]["got"])

    def test_the_corpus_exits_three_where_it_used_to_print_a_stack_trace(self):
        work = _revocation_corpus(tempfile.mkdtemp(prefix="rl-"),
                                 [("ghost", False, CONFORMS)])
        proc = _run("verify-revocation-list", "--dir", work)
        self.assertEqual(proc.returncode, 3, proc.stderr[-400:])
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("could not be judged", proc.stderr)

    def test_the_member_stays_in_the_denominator_and_the_line_says_error(self):
        work = _revocation_corpus(tempfile.mkdtemp(prefix="rl-"),
                                  [("good", True, CONFORMS), ("ghost", False, CONFORMS)])
        report = os.path.join(work, "report.jsonl")
        proc = _run("verify-revocation-list", "--dir", work, "--report", report)
        self.assertEqual(proc.returncode, 3, proc.stderr[-400:])
        self.assertIn("1/2 members conform", proc.stdout)
        with open(report, encoding="utf-8") as fh:
            by_vector = {json.loads(ln)["vector"]: json.loads(ln)
                         for ln in fh if ln.strip()}
        self.assertEqual(by_vector["ghost"]["result"], "ERROR")
        self.assertEqual(by_vector["ghost"]["exit"], 3)
        self.assertIsNone(by_vector["ghost"]["verdict"])
        self.assertEqual(by_vector["good"]["result"], "PASS")
        self.assertEqual(by_vector["good"]["exit"], 0)

    def test_a_judged_member_that_disagrees_is_one_not_three(self):
        wrong = dict(CONFORMS)
        wrong["decision"] = "reject"
        work = _revocation_corpus(tempfile.mkdtemp(prefix="rl-"), [("good", True, wrong)])
        proc = _run("verify-revocation-list", "--dir", work)
        self.assertEqual(proc.returncode, 1, proc.stderr[-400:])

    def test_every_member_judged_and_agreed_is_zero(self):
        work = _revocation_corpus(tempfile.mkdtemp(prefix="rl-"), [("good", True, CONFORMS)])
        proc = _run("verify-revocation-list", "--dir", work)
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])


class AnAgentCardMemberThatIsNotThere(unittest.TestCase):
    def test_it_exits_three_where_it_used_to_exit_one(self):
        work = tempfile.mkdtemp(prefix="acr-")
        with open(os.path.join(work, "MANIFEST.json"), "w", encoding="utf-8") as fh:
            json.dump({"vectors": [{"id": "ghost", "path": "cases/ghost",
                                    "expected": {"decision": "accept",
                                                 "reason": "anything"}}]}, fh)
        proc = _run("verify-agent-card-receipt", "--dir", work)
        self.assertEqual(proc.returncode, 3, proc.stderr[-400:])
        self.assertIn("could not be judged", proc.stderr)


if __name__ == "__main__":
    unittest.main()
