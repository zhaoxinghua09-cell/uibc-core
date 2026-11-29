"""The delegator-right reader, held to records built at test time.

The peer's corpus is judged separately (``tests/test_delegator_right_corpus.py``, which runs only
when ``UIBC_DELEGATOR_RIGHT_CORPUS`` points at the directory), so nothing here vendors their
fixtures and nothing here needs the network. What this file pins is what one corpus of twenty-six
cases cannot: the boundary instants (an entitlement ending exactly when the grant was issued, a
removal exactly at the propagation deadline, the same instant one second later), the order of
the seven checks when a record fails two of them at once, the identifier's second host, and the
bytes a strict JSON reader refuses.

Every record here is built in this file from one conformant base, so a fixture that stops
matching its name fails loudly rather than drifting.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from uibc_core import delegator_right as dr

DECISION = "2026-10-26T12:00:00Z"
ISSUED = "2026-10-26T10:00:00Z"
DEADLINE = "2026-10-26T11:55:00Z"  # decision minus the 300s limit: the last instant that reaches


def _base():
    return {
        "contractId": dr.CONTRACT_ID,
        "decisionTime": DECISION,
        "propagationLimitSeconds": 300,
        "request": {"agent": "agent:dispatcher", "operation": "ticket.create",
                    "resource": "queue/support"},
        "chain": [
            {"grantId": "grant-1", "grantor": "human:approver-1", "grantee": "agent:planner",
             "issuedAt": ISSUED, "expiresAt": "2026-10-26T14:00:00Z",
             "scope": ["ticket.create", "ticket.read"], "narrowings": []},
            {"grantId": "grant-2", "grantor": "agent:planner", "grantee": "agent:dispatcher",
             "issuedAt": ISSUED, "expiresAt": "2026-10-26T14:00:00Z",
             "scope": ["ticket.create"], "narrowings": []},
        ],
        "rights": [{"principal": "agent:planner", "operation": "ticket.create",
                    "from": "2026-10-01T00:00:00Z", "until": None}],
        "roots": ["human:approver-1"],
    }


class _Delete:
    """A change that names a member to remove rather than a value to set."""


_delete = _Delete()


def _slot(target, key):
    return (target, int(key)) if isinstance(target, list) else (target, key)


def _judge(**changes):
    record = _base()
    for path, value in changes.items():
        keys = path.split("__")
        target = record
        for key in keys[:-1]:
            target = target[int(key)] if isinstance(target, list) else target[key]
        holder, slot = _slot(target, keys[-1])
        if isinstance(value, _Delete):
            del holder[slot]
        else:
            holder[slot] = value
    return dr.judge_record(record)


def _reason(**changes):
    return _judge(**changes)["reason"]


# --- the two allowances ---------------------------------------------------------------------

def test_a_root_that_grants_directly_is_entitled():
    assert dr.judge_record(_base()) == {
        "decision": "allow", "reason": "entitled", "finding": None}


def test_an_entitlement_still_inside_the_limit_allows_with_that_reason():
    got = _judge(rights=[{"principal": "agent:planner", "operation": "ticket.create",
                          "from": "2026-10-01T00:00:00Z",
                          "until": "2026-10-26T11:58:00Z"}])
    assert got == {"decision": "allow", "reason": "within_propagation_limit", "finding": None}


def test_the_allow_says_the_removal_is_not_yet_enforced_not_that_the_right_survived():
    """The instant after the deadline is still an allow, and its reason says why."""
    allowed = _judge(rights=[{"principal": "agent:planner", "operation": "ticket.create",
                              "from": "2026-10-01T00:00:00Z",
                              "until": "2026-10-26T11:55:01Z"}])
    refused = _judge(rights=[{"principal": "agent:planner", "operation": "ticket.create",
                              "from": "2026-10-01T00:00:00Z", "until": DEADLINE}])
    assert allowed["decision"] == "allow" and refused["decision"] == "deny"
    assert refused["reason"] == "delegation_right_removed"


# --- the five refusals ---------------------------------------------------------------------

def test_an_entitlement_that_ended_at_the_deadline_stops_the_request():
    got = _judge(rights=[{"principal": "agent:planner", "operation": "ticket.create",
                          "from": "2026-10-01T00:00:00Z", "until": DEADLINE}])
    assert got["reason"] == "delegation_right_removed"
    assert got["finding"] == "entitlement_ended:1:%s" % DEADLINE


def test_a_delegator_with_no_entitlement_is_named_by_hop_and_principal():
    got = _judge(rights=[])
    assert got["reason"] == "delegator_not_entitled"
    assert got["finding"] == "no_entitlement:1:agent:planner"


def test_an_entitlement_that_began_after_the_grant_was_issued_does_not_cover_it():
    right = {"principal": "agent:planner", "operation": "ticket.create",
             "from": "2026-10-26T10:30:00Z", "until": None}
    assert _reason(rights=[right]) == "delegator_not_entitled"


def test_an_entitlement_that_ended_when_the_grant_was_issued_does_not_cover_it():
    """`issued < until` is strict: a right ending at the issue instant had already ended."""
    right = {"principal": "agent:planner", "operation": "ticket.create",
             "from": "2026-10-01T00:00:00Z", "until": ISSUED}
    assert _reason(rights=[right]) == "delegator_not_entitled"


def test_an_entitlement_ending_one_second_after_the_issue_does_cover_it():
    """`issued < until` is strict, so a right ending at the issue instant is too late; one
    second later it covered the issue, and the removal is still inside the limit at 10:00:02."""
    covered = _base()
    covered["decisionTime"] = "2026-10-26T10:00:02Z"
    covered["rights"] = [{"principal": "agent:planner", "operation": "ticket.create",
                          "from": "2026-10-01T00:00:00Z",
                          "until": "2026-10-26T10:00:01Z"}]
    assert dr.judge_record(covered)["reason"] == "within_propagation_limit"


def test_a_right_for_another_principal_does_not_cover_the_delegator():
    right = {"principal": "agent:someone-else", "operation": "ticket.create",
             "from": "2026-10-01T00:00:00Z", "until": None}
    assert _reason(rights=[right]) == "delegator_not_entitled"


def test_a_right_for_another_operation_only_does_not_cover_the_request():
    right = {"principal": "agent:planner", "operation": "ticket.read",
             "from": "2026-10-01T00:00:00Z", "until": None}
    assert _reason(rights=[right]) == "delegator_not_entitled"


def test_a_request_outside_the_leaf_scope_is_a_delegation_that_exceeds():
    got = _judge(request={"operation": "ticket.delete"})
    assert got["reason"] == "delegate_exceeds_delegator"
    assert got["finding"] == "request_not_in_leaf_scope:ticket.delete"


def test_a_child_scope_that_adds_an_operation_names_the_hop_and_the_operation():
    got = _judge(chain__1={"grantId": "grant-2", "grantor": "agent:planner",
                           "grantee": "agent:dispatcher", "issuedAt": ISSUED,
                           "expiresAt": "2026-10-26T14:00:00Z",
                           "scope": ["ticket.create", "ticket.delete"], "narrowings": []})
    assert got["reason"] == "delegate_exceeds_delegator"
    assert got["finding"] == "child_scope_not_inside_parent:1:ticket.delete"


def test_a_scope_removal_at_the_deadline_stops_the_request():
    narrowing = {"operation": "ticket.create", "effectiveAt": DEADLINE}
    got = _judge(chain__0={"grantId": "grant-1", "grantor": "human:approver-1",
                           "grantee": "agent:planner", "issuedAt": ISSUED,
                           "expiresAt": "2026-10-26T14:00:00Z",
                           "scope": ["ticket.create", "ticket.read"],
                           "narrowings": [narrowing]})
    assert got["reason"] == "ancestor_scope_removed"
    assert got["finding"] == "scope_removed:0:%s" % DEADLINE


def test_a_scope_removal_inside_the_limit_allows_with_that_reason():
    narrowing = {"operation": "ticket.create", "effectiveAt": "2026-10-26T11:58:00Z"}
    got = _judge(chain__0={"grantId": "grant-1", "grantor": "human:approver-1",
                           "grantee": "agent:planner", "issuedAt": ISSUED,
                           "expiresAt": "2026-10-26T14:00:00Z",
                           "scope": ["ticket.create", "ticket.read"],
                           "narrowings": [narrowing]})
    assert got["reason"] == "within_propagation_limit"


def test_a_scope_removal_after_the_decision_has_not_happened_yet():
    narrowing = {"operation": "ticket.create", "effectiveAt": "2026-10-26T12:05:00Z"}
    got = _judge(chain__0={"grantId": "grant-1", "grantor": "human:approver-1",
                           "grantee": "agent:planner", "issuedAt": ISSUED,
                           "expiresAt": "2026-10-26T14:00:00Z",
                           "scope": ["ticket.create", "ticket.read"],
                           "narrowings": [narrowing]})
    assert got["reason"] == "entitled"


def test_a_root_grantor_in_the_middle_is_trusted_and_its_entitlement_is_not_asked_for():
    """The corpus' rule, kept here on purpose: roots are asserted by the same record."""
    got = _judge(rights=[], roots=["human:approver-1", "agent:planner"])
    assert got["reason"] == "entitled"


# --- the shape check -----------------------------------------------------------------------

@pytest.mark.parametrize("changes", [
    {"chain": []},
    {"rights": _delete},
    {"roots": []},
    {"roots": "human:approver-1"},
    {"propagationLimitSeconds": -1},
    {"propagationLimitSeconds": 300.0},
    {"propagationLimitSeconds": True},
    {"decisionTime": "2026-10-26T12:00:00"},
    {"decisionTime": "noon"},
    {"request": {"agent": "agent:dispatcher"}},
    {"request": {"operation": ""}},
])
def test_a_record_the_contract_does_not_describe_is_malformed(changes):
    assert _reason(**changes) == "malformed_record"


def test_a_member_outside_the_contract_is_refused_not_ignored():
    assert _judge(extra="claim")["finding"] == "record_member:extra"
    base = _base()
    base["chain"][0]["deadline"] = "2026-10-26T14:00:00Z"
    assert dr.judge_record(base)["finding"] == "hop_member:0:deadline"


def test_a_hop_without_its_identity_is_malformed():
    base = _base()
    del base["chain"][1]["grantee"]
    assert dr.judge_record(base)["reason"] == "malformed_record"


def test_a_scope_that_is_an_empty_list_is_malformed():
    base = _base()
    base["chain"][0]["scope"] = []
    assert dr.judge_record(base)["reason"] == "malformed_record"


def test_a_right_must_name_until_even_when_it_is_null():
    """An absent member is a record the contract does not describe; null is the open-ended right."""
    base = _base()
    del base["rights"][0]["until"]
    assert dr.judge_record(base)["reason"] == "malformed_record"
    base["rights"][0]["until"] = None
    assert dr.judge_record(base)["decision"] == "allow"
    base["rights"][0]["until"] = "later"
    assert dr.judge_record(base)["reason"] == "malformed_record"


# --- the contract id -----------------------------------------------------------------------

def test_a_record_without_a_contract_id_says_so_itself():
    base = _base()
    del base["contractId"]
    assert dr.judge_record(base)["reason"] == "contract_id_missing"


def test_the_publisher_s_second_host_names_the_same_contract():
    base = _base()
    base["contractId"] = dr.CONTRACT_ID.replace("probityai.github.io", "probityai.org")
    assert dr.judge_record(base)["decision"] == "allow"


@pytest.mark.parametrize("spelling", [
    "http://probityai.github.io/agent-evidence-vectors/contract/delegator-right/v1",
    "https://probityai.github.io/agent-evidence-vectors/contract/delegator-right/v1/",
    "https://ProbityAI.github.io/agent-evidence-vectors/contract/delegator-right/v1",
    "https://probityai.github.io.:443/agent-evidence-vectors/contract/delegator-right/v1",
    "https://elsewhere.example/agent-evidence-vectors/contract/delegator-right/v1",
    "https://probityai.github.io/agent-evidence-vectors/contract/delegator-chain/v1",
])
def test_no_other_spelling_of_the_identifier_is_recognised(spelling):
    base = _base()
    base["contractId"] = spelling
    assert dr.judge_record(base)["reason"] == "contract_id_unknown"


# --- the order of the checks ---------------------------------------------------------------

def test_a_malformed_record_is_named_before_any_semantic_check():
    base = _base()
    base["request"]["operation"] = "ticket.delete"
    base["propagationLimitSeconds"] = -1
    assert dr.judge_record(base)["reason"] == "malformed_record"


def test_a_delegation_that_exceeds_is_named_before_the_entitlement():
    base = _base()
    base["rights"] = []
    base["chain"][1]["scope"] = ["ticket.create", "ticket.delete"]
    assert dr.judge_record(base)["reason"] == "delegate_exceeds_delegator"


def test_a_missing_entitlement_is_named_before_an_ended_one():
    """Hop one's right ended; hop two never had one. The first failing check is check five."""
    base = _base()
    base["rights"] = [{"principal": "agent:planner", "operation": "ticket.create",
                       "from": "2026-10-01T00:00:00Z", "until": DEADLINE}]
    base["chain"][1]["grantor"] = "agent:other"
    assert dr.judge_record(base)["reason"] == "delegator_not_entitled"


def test_an_ended_entitlement_is_named_before_a_removed_scope():
    base = _base()
    base["rights"] = [{"principal": "agent:planner", "operation": "ticket.create",
                       "from": "2026-10-01T00:00:00Z", "until": DEADLINE}]
    base["chain"][0]["narrowings"] = [{"operation": "ticket.create", "effectiveAt": DEADLINE}]
    assert dr.judge_record(base)["reason"] == "delegation_right_removed"


def test_a_reached_removal_wins_over_a_pending_one():
    base = _base()
    base["rights"] = [{"principal": "agent:planner", "operation": "ticket.create",
                       "from": "2026-10-01T00:00:00Z", "until": DEADLINE}]
    base["chain"][0]["narrowings"] = [{"operation": "ticket.create",
                                       "effectiveAt": "2026-10-26T11:59:00Z"}]
    assert dr.judge_record(base)["reason"] == "delegation_right_removed"


def test_every_token_this_reader_emits_is_one_the_suite_names():
    seen = set()
    for changes in ({"rights": []}, {"request": {"operation": "ticket.delete"}},
                    {"rights": [{"principal": "agent:planner", "operation": "ticket.create",
                                 "from": "2026-10-01T00:00:00Z", "until": DEADLINE}]},
                    {"chain": []}):
        seen.add(_reason(**changes))
    assert seen <= set(dr.CODES)


# --- the bytes -----------------------------------------------------------------------------

def _write(tmp_path, payload, name="record.json"):
    path = tmp_path / name
    path.write_bytes(payload if isinstance(payload, bytes)
                     else json.dumps(payload, indent=2).encode())
    return path


def test_the_answer_carries_the_digest_of_the_bytes_it_read(tmp_path):
    payload = json.dumps(_base(), indent=2, sort_keys=True).encode() + b"\n"
    path = _write(tmp_path, payload)
    row = dr.judge_case(str(path))
    assert row["record_digest"] == hashlib.sha256(payload).hexdigest()
    assert row["decision"] == "allow"


def test_a_repeated_member_is_refused_rather_than_resolved(tmp_path):
    """Python keeps the last member; another parser may keep the first. These bytes are ambiguous."""
    text = ('{"contractId": "%s", "decisionTime": "%s", "decisionTime": "%s"}'
            % (dr.CONTRACT_ID, DECISION, "2026-10-26T13:00:00Z"))
    row = dr.judge_case(str(_write(tmp_path, text.encode())))
    assert row["reason"] == "malformed_record"
    assert row["finding"] == "malformed_record:repeated_member"


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_a_number_json_does_not_admit_is_refused(tmp_path, literal):
    text = json.dumps(_base())
    text = text.replace('"propagationLimitSeconds": 300',
                        '"propagationLimitSeconds": %s' % literal)
    row = dr.judge_case(str(_write(tmp_path, text.encode())))
    assert row["reason"] == "malformed_record"


def test_a_case_that_cannot_be_read_is_not_a_refusal(tmp_path):
    row = dr.judge_case(str(tmp_path / "absent.json"))
    assert row["decision"] is None and row["error"].startswith("record_unreadable:")
    assert row["record_digest"] is None


def test_a_manifest_digest_mismatch_stops_the_suite(tmp_path):
    base = _base()
    cases = tmp_path / "cases" / "one"
    cases.mkdir(parents=True)
    _write(cases, base)
    manifest = {"suite": dr.SUITE, "contractId": dr.CONTRACT_ID,
                "corpusDigest": "0" * 64,
                "vectors": [{"id": "one", "path": "cases/one",
                             "files": {"record.json": hashlib.sha256(
                                 (cases / "record.json").read_bytes()).hexdigest()},
                             "expected": {"decision": "allow", "reason": "entitled"}}]}
    _write(tmp_path, manifest, "MANIFEST.json")
    with pytest.raises(ValueError):
        dr.load_suite(str(tmp_path))
