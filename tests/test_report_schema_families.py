"""The report shapes added for the peer's corpus readers must hold up.

Two things are pinned here, and they are different jobs:

1. lines this repository actually emits satisfy the schema and the linter;
2. a line that is not a report is refused, with the reason named. A rule set
   that only accepts well-formed lines proves nothing, so every shape gets a
   negative case that the linter must bite on.

The positive lines are built with the same functions the CLI uses
(`_mcp_authz_line`, `_revocation_list_line`, `_key_revocation_list_line`,
`_agent_card_receipt_line`), not copied by hand: a copy drifts silently the
first time a field is renamed.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINT = os.path.join(ROOT, "tools", "report_lint.py")
SCHEMAS = {
    name: os.path.join(ROOT, "interop", name)
    for name in ("mcp-authz-report.schema.json", "revocation-list-report.schema.json",
                 "key-revocation-list-report.schema.json",
                 "agent-card-receipt-report.schema.json",
                 "revocation-delta-report.schema.json",
                 "delegation-chain-report.schema.json",
                 "delegator-right-report.schema.json",
                 "refusal-reason-report.schema.json")
}

pytestmark = pytest.mark.skipif(
    not (os.path.exists(LINT) and all(os.path.exists(p) for p in SCHEMAS.values())),
    reason="interop/ and tools/ are repository material, not sdist payload; "
           "run this from a checkout")

sys.path.insert(0, ROOT)
from uibc_core import cli  # noqa: E402


def _lint(lines):
    tmp = tempfile.mkdtemp(prefix="lint-fam-")
    path = os.path.join(tmp, "r.jsonl")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for line in lines:
            fh.write(json.dumps(line) + "\n")
    return subprocess.run([sys.executable, LINT, path], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)


def _ours():
    """One line of each of the twenty-five shapes the eight emitters can produce."""
    digest = "a" * 64
    head = "sha256:" + "b" * 64
    chain = ["c" * 64, "d" * 64, "e" * 64, "f" * 64]
    at = "2026-11-28T12:00:00Z"
    return [
        cli._mcp_authz_line("case-1", "valid", [], 0),
        cli._mcp_authz_line("case-2", "invalid", ["prm-absent", "ath-mismatch"], 1),
        cli._mcp_authz_line("case-3", None, [], 3, error="not JSON"),
        cli._revocation_list_line("case-1", "valid", None, None, 0),
        cli._revocation_list_line("case-2", "invalid", "revocation_list_rollback", 2, 1),
        cli._revocation_list_line("case-3", None, None, None, 3, error="not JSON"),
        cli._key_revocation_list_line("case-1", "revoked", "revoked_in_list",
                                      {"rule": "in_list", "index": 1}, 0),
        cli._key_revocation_list_line("case-2", "rejected", "signer_not_trusted",
                                      {"rule": "shape", "refusal": "list_unsigned"}, 3),
        cli._key_revocation_list_line("case-3", None, None, None, 3, error="not JSON"),
        cli._agent_card_receipt_line("case-1", "accept", "receipt_current", digest, 0),
        cli._agent_card_receipt_line("case-2", "reject", "revocation_list_absent",
                                     None, 1),
        cli._agent_card_receipt_line("case-3", None, None, None, 3, error="not JSON"),
        cli._revocation_delta_line("RL01", "accept", "in_force", None, 0, head=head, seq=1),
        cli._revocation_delta_line("RL07", "reject", "revocation_entry_repeated", 1, 1),
        cli._revocation_delta_line("RL01", None, None, None, 3, error="not readable"),
        cli._delegation_chain_line("allow-three-hop-chain", "allow", "chain_valid",
                                   "chain_valid", None, 0, digests=chain, at=at),
        cli._delegation_chain_line("reject-widened-arguments", "deny", "widens_arguments",
                                   "argument_widened:3:search.region:ap", 3, 1,
                                   digests=chain[:3], at=at),
        cli._delegation_chain_line("malformed-chain-empty", None, None, None, None, 3,
                                   error="not readable"),
        cli._delegator_right_line("allow-root-direct", "allow", "entitled", None, 0,
                                  record_digest=digest, at=at, limit=300),
        cli._delegator_right_line("entitlement-removed-at-deadline", "deny",
                                  "delegation_right_removed",
                                  "entitlement_ended:1:2026-10-26T11:55:00Z", 1,
                                  record_digest=digest, at=at, limit=300),
        cli._delegator_right_line("malformed-chain-empty", None, None, None, 3,
                                  error="not readable"),
        cli._refusal_reason_line("conformant-expiry-over-revocation", "conformant",
                                 "response_follows_source",
                                 "response_follows_source:first=evidence_expired",
                                 {"emitted": "evidence_expired", "owed": "evidence_expired"}, 0,
                                 record_digest=digest),
        cli._refusal_reason_line("nonconformant-expiry-over-mismatch", "nonconformant",
                                 "later_value_emitted",
                                 "later_value_emitted:emitted=evidence_expired:"
                                 "owed=evidence_binding_mismatch",
                                 {"emitted": "evidence_expired",
                                  "owed": "evidence_binding_mismatch"}, 1,
                                 record_digest=digest),
        cli._refusal_reason_line("open-boundary-undeclared", "ambiguous",
                                 "boundary_undeclared", "boundary_undeclared:atInstant=true",
                                 {"emitted": "null", "owed": "evidence_expired|null"}, 2,
                                 record_digest=digest),
        cli._refusal_reason_line("absent", None, None, None, None, 3,
                                 error="not readable"),
    ]


def test_our_own_lines_pass_the_linter():
    proc = _lint(_ours())
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "REPORT LINT OK: 25 line(s)" in proc.stdout


def test_the_linter_names_every_format_it_can_judge():
    proc = _lint(_ours())
    for name in SCHEMAS:
        assert os.path.basename(SCHEMAS[name]) in proc.stdout


def test_a_refusal_that_exits_zero_is_refused():
    line = cli._key_revocation_list_line("c", "rejected", "signer_not_trusted",
                                         {"rule": "shape"}, 3)
    line["exit"] = 0
    proc = _lint([line])
    assert proc.returncode == 1
    assert "decision 'rejected' exits 3" in proc.stdout


def test_no_statement_filed_as_a_failure_is_refused():
    line = cli._key_revocation_list_line("c", "not_revoked", "covered_no_entry",
                                         {"rule": "absent"}, 1)
    line["decision"] = "no_statement"
    line["result"] = "FAIL"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "cannot be filed as FAIL" in proc.stdout


def test_a_reached_decision_without_its_rule_is_refused():
    line = cli._key_revocation_list_line("c", "revoked", "revoked_in_list",
                                         {"rule": "in_list"}, 0)
    line["basis"] = None
    proc = _lint([line])
    assert proc.returncode == 1
    assert "must name the rule that produced it" in proc.stdout


def test_an_invalid_observation_with_no_finding_is_refused():
    line = cli._mcp_authz_line("c", "invalid", ["prm-absent"], 1)
    line["codes"] = []
    proc = _lint([line])
    assert proc.returncode == 1
    assert "refusal with no code" in proc.stdout


def test_a_valid_chain_that_names_a_position_is_refused():
    line = cli._revocation_list_line("c", "valid", None, None, 0)
    line["index"] = 3
    proc = _lint([line])
    assert proc.returncode == 1
    assert "a valid chain names no position" in proc.stdout


def test_an_error_line_that_carries_a_verdict_is_refused():
    line = cli._revocation_list_line("c", None, None, None, 3, error="not JSON")
    line["verdict"] = "invalid"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "an ERROR line carries null verdict" in proc.stdout


def test_an_unknown_reason_token_is_refused():
    line = cli._revocation_list_line("c", "invalid", "revocation_list_shape", None, 1)
    line["reason"] = "shape"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "not one of the ten revocation_list_* tokens" in proc.stdout


def test_an_unknown_key_is_refused_in_the_new_shapes():
    line = cli._mcp_authz_line("c", "valid", [], 0)
    line["score"] = 0.99
    proc = _lint([line])
    assert proc.returncode == 1
    assert "unknown key 'score'" in proc.stdout


def test_a_pass_line_that_carries_a_refusing_reason_is_refused():
    """`accept` has one reason; a PASS line wearing another is a smuggled refusal."""
    line = cli._agent_card_receipt_line("c", "accept", "receipt_current", "a" * 64, 0)
    line["reason"] = "revocation_list_absent"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "accept/receipt_current" in proc.stdout


def test_a_rejection_named_receipt_current_is_refused():
    line = cli._agent_card_receipt_line("c", "reject", "receipt_current", "a" * 64, 1)
    proc = _lint([line])
    assert proc.returncode == 1
    assert "must name a refusing reason" in proc.stdout


def test_a_receipt_refusal_that_exits_zero_is_refused():
    line = cli._agent_card_receipt_line("c", "reject", "receipt_expired", "a" * 64, 1)
    line["exit"] = 0
    proc = _lint([line])
    assert proc.returncode == 1
    assert "result 'FAIL' exits 1" in proc.stdout


def test_an_error_line_that_carries_a_digest_is_refused():
    line = cli._agent_card_receipt_line("c", None, None, None, 3, error="not JSON")
    line["subject_digest"] = "b" * 64
    proc = _lint([line])
    assert proc.returncode == 1
    assert "null decision, reason and subject_digest" in proc.stdout


def test_a_digest_that_is_not_lowercase_hex_is_refused():
    line = cli._agent_card_receipt_line("c", "accept", "receipt_current", "A" * 64, 0)
    proc = _lint([line])
    assert proc.returncode == 1
    assert "subject_digest must be 64 lowercase hex" in proc.stdout


def test_an_acceptance_without_the_head_it_holds_is_refused():
    """A PASS that names no head cannot be carried forward by a reader."""
    line = cli._revocation_delta_line("RL01", "accept", "in_force", None, 0,
                                      head="sha256:" + "b" * 64, seq=1)
    line["head"] = None
    proc = _lint([line])
    assert proc.returncode == 1
    assert "must carry the head and seq it holds" in proc.stdout


def test_a_refusal_that_carries_a_head_is_refused():
    """A head on a refusal names a list that was never installed."""
    line = cli._revocation_delta_line("RL07", "reject", "revocation_entry_repeated", 1, 1)
    line["head"] = "sha256:" + "b" * 64
    proc = _lint([line])
    assert proc.returncode == 1
    assert "carries null head and seq" in proc.stdout


def test_a_refusal_wearing_in_force_is_refused():
    line = cli._revocation_delta_line("RL07", "reject", "revocation_entry_repeated", 1, 1)
    line["reason"] = "in_force"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "must name one of the ten suite tokens" in proc.stdout


def test_a_head_that_is_not_a_list_digest_is_refused():
    line = cli._revocation_delta_line("RL01", "accept", "in_force", None, 0,
                                      head="sha256:" + "B" * 64, seq=1)
    proc = _lint([line])
    assert proc.returncode == 1
    assert "head must be 'sha256:' plus 64 lowercase hex" in proc.stdout


def test_an_acceptance_that_refuses_at_a_grant_is_refused():
    """An accepted chain stops at no grant; naming one contradicts the verdict."""
    line = cli._delegation_chain_line("allow-three-hop-chain", "allow", "chain_valid",
                                      "chain_valid", 2, 0, digests=["c" * 64])
    proc = _lint([line])
    assert proc.returncode == 1
    assert "refuses at no grant" in proc.stdout


def test_a_finding_from_another_token_is_refused():
    """The two vocabularies travel together; a line where they disagree lies about the chain."""
    line = cli._delegation_chain_line("c", "deny", "widens_tools",
                                      "argument_dropped:2:search.region", 2, 1,
                                      digests=["c" * 64])
    proc = _lint([line])
    assert proc.returncode == 1
    assert "belongs to 'widens_arguments', not to reason 'widens_tools'" in proc.stdout


def test_a_finding_no_reader_writes_is_refused():
    line = cli._delegation_chain_line("c", "deny", "widens_expiry",
                                      "expiry_shortened:1", 1, 1, digests=["c" * 64])
    line["finding"] = "trust_me:1"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "names no prefix this reader writes" in proc.stdout


def test_a_denial_that_refuses_past_its_digests_is_refused():
    line = cli._delegation_chain_line("c", "deny", "widens_budget", "budget_uses:3", 3, 1,
                                      digests=["c" * 64])
    proc = _lint([line])
    assert proc.returncode == 1
    assert "is past the digests this line carries" in proc.stdout


def test_a_denial_that_exits_zero_is_refused():
    line = cli._delegation_chain_line("c", "deny", "ancestor_revoked", "revoked:1", 1, 1,
                                      digests=["c" * 64, "d" * 64])
    line["exit"] = 0
    proc = _lint([line])
    assert proc.returncode == 1
    assert "result 'FAIL' exits 1" in proc.stdout


def test_an_error_line_that_carries_digests_is_refused():
    line = cli._delegation_chain_line("c", None, None, None, None, 3, error="not readable")
    line["digests"] = ["c" * 64]
    proc = _lint([line])
    assert proc.returncode == 1
    assert "null decision, reason, finding, refused_at, digests and at" in proc.stdout


def test_a_digest_that_is_not_lowercase_hex_is_refused_in_a_chain_line():
    line = cli._delegation_chain_line("c", "deny", "parent_mismatch",
                                      "parent_not_parent_digest:2", 2, 1,
                                      digests=["C" * 64, "d" * 64])
    proc = _lint([line])
    assert proc.returncode == 1
    assert "is not 64 lowercase hex" in proc.stdout


def test_a_delegator_refusal_wearing_the_entitled_reason_is_refused():
    """`entitled` is an allowance; a denial cannot borrow it to look settled."""
    line = cli._delegator_right_line("c", "deny", "entitled", None, 1,
                                     record_digest="a" * 64,
                                     at="2026-10-26T12:00:00Z", limit=300)
    proc = _lint([line])
    assert proc.returncode == 1
    assert "must name one of the seven suite tokens" in proc.stdout


def test_a_delegator_finding_from_another_token_is_refused():
    line = cli._delegator_right_line("c", "deny", "delegator_not_entitled",
                                     "scope_removed:0:2026-10-26T11:55:00Z", 1,
                                     record_digest="a" * 64,
                                     at="2026-10-26T12:00:00Z", limit=300)
    proc = _lint([line])
    assert proc.returncode == 1
    assert "belongs to 'ancestor_scope_removed', not to reason 'delegator_not_entitled'" in proc.stdout


def test_a_delegator_allowance_under_no_limit_is_refused():
    """Both allowing reasons depend on the limit; without it a reader cannot tell them apart."""
    line = cli._delegator_right_line("c", "allow", "entitled", None, 0,
                                     record_digest="a" * 64,
                                     at="2026-10-26T12:00:00Z", limit=None)
    proc = _lint([line])
    assert proc.returncode == 1
    assert "must carry the digest, the instant and the limit it judged" in proc.stdout


def test_a_delegator_denial_that_exits_zero_is_refused():
    line = cli._delegator_right_line("c", "deny", "ancestor_scope_removed",
                                     "scope_removed:0:2026-10-26T11:55:00Z", 1,
                                     record_digest="a" * 64,
                                     at="2026-10-26T12:00:00Z", limit=300)
    line["exit"] = 0
    proc = _lint([line])
    assert proc.returncode == 1
    assert "result 'FAIL' exits 1" in proc.stdout


def test_a_delegator_error_line_that_carries_a_digest_is_refused():
    line = cli._delegator_right_line("c", None, None, None, 3, error="not readable")
    line["record_digest"] = "a" * 64
    proc = _lint([line])
    assert proc.returncode == 1
    assert "null decision, reason, finding, record_digest, at and propagation_limit_seconds" \
        in proc.stdout


def test_a_delegator_negative_limit_on_a_denial_is_carried_not_refused():
    """The record stated it; the line echoes it. Silencing it would hide what was judged."""
    line = cli._delegator_right_line("c", "deny", "malformed_record",
                                     "propagation_limit_not_a_count", 1,
                                     record_digest="a" * 64,
                                     at="2026-10-26T12:00:00Z", limit=-1)
    proc = _lint([line])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "REPORT LINT OK: 1 line(s)" in proc.stdout


def test_an_open_case_declared_conformant_is_refused():
    """The draft leaves the boundary question open; a line may not decide it as a pass."""
    line = cli._refusal_reason_line("open-boundary-undeclared", "ambiguous",
                                    "boundary_undeclared", "boundary_undeclared:atInstant=true",
                                    {"emitted": "null", "owed": "evidence_expired|null"}, 2,
                                    record_digest="a" * 64)
    line["decision"] = "conformant"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "result 'OPEN' carries decision 'conformant', not 'ambiguous'" in proc.stdout


def test_an_open_case_that_exits_zero_is_refused():
    line = cli._refusal_reason_line("open-boundary-undeclared", "ambiguous",
                                    "boundary_undeclared", "boundary_undeclared:atInstant=true",
                                    {"emitted": "null", "owed": "evidence_expired|null"}, 2,
                                    record_digest="a" * 64)
    line["exit"] = 0
    proc = _lint([line])
    assert proc.returncode == 1
    assert "result 'OPEN' exits 2, not 0" in proc.stdout


def test_a_refusal_wearing_an_open_reason_is_refused():
    line = cli._refusal_reason_line("c", "ambiguous", "boundary_undeclared",
                                    "boundary_undeclared:atInstant=true",
                                    {"emitted": "null", "owed": "null"}, 2,
                                    record_digest="a" * 64)
    line["result"] = "FAIL"
    line["decision"] = "nonconformant"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "one of the ten draft checks or malformed_record" in proc.stdout


def test_a_line_without_the_owed_pair_is_refused():
    """`later_value_emitted` alone says nothing about which two codes were in play."""
    line = cli._refusal_reason_line("c", "nonconformant", "later_value_emitted",
                                    "later_value_emitted:emitted=evidence_expired:"
                                    "owed=evidence_binding_mismatch",
                                    {"emitted": "evidence_expired"}, 1,
                                    record_digest="a" * 64)
    proc = _lint([line])
    assert proc.returncode == 1
    assert "retained carries exactly 'emitted' and 'owed'" in proc.stdout


def test_an_error_line_that_carries_a_refusal_verdict_is_refused():
    line = cli._refusal_reason_line("c", None, None, None, None, 3, error="not readable")
    line["decision"] = "nonconformant"
    proc = _lint([line])
    assert proc.returncode == 1
    assert "an ERROR line carries null decision" in proc.stdout


def test_each_new_schema_is_a_file_a_stranger_can_read_and_is_valid():
    js = pytest.importorskip("jsonschema")
    for name, path in SCHEMAS.items():
        with open(path, encoding="utf-8") as fh:
            schema = json.load(fh)
        assert schema["$schema"].startswith("https://json-schema.org/draft/2020-12")
        assert schema["additionalProperties"] is False
        js.Draft202012Validator.check_schema(schema)
        validator = js.Draft202012Validator(schema)
        for line in _ours():
            if line["format"] == schema["properties"]["format"]["const"]:
                assert not list(validator.iter_errors(line)), (name, line)
