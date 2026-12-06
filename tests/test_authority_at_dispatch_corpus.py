"""The peer's authority-at-dispatch corpus, read by this reader.

The fourteen cases live in ``probityai/agent-evidence-vectors`` under
``corpora/vectors-authority-at-dispatch`` and not here: a corpus copied into our
tree would stop being theirs. Set ``UIBC_AUTHORITY_AT_DISPATCH_CORPUS`` to that
directory to run this.

Three different things are checked, and only the first is about agreement:

1. every member's verdict matches the answer key — four allowances and ten refusals, so a reader
   that answered the same thing to every member scores at most four;
2. the bytes read are the bytes published: each case's ``record.json`` and ``dispatched.bin``
   equal the digests the manifest declares, and the manifest's own ``corpusDigest`` is recomputed
   over its entries before any case runs — a pass cannot come from a locally edited fixture;
3. a refusal names the check that failed, in the suite's own vocabulary, so an operator holding a
   refused dispatch has something to re-paper.
"""

from __future__ import annotations

import json
import os
import shutil

import pytest

from uibc_core import authority_at_dispatch as aad

CORPUS = os.environ.get("UIBC_AUTHORITY_AT_DISPATCH_CORPUS")

needs_corpus = pytest.mark.skipif(
    not CORPUS or not os.path.isdir(CORPUS or ""),
    reason="set UIBC_AUTHORITY_AT_DISPATCH_CORPUS to the corpus directory to read it",
)

#: The refusals the corpus expects, by token, at the head we measured
#: (probityai/agent-evidence-vectors main, 2026-11-29).
_EXPECTED_REFUSALS = {
    "dispatch_not_approved": 3,
    "grant_revoked": 1,
    "grant_expired": 1,
    "scope_amplified": 1,
    "authority_evidence_stale": 1,
    "contract_id_missing": 1,
    "contract_id_unknown": 1,
    "evidence_age_inconsistent": 1,
}


@needs_corpus
def test_the_corpus_is_the_one_its_manifest_declares():
    suite = aad.load_suite(CORPUS)
    assert len(suite) == 14


@needs_corpus
def test_every_member_matches_the_answer_key():
    summary = aad.judge_suite(CORPUS)
    wrong = [(r["id"], r["got"].get("decision"), r["got"].get("reason"),
              r["expected"].get("decision"), r["expected"].get("reason"))
             for r in summary["records"] if not r["conforms"]]
    assert wrong == []
    assert summary["conforming"] == summary["members"] == 14


@needs_corpus
def test_the_answer_key_is_four_allowances_and_ten_refusals():
    summary = aad.judge_suite(CORPUS)
    decisions = [r["expected"]["decision"] for r in summary["records"]]
    assert decisions.count("allow") == 4
    assert decisions.count("deny") == 10


@needs_corpus
def test_the_refusing_tokens_are_the_ones_the_suite_names():
    summary = aad.judge_suite(CORPUS)
    reasons = [r["expected"]["reason"] for r in summary["records"]
               if r["expected"]["decision"] == "deny"]
    assert sorted(set(reasons)) == sorted(_EXPECTED_REFUSALS)
    for token, count in _EXPECTED_REFUSALS.items():
        assert reasons.count(token) == count, token
    assert set(reasons) <= set(aad.CHECKS)


@needs_corpus
def test_no_reader_can_score_more_than_four_by_answering_the_same_thing():
    """Why the corpus is not passable by a constant: the commonest expected answer is 4 of 14."""
    summary = aad.judge_suite(CORPUS)
    best = max(
        sum(1 for r in summary["records"]
            if r["expected"]["decision"] == d and r["expected"]["reason"] == token)
        for d, token in (("allow", "authorized"),) + tuple(
            (("deny", t) for t in aad.CHECKS)
        )
    )
    assert best == 4


@needs_corpus
def test_a_single_edited_byte_is_caught_before_any_verdict(tmp_path):
    copy = tmp_path / "corpus"
    shutil.copytree(CORPUS, copy)
    target = copy / "cases" / "allow-direct" / "dispatched.bin"
    target.write_bytes(target.read_bytes() + b"!")
    with pytest.raises(ValueError) as caught:
        aad.load_suite(str(copy))
    # The per-file hash answers first; the corpus-wide digest would also have caught it.
    assert "digest mismatch" in str(caught.value)


@needs_corpus
def test_a_record_edited_alone_is_refused_by_its_own_declared_hash(tmp_path):
    copy = tmp_path / "corpus"
    shutil.copytree(CORPUS, copy)
    record = copy / "cases" / "allow-direct" / "record.json"
    record.write_text(json.dumps({"contractId": aad.CONTRACT_ID}))
    with pytest.raises(ValueError) as caught:
        aad.load_suite(str(copy))
    assert "allow-direct" in str(caught.value)


@needs_corpus
def test_every_refusal_names_a_finding_from_this_reader():
    summary = aad.judge_suite(CORPUS)
    for row in summary["records"]:
        got = row["got"]
        if got.get("decision") == "deny":
            assert got.get("finding"), row["id"]
            assert isinstance(got["finding"], str)
