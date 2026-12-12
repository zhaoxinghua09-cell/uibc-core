"""The participation ledger: a zero that would catch its own padding.

The number these tests defend is the one both orders need and neither can
manufacture: how many people outside this project have actually taken part. It
was 0 because nobody had, which is true and unverifiable. These tests are about
the second half of that sentence.
"""

import hashlib
import json
import os

from uibc_core import participation


def _write(root, rel, body):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    return path


def _ledger(root, rows):
    _write(root, "governance/participation/ledger.json",
           json.dumps({"version": 1, "entries": rows}, indent=1))
    return root


def _sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def test_an_empty_ledger_is_a_zero_and_says_so(tmp_path):
    _ledger(str(tmp_path), [])
    rep = participation.report(str(tmp_path))
    assert rep["entries"] == 0
    assert rep["problems"] == []
    assert rep["valid"] is True
    assert rep["rungs_covered"] == 0
    assert "0 entry(ies)" in participation.summary(rep)


def test_a_row_without_a_receipt_is_a_problem_not_a_count(tmp_path):
    root = str(tmp_path)
    _write(root, "docs/fix.md", "# a fix\n")
    _ledger(root, [{"id": "e1", "who": "@someone", "rung": "doc-fix",
                    "artifact": "docs/fix.md", "receipt": "evidence/none.txt",
                    "receipt_sha256": "0" * 64, "no_official_assist": True}])
    rep = participation.report(root)
    assert rep["entries"] == 0
    assert "does not exist" in rep["problems"][0]
    assert "INVALID" in participation.summary(rep)


def test_a_receipt_that_moved_after_the_fact_is_caught(tmp_path):
    root = str(tmp_path)
    _write(root, "docs/fix.md", "# a fix\n")
    receipt = _write(root, "evidence/run.txt", "rc=0\n")
    good = _sha(receipt)
    _write(root, "evidence/run.txt", "rc=0\nedited later\n")
    _ledger(root, [{"id": "e1", "who": "@someone", "rung": "doc-fix",
                    "artifact": "docs/fix.md", "receipt": "evidence/run.txt",
                    "receipt_sha256": good, "no_official_assist": True}])
    rep = participation.report(root)
    assert rep["entries"] == 0
    assert "on disk" in rep["problems"][0] and "in the ledger" in rep["problems"][0]


def test_a_valid_row_counts_and_records_its_rung(tmp_path):
    root = str(tmp_path)
    _write(root, "docs/fix.md", "# a fix\n")
    receipt = _write(root, "evidence/run.txt", "rc=0\n")
    _ledger(root, [{"id": "e1", "who": "@someone", "rung": "doc-fix",
                    "artifact": "docs/fix.md", "receipt": "evidence/run.txt",
                    "receipt_sha256": _sha(receipt), "no_official_assist": True}])
    rep = participation.report(root)
    assert rep["entries"] == 1
    assert rep["problems"] == []
    assert rep["rungs_covered"] == 1
    assert rep["detail"][0]["receipt_sha256"] == _sha(receipt)[:12]


def test_an_implementation_claim_needs_code_not_a_markdown_file(tmp_path):
    root = str(tmp_path)
    _write(root, "docs/claim.md", "we implemented it\n")
    receipt = _write(root, "evidence/run.txt", "rc=0\n")
    _ledger(root, [{"id": "e1", "who": "@someone", "rung": "independent-impl",
                    "artifact": "docs/claim.md", "receipt": "evidence/run.txt",
                    "receipt_sha256": _sha(receipt), "no_official_assist": True}])
    rep = participation.report(root)
    assert rep["entries"] == 0
    assert "needs code as its artifact" in rep["problems"][0]


def test_an_unknown_rung_cannot_be_invented(tmp_path):
    root = str(tmp_path)
    _write(root, "docs/fix.md", "# a fix\n")
    receipt = _write(root, "evidence/run.txt", "rc=0\n")
    _ledger(root, [{"id": "e1", "who": "@someone", "rung": "co-founder",
                    "artifact": "docs/fix.md", "receipt": "evidence/run.txt",
                    "receipt_sha256": _sha(receipt), "no_official_assist": True}])
    rep = participation.report(root)
    assert rep["entries"] == 0
    assert "not on the ladder" in rep["problems"][0]


def test_duplicate_ids_are_refused(tmp_path):
    root = str(tmp_path)
    _write(root, "docs/fix.md", "# a fix\n")
    receipt = _write(root, "evidence/run.txt", "rc=0\n")
    row = {"id": "e1", "who": "@someone", "rung": "doc-fix",
           "artifact": "docs/fix.md", "receipt": "evidence/run.txt",
           "receipt_sha256": _sha(receipt), "no_official_assist": True}
    _ledger(root, [row, dict(row)])
    rep = participation.report(root)
    assert rep["entries"] == 1
    assert "duplicate id" in rep["problems"][0]


def test_no_official_assist_must_be_a_boolean(tmp_path):
    root = str(tmp_path)
    _write(root, "docs/fix.md", "# a fix\n")
    receipt = _write(root, "evidence/run.txt", "rc=0\n")
    _ledger(root, [{"id": "e1", "who": "@someone", "rung": "doc-fix",
                    "artifact": "docs/fix.md", "receipt": "evidence/run.txt",
                    "receipt_sha256": _sha(receipt), "no_official_assist": "yes"}])
    rep = participation.report(root)
    assert rep["entries"] == 0
    assert "must be true or false" in rep["problems"][0]


def test_the_shipped_ledger_validates():
    """The repository's own ledger must survive the rule it publishes."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    rep = participation.report(root)
    assert rep["valid"] is True, rep["problems"]
    assert rep["entries"] == 0  # and it says zero rather than omitting the line


def test_a_padded_row_turns_the_metric_unknown_instead_of_counting_it(tmp_path):
    """The economics page must not be able to inherit a number from a bad row."""
    from uibc_core import econ

    root = str(tmp_path)
    _write(root, "docs/fix.md", "# a fix\n")
    _ledger(root, [{"id": "e1", "who": "@someone", "rung": "doc-fix",
                    "artifact": "docs/fix.md", "receipt": "evidence/missing.txt",
                    "receipt_sha256": "0" * 64, "no_official_assist": True}])
    metric = econ.external_participants(root)
    assert metric["state"] == "UNKNOWN"
    assert metric["value"] is None
    assert "cannot prove themselves" in metric["source"]