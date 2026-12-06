"""The peer's delegation-chain corpus, read by this reader.

The twenty cases live in ``agent-evidence-vectors`` under
``corpora/vectors-delegation-chain`` and not here: a corpus copied into our tree
would stop being theirs. Set ``UIBC_DELEGATION_CHAIN_CORPUS`` to that directory
to run this.

Three different things are checked, and only the first is about agreement:

1. every member's verdict matches the answer key — three allowances and
   seventeen refusals, which a reader that denied everything would score 17/20
   and one that allowed everything 3/20;
2. the bytes read are the bytes published: each `record.json`'s SHA-256 equals
   the digest the manifest declares for it, so a pass cannot come from a
   locally edited fixture;
3. the finding on the peer's own cases names the grant and the member — the
   corpus' token says `widens_arguments`, and a caller needs to know it was
   `search.region` at hop 3 that widened.
"""

from __future__ import annotations

import hashlib
import json
import os

import pytest

from uibc_core import delegation_chain as dc

CORPUS = os.environ.get("UIBC_DELEGATION_CHAIN_CORPUS")

needs_corpus = pytest.mark.skipif(
    not CORPUS or not os.path.isdir(CORPUS or ""),
    reason="set UIBC_DELEGATION_CHAIN_CORPUS to the corpus directory to read it",
)

#: The refusals the corpus expects, by token, at the head we measured (08f16c3).
_EXPECTED_REFUSALS = {
    "widens_tools": 1,
    "widens_arguments": 1,
    "widens_audience": 1,
    "widens_expiry": 1,
    "widens_budget": 1,
    "depth_exceeded": 1,
    "issuer_not_authorised": 1,
    "parent_mismatch": 1,
    "ancestor_revoked": 1,
    "malformed_record": 3,
    "signature_invalid": 1,
    "grant_not_in_window": 1,
    "receiver_outside_audience": 1,
    "contract_id_missing": 1,
    "contract_id_unknown": 1,
}

#: What the finding must name on the cases where a member is the point of the case.
_EXPECTED_FINDINGS = {
    "reject-widened-tools-in-the-middle": "tool_added:2:admin",
    "reject-widened-arguments": "argument_widened:3:search.region:ap",
    "reject-widened-audience": "audience_widened:2:e",
    "reject-widened-expiry": "expiry_extended:3",
    "reject-widened-budget": "budget_uses:2",
    "reject-depth-not-falling": "depth_not_falling:3",
    "reject-issuer-swapped": "issuer_not_parent_holder:2",
    "reject-spliced-chain": "parent_not_parent_digest:2",
    "reject-revoked-ancestor": "revoked:1",
    "reject-signature-from-another-grant": "signature_does_not_verify:3",
    "reject-expired-link": "outside_window:1",
    "reject-offsetless-timestamp": "expiresAt:instant_offset_missing:3",
    "malformed-uses-not-integer": "budget_uses_not_a_count:1",
    "reject-receiver-outside-audience": "receiver_not_in_leaf_audience",
}


@needs_corpus
def test_every_member_matches_the_answer_key():
    summary = dc.judge_suite(CORPUS)
    wrong = [(r["id"], r["mismatched"]) for r in summary["records"] if not r["conforms"]]
    assert wrong == []
    assert summary["members"] == summary["conforming"] == 20


@needs_corpus
def test_the_suite_keeps_the_shape_we_measured():
    cases = dc.load_suite(CORPUS)
    assert len(cases) == 20
    allow = [c for c in cases if c["expected"]["decision"] == "allow"]
    deny = [c for c in cases if c["expected"]["decision"] == "deny"]
    assert len(allow) == 3 and len(deny) == 17
    counts = {}
    for case in deny:
        counts[case["expected"]["reason"]] = counts.get(case["expected"]["reason"], 0) + 1
    assert counts == _EXPECTED_REFUSALS
    assert set(counts) <= set(dc.CODES)
    for case in allow:
        assert case["expected"]["reason"] == dc.ACCEPT


@needs_corpus
def test_the_bytes_read_are_the_bytes_published():
    """A pass over an edited fixture would prove nothing; the manifest pins each file."""
    with open(os.path.join(CORPUS, "MANIFEST.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    assert manifest["suite"] == dc.SUITE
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
def test_the_finding_names_the_grant_and_the_member():
    """The token is the corpus' own; the finding is what a caller can act on."""
    summary = dc.judge_suite(CORPUS)
    by_id = {record["id"]: record["got"] for record in summary["records"]}
    wrong = []
    for ident, expected in _EXPECTED_FINDINGS.items():
        if by_id[ident]["finding"] != expected:
            wrong.append((ident, by_id[ident]["finding"], expected))
    assert wrong == []


@needs_corpus
def test_an_allowance_prints_the_whole_chain_and_a_refusal_does_not_overclaim():
    """digests is what the reader could canonicalise; refused_at never runs past it."""
    for record in dc.judge_suite(CORPUS)["records"]:
        got = record["got"]
        path = os.path.join(CORPUS, "cases", record["id"], "record.json")
        with open(path, encoding="utf-8") as handle:
            chain = json.load(handle).get("chain", [])
        if got["decision"] == "allow":
            assert len(got["digests"]) == len(chain)
            assert got["refused_at"] is None
        else:
            assert got["digests"] is not None
            if got["refused_at"] is not None:
                assert got["refused_at"] <= len(got["digests"])
