"""The peer's delegator-right corpus, read by this reader.

The twenty-six cases live in ``agent-evidence-vectors`` under ``corpora/vectors-delegator-right``
and not here: a corpus copied into our tree would stop being theirs. Set
``UIBC_DELEGATOR_RIGHT_CORPUS`` to that directory to run this.

Three different things are checked, and only the first is about agreement:

1. every member's verdict matches the answer key — seven allowances and nineteen refusals, which
   a reader that denied everything would score 19/26 and one that allowed everything 7/26;
2. the bytes read are the bytes published: each `record.json`'s SHA-256 equals the digest the
   manifest declares for it, so a pass cannot come from a locally edited fixture — and the
   manifest's own `corpusDigest` is recomputed over its vectors before any case runs;
3. the finding on the peer's own cases names the hop and the principal, the instant or the
   operation, because the corpus' token alone leaves the owner of a refused request nothing to
   re-paper.
"""

from __future__ import annotations

import hashlib
import json
import os

import pytest

from uibc_core import delegator_right as dr

CORPUS = os.environ.get("UIBC_DELEGATOR_RIGHT_CORPUS")

needs_corpus = pytest.mark.skipif(
    not CORPUS or not os.path.isdir(CORPUS or ""),
    reason="set UIBC_DELEGATOR_RIGHT_CORPUS to the corpus directory to read it",
)

#: The refusals the corpus expects, by token, at the head we measured (main, 2026-11-29).
_EXPECTED_REFUSALS = {
    "delegator_not_entitled": 5,
    "delegation_right_removed": 2,
    "ancestor_scope_removed": 2,
    "delegate_exceeds_delegator": 2,
    "malformed_record": 6,
    "contract_id_missing": 1,
    "contract_id_unknown": 1,
}

#: What the finding must name on every case where a member, an instant or an operation is the point.
_EXPECTED_FINDINGS = {
    "delegator-never-entitled": "no_entitlement:1:agent:planner",
    "entitlement-another-principal": "no_entitlement:1:agent:planner",
    "entitlement-removed-at-deadline": "entitlement_ended:1:2026-10-26T11:55:00Z",
    "entitlement-removed-long-before": "entitlement_ended:1:2026-10-26T11:00:00Z",
    "ancestor-scope-removed-at-deadline": "scope_removed:0:2026-10-26T11:55:00Z",
    "ancestor-scope-removed-in-last-grant": "scope_removed:1:2026-10-26T11:55:00Z",
    "delegate-scope-exceeds-delegator": "child_scope_not_inside_parent:1:ticket.delete",
    "request-outside-granted-scope": "request_not_in_leaf_scope:ticket.read",
    "malformed-chain-empty": "chain_empty_or_not_a_list",
    "malformed-scope-not-list": "scope_not_a_text_list:0",
    "malformed-limit-not-integer": "propagation_limit_not_a_count",
    "malformed-decision-time": "decision_time_not_an_instant",
    "contract-id-missing": "contract_id_missing",
    "contract-id-unknown": "contract_id_not_this_contract",
}


@needs_corpus
def test_every_member_matches_the_answer_key():
    summary = dr.judge_suite(CORPUS)
    wrong = [(record["id"], record["got"]) for record in summary["records"]
             if not record["conforms"]]
    assert wrong == []
    assert summary["members"] == summary["conforming"] == 26


@needs_corpus
def test_the_suite_keeps_the_shape_we_measured():
    cases = dr.load_suite(CORPUS)
    assert len(cases) == 26
    allow = [case for case in cases if case["expected"]["decision"] == "allow"]
    deny = [case for case in cases if case["expected"]["decision"] == "deny"]
    assert len(allow) == 7 and len(deny) == 19
    counts = {}
    for case in deny:
        counts[case["expected"]["reason"]] = counts.get(case["expected"]["reason"], 0) + 1
    assert counts == _EXPECTED_REFUSALS
    assert set(counts) <= set(dr.CODES)
    for case in allow:
        assert case["expected"]["reason"] in dr.ACCEPT


@needs_corpus
def test_the_bytes_read_are_the_bytes_published():
    """A pass over an edited fixture would prove nothing; the manifest pins each file."""
    with open(os.path.join(CORPUS, "MANIFEST.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    assert manifest["suite"] == dr.SUITE
    mismatched = []
    for vector in manifest["vectors"]:
        path = os.path.join(CORPUS, vector["path"], "record.json")
        with open(path, "rb") as handle:
            got = hashlib.sha256(handle.read()).hexdigest()
        if got != vector["files"]["record.json"]:
            mismatched.append(vector["id"])
        # the two contract-id cases carry no id or another one; that is their point
        if vector["id"].startswith("contract-id-"):
            continue
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        if record.get("contractId") != manifest["contractId"]:
            mismatched.append(vector["id"] + ":contract")
    assert mismatched == []


@needs_corpus
def test_the_finding_names_the_hop_and_the_principal():
    """The token is the corpus' own; the finding is what a caller can act on."""
    summary = dr.judge_suite(CORPUS)
    by_id = {record["id"]: record["got"] for record in summary["records"]}
    wrong = []
    for ident, expected in _EXPECTED_FINDINGS.items():
        if by_id[ident]["finding"] != expected:
            wrong.append((ident, by_id[ident]["finding"], expected))
    assert wrong == []


@needs_corpus
def test_every_answered_case_carries_the_digest_it_was_judged_on():
    summary = dr.judge_suite(CORPUS)
    word = []
    for record in summary["records"]:
        path = os.path.join(CORPUS, "cases", record["id"], "record.json")
        with open(path, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        if record["got"]["record_digest"] != digest:
            word.append(record["id"])
    assert word == []
