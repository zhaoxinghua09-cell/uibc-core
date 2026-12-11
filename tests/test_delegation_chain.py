"""The delegation-chain reader, held to chains signed at test time.

The peer's corpus is judged separately (``tests/test_delegation_chain_corpus.py``, which runs
only when ``UIBC_DELEGATION_CHAIN_CORPUS`` points at the directory), so nothing here venders
their fixtures and nothing here needs the network. What this file pins is different: the
*order* of the fifteen checks, because two grants can be wrong in two ways at once and the
corpus can only carry one verdict; the finding that names which grant, tool or argument failed,
because a token alone leaves the caller nothing to act on; and the four refusals this reader
adds that the corpus' prose does not spell out — a dropped argument, a body member outside the
contract, a record member outside it, and an instant with no offset.

Every chain is signed at test time with the package's own Ed25519 from fixed seeds, and every
parent link is recomputed from the parent body's canonical bytes, so a fixture cannot drift from
what it claims to be.
"""

import base64
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import pytest

from uibc_core import canonical, delegation_chain as dc, ed25519

SEEDS = {name: hashlib.sha256(("uibc-chain-" + name).encode("ascii")).digest()
         for name in "ABCD"}
ROOT = hashlib.sha256(ed25519.publickey(SEEDS["A"])).hexdigest()
RECEIVER = "agent-x"
T0 = "2026-06-01T00:00:00Z"
T2 = "2026-06-04T00:00:00Z"
AT = "2026-06-02T12:00:00Z"


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _key(seed: str) -> str:
    return _b64(ed25519.publickey(SEEDS[seed]))


def _digest(body: dict) -> str:
    return hashlib.sha256(canonical.canonicalize(body)).hexdigest()


def _constraint(*values: str) -> dict:
    return {"type": "one_of", "values": list(values)}


def _tools(*, region=("us", "eu", "ap"), doc=("d1", "d2")):
    return {"search": {"args": {"region": _constraint(*region)}},
            "read": {"args": {"doc": _constraint(*doc)}}}


def _grant(issuer, holder, gid, depth, *, tools=None, audience=("a", "b", "c", RECEIVER),
           nb=T0, exp=T2, budget=None):
    body = {
        "grantId": gid,
        "issuerKey": _key(issuer),
        "holderKey": _key(holder) if holder in SEEDS else holder,
        "parent": None,
        "notBefore": nb,
        "expiresAt": exp,
        "maxDepth": depth,
        "context": {"audience": _constraint(*audience)} if audience is not None else {},
        "tools": tools if tools is not None else _tools(),
    }
    if budget is not None:
        body["budget"] = budget
    return body


def _default_chain():
    """Four grants that narrow on every axis, root A to leaf ``agent-x``."""
    return [
        _grant("A", "B", "g0", 3, tools=_tools(region=("us", "eu", "ap"), doc=("d1", "d2")),
               audience=("a", "b", "c", RECEIVER), budget={"uses": 9}),
        _grant("B", "C", "g1", 2, tools=_tools(region=("us", "eu"), doc=("d1", "d2")),
               audience=("a", "b", RECEIVER), budget={"uses": 5}),
        _grant("C", "D", "g2", 1, tools=_tools(region=("us",), doc=("d1", "d2")),
               audience=("a", RECEIVER), budget={"uses": 3}),
        _grant("D", RECEIVER, "g3", 0, tools=_tools(region=("us",), doc=("d1",)),
               audience=(RECEIVER,), budget={"uses": 1}),
    ]


def _signed(bodies, signers=("A", "B", "C", "D"), parents=None):
    """Sign each body with its issuer seed, after linking it to the body above."""
    bodies = copy.deepcopy(bodies)
    out = []
    for depth, body in enumerate(bodies):
        body["parent"] = None if depth == 0 else _digest(bodies[depth - 1])
        if parents is not None:
            body["parent"] = parents[depth]
        raw = ed25519.sign(SEEDS[signers[depth]], dc.DOMAIN + canonical.canonicalize(body))
        out.append({"body": body, "sig": _b64(raw)})
    return out


def _record(chain, *, receiver=RECEIVER, at=AT, revoked=(), roots=None, contract=dc.CONTRACT_ID):
    record = {"contractId": contract, "at": at, "chain": chain, "receiver": receiver,
              "revoked": list(revoked), "rootKeyIds": [ROOT] if roots is None else roots}
    return record


def _judge(bodies=None, signers=("A", "B", "C", "D"), parents=None, **record_kw):
    chain = _signed(_default_chain() if bodies is None else bodies, signers, parents)
    return dc.judge_record(_record(chain, **record_kw))


def _refused(bodies=None, signers=("A", "B", "C", "D"), **record_kw):
    got = _judge(bodies, signers, **record_kw)
    assert got["decision"] == "deny", got
    return got


# The chain that holds


def test_a_three_hop_chain_that_narrows_on_every_axis_is_allowed():
    got = _judge()
    assert got["decision"] == "allow"
    assert got["reason"] == dc.ACCEPT
    assert got["refused_at"] is None
    assert len(got["digests"]) == 4


def test_the_digests_it_prints_are_the_ones_a_stranger_recomputes():
    chain = _signed(_default_chain())
    got = dc.judge_record(_record(chain))
    assert got["digests"] == [_digest(entry["body"]) for entry in chain]


def test_a_single_grant_from_a_pinned_root_is_a_chain():
    bodies = [_grant("A", RECEIVER, "g0", 0, audience=(RECEIVER,))]
    got = _judge(bodies, signers=("A",))
    assert got["decision"] == "allow"


def test_the_instant_may_sit_exactly_on_the_opening_edge():
    bodies = _default_chain()
    for body in bodies:
        body["notBefore"] = AT
    got = _judge(bodies)
    assert got["decision"] == "allow"


def test_the_instant_may_sit_exactly_on_the_closing_edge():
    bodies = _default_chain()
    for body in bodies:
        body["expiresAt"] = AT
    got = _judge(bodies)
    assert got["decision"] == "allow"


def test_an_instant_in_another_offset_names_the_same_moment():
    same = "2026-06-02T20:00:00+08:00"
    got = _judge(at=same)
    assert got["decision"] == "allow"


def test_a_revoked_digest_that_is_not_in_this_chain_does_not_refuse():
    bodies = _default_chain()
    strangers = hashlib.sha256(b"not-a-grant").hexdigest()
    got = _judge(bodies, revoked=[strangers])
    assert got["decision"] == "allow"


# The contract id


def test_a_record_without_a_contract_id_is_refused_by_name():
    record = _record(_signed(_default_chain()))
    del record["contractId"]
    got = dc.judge_record(record)
    assert got["reason"] == "contract_id_missing"
    assert got["finding"] == "contract_id_missing"


def test_a_record_naming_another_contract_is_refused_by_name():
    got = _refused(contract="https://example.org/contract/other/v1")
    assert got["reason"] == "contract_id_unknown"


# Shape: the record, the grant bodies, the constraints, the instants


def test_a_record_member_outside_the_contract_is_refused():
    record = _record(_signed(_default_chain()))
    record["note"] = "trust me"
    got = dc.judge_record(record)
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "record_member:note"


def test_a_grant_member_the_contract_does_not_name_is_refused():
    """A signed body with a member nobody agreed on is a claim, not a narrowing."""
    bodies = _default_chain()
    bodies[2]["cnf"] = {"jkt": ROOT}
    got = _refused(bodies)
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "body_member:2:cnf"


def test_an_empty_chain_is_refused():
    got = dc.judge_record(_record([]))
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "chain_empty_or_not_a_list"


def test_an_instant_with_no_offset_is_refused():
    """`2026-06-02T12:00:00` names no moment; it names twelve o'clock somewhere."""
    bodies = _default_chain()
    bodies[3]["expiresAt"] = "2026-06-04T00:00:00"
    got = _refused(bodies)
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "expiresAt:instant_offset_missing:3"


def test_a_day_that_does_not_exist_is_refused():
    got = dc.judge_record(_record(_signed(_default_chain()), at="2026-02-30T00:00:00Z"))
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "at:instant_invalid"


def test_a_method_with_no_type_is_refused():
    bodies = _default_chain()
    bodies[1]["tools"]["read"]["args"]["doc"] = {"values": ["d1"]}
    got = _refused(bodies)
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "arg_constraint:1:read.doc"


def test_a_depth_that_is_not_a_count_is_refused():
    bodies = _default_chain()
    bodies[2]["maxDepth"] = 1.5
    got = _refused(bodies)
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "maxDepth_not_a_count:2"


def test_a_budget_that_is_an_bare_number_is_refused():
    bodies = _default_chain()
    bodies[0]["budget"] = 9
    got = _refused(bodies)
    assert got["reason"] == "malformed_record"
    assert got["finding"] == "budget_shape:0"


# Signatures, authority, linkage


def test_a_signature_lifted_from_another_grant_is_refused():
    chain = _signed(_default_chain())
    chain[3]["sig"] = chain[0]["sig"]
    got = dc.judge_record(_record(chain))
    assert got["reason"] == "signature_invalid"
    assert got["finding"] == "signature_does_not_verify:3"


def test_a_signature_that_is_not_canonical_base64_is_refused():
    chain = _signed(_default_chain())
    raw = base64.b64decode(chain[2]["sig"])
    chain[2]["sig"] = base64.b64encode(raw).decode("ascii").rstrip("=")
    got = dc.judge_record(_record(chain))
    assert got["reason"] == "signature_invalid"


def test_an_issuer_key_that_is_not_an_ed25519_key_is_refused():
    chain = _signed(_default_chain())
    chain[1]["body"]["issuerKey"] = _b64(b"\x01" * 20)
    chain[1]["sig"] = _b64(ed25519.sign(SEEDS["B"], dc.DOMAIN + canonical.canonicalize(chain[1]["body"])))
    got = dc.judge_record(_record(chain))
    assert got["reason"] == "signature_invalid"
    assert got["finding"] == "issuer_key_not_ed25519:1"


def test_a_chain_whose_root_is_not_pinned_is_refused():
    bodies = _default_chain()
    bodies[0]["issuerKey"] = _key("B")
    signers = ("B", "B", "C", "D")
    got = _refused(bodies, signers=signers)
    assert got["reason"] == "issuer_not_authorised"
    assert got["finding"] == "root_not_pinned"


def test_a_hop_signed_by_a_key_that_is_not_the_holder_above_is_refused():
    """Grants are signed by the party that holds the grant above, not by anyone with a key."""
    bodies = _default_chain()
    bodies[2]["issuerKey"] = _key("A")
    signers = ("A", "B", "A", "D")
    got = _refused(bodies, signers=signers)
    assert got["reason"] == "issuer_not_authorised"
    assert got["finding"] == "issuer_not_parent_holder:2"


def test_a_spliced_chain_whose_parent_digest_does_not_match_is_refused():
    bodies = _default_chain()
    parents = [None, _digest(bodies[0]), hashlib.sha256(b"elsewhere").hexdigest(),
               _digest(bodies[2])]
    got = _refused(bodies, parents=parents)
    assert got["reason"] == "parent_mismatch"
    assert got["finding"] == "parent_not_parent_digest:2"


def test_a_root_that_names_a_parent_is_refused():
    bodies = _default_chain()
    got = _refused(bodies, parents=[hashlib.sha256(b"above").hexdigest(), _digest(bodies[0]),
                                    _digest(bodies[1]), _digest(bodies[2])])
    assert got["reason"] == "parent_mismatch"
    assert got["finding"] == "root_names_a_parent"


def test_a_link_whose_window_closed_before_the_instant_is_refused():
    bodies = _default_chain()
    bodies[1]["expiresAt"] = "2026-06-01T12:00:00Z"
    got = _refused(bodies)
    assert got["reason"] == "grant_not_in_window"
    assert got["finding"] == "outside_window:1"


def test_a_link_whose_window_had_not_opened_is_refused():
    bodies = _default_chain()
    bodies[2]["notBefore"] = "2026-06-03T00:00:00Z"
    got = _refused(bodies)
    assert got["reason"] == "grant_not_in_window"
    assert got["finding"] == "outside_window:2"


def test_a_depth_that_does_not_fall_is_refused():
    bodies = _default_chain()
    bodies[3]["maxDepth"] = bodies[2]["maxDepth"]
    got = _refused(bodies)
    assert got["reason"] == "depth_exceeded"
    assert got["finding"] == "depth_not_falling:3"


# The narrowing axes


def test_a_tool_added_in_the_middle_is_refused_by_name():
    bodies = _default_chain()
    bodies[1]["tools"]["admin"] = {"args": {"op": _constraint("read")}}
    got = _refused(bodies)
    assert got["reason"] == "widens_tools"
    assert got["finding"] == "tool_added:1:admin"


def test_an_argument_added_is_refused_by_name():
    bodies = _default_chain()
    bodies[2]["tools"]["search"]["args"]["lang"] = _constraint("en")
    got = _refused(bodies)
    assert got["reason"] == "widens_arguments"
    assert got["finding"] == "argument_added:2:search.lang"


def test_an_argument_dropped_is_wider_not_narrower():
    """A dropped argument falls back to the tool's default, which the child no longer bounds."""
    bodies = _default_chain()
    del bodies[3]["tools"]["read"]["args"]["doc"]
    got = _refused(bodies)
    assert got["reason"] == "widens_arguments"
    assert got["finding"] == "argument_dropped:3:read.doc"


def test_an_argument_value_widened_is_refused_by_name():
    bodies = _default_chain()
    bodies[3]["tools"]["search"]["args"]["region"] = _constraint("us", "ap")
    got = _refused(bodies)
    assert got["reason"] == "widens_arguments"
    assert got["finding"] == "argument_widened:3:search.region:ap"


def test_an_audience_value_widened_is_refused_by_name():
    bodies = _default_chain()
    bodies[2]["context"]["audience"] = _constraint("a", "e", RECEIVER)
    got = _refused(bodies)
    assert got["reason"] == "widens_audience"
    assert got["finding"] == "audience_widened:2:e"


def test_an_audience_added_where_the_parent_had_none_is_refused():
    bodies = _default_chain()
    bodies[0]["context"] = {}
    bodies[1]["context"] = {"audience": _constraint(RECEIVER)}
    got = _refused(bodies)
    assert got["reason"] == "widens_audience"
    assert got["finding"] == "audience_added:1"


def test_an_expiry_later_than_the_parent_is_refused():
    bodies = _default_chain()
    bodies[3]["expiresAt"] = "2026-06-05T00:00:00Z"
    got = _refused(bodies)
    assert got["reason"] == "widens_expiry"
    assert got["finding"] == "expiry_extended:3"


def test_a_budget_with_more_uses_than_the_parent_is_refused():
    bodies = _default_chain()
    bodies[2]["budget"] = {"uses": 6}
    got = _refused(bodies)
    assert got["reason"] == "widens_budget"
    assert got["finding"] == "budget_uses:2"


def test_a_budget_dropped_below_a_parent_that_had_one_is_refused():
    bodies = _default_chain()
    del bodies[3]["budget"]
    got = _refused(bodies)
    assert got["reason"] == "widens_budget"
    assert got["finding"] == "budget_dropped:3"


def test_a_spend_cap_raised_is_refused_by_name():
    bodies = _default_chain()
    bodies[0]["budget"] = {"uses": 9, "spend": {"arg": "amount", "max": 20}}
    bodies[1]["budget"] = {"uses": 5, "spend": {"arg": "amount", "max": 12}}
    bodies[2]["budget"] = {"uses": 3, "spend": {"arg": "amount", "max": 15}}
    bodies[3]["budget"] = {"uses": 1, "spend": {"arg": "amount", "max": 9}}
    got = _refused(bodies)
    assert got["reason"] == "widens_budget"
    assert got["finding"] == "budget_spend:2"


def test_a_spend_cap_dropped_is_refused_by_name():
    """Dropping a cap the parent carried leaves the child's spend unbounded."""
    bodies = _default_chain()
    bodies[0]["budget"] = {"uses": 9, "spend": {"arg": "amount", "max": 20}}
    bodies[1]["budget"] = {"uses": 5, "spend": {"arg": "amount", "max": 12}}
    got = _refused(bodies)
    assert got["reason"] == "widens_budget"
    assert got["finding"] == "budget_spend:2"


def test_a_revoked_grant_in_the_middle_is_refused_by_name():
    bodies = _default_chain()
    chain = _signed(bodies)
    got = dc.judge_record(_record(chain, revoked=[_digest(chain[1]["body"])]))
    assert got["reason"] == "ancestor_revoked"
    assert got["finding"] == "revoked:1"


def test_a_receiver_outside_the_leaf_audience_is_refused():
    """Narrowing to a set the receiver is not in is inside the parent's bound and still denies."""
    bodies = _default_chain()
    bodies[3]["context"]["audience"] = _constraint("a")
    got = _refused(bodies)
    assert got["reason"] == "receiver_outside_audience"
    assert got["finding"] == "receiver_not_in_leaf_audience"


def test_a_leaf_that_drops_the_audience_admits_nobody_it_bounded():
    """No bound is the widest bound; the audience check precedes the receiver check."""
    bodies = _default_chain()
    bodies[3]["context"] = {}
    got = _refused(bodies)
    assert got["reason"] == "widens_audience"
    assert got["finding"] == "audience_dropped:3"


# The order of the checks: two faults, one verdict


def test_the_signature_is_checked_before_any_narrowing_axis():
    bodies = _default_chain()
    bodies[3]["tools"]["admin"] = {"args": {"op": _constraint("read")}}
    chain = _signed(bodies)
    chain[3]["sig"] = chain[0]["sig"]
    got = dc.judge_record(_record(chain))
    assert got["reason"] == "signature_invalid"


def test_authority_is_checked_before_the_parent_digest():
    """A spliced chain can carry a correct digest with a foreign signer; authority comes first."""
    bodies = _default_chain()
    bodies[2]["issuerKey"] = _key("A")
    parents = [None, _digest(bodies[0]), hashlib.sha256(b"elsewhere").hexdigest(),
               _digest(bodies[2])]
    got = _refused(bodies, signers=("A", "B", "A", "D"), parents=parents)
    assert got["reason"] == "issuer_not_authorised"


def test_the_window_is_checked_before_the_depth():
    bodies = _default_chain()
    bodies[1]["expiresAt"] = "2026-06-01T12:00:00Z"
    bodies[3]["maxDepth"] = bodies[2]["maxDepth"]
    got = _refused(bodies)
    assert got["reason"] == "grant_not_in_window"


def test_the_depth_is_checked_before_the_tool_set():
    bodies = _default_chain()
    bodies[3]["maxDepth"] = bodies[2]["maxDepth"]
    bodies[3]["tools"]["admin"] = {"args": {"op": _constraint("read")}}
    got = _refused(bodies)
    assert got["reason"] == "depth_exceeded"


def test_the_tool_set_is_checked_before_the_arguments():
    bodies = _default_chain()
    bodies[2]["tools"]["admin"] = {"args": {"op": _constraint("read")}}
    bodies[2]["tools"]["read"]["args"]["doc"] = _constraint("d1", "d9")
    got = _refused(bodies)
    assert got["reason"] == "widens_tools"


def test_the_arguments_are_checked_before_the_audience():
    bodies = _default_chain()
    bodies[2]["tools"]["search"]["args"]["region"] = _constraint("us", "ap")
    bodies[2]["context"]["audience"] = _constraint("a", "e", RECEIVER)
    got = _refused(bodies)
    assert got["reason"] == "widens_arguments"


def test_the_audience_is_checked_before_the_expiry():
    bodies = _default_chain()
    bodies[2]["context"]["audience"] = _constraint("a", "e", RECEIVER)
    bodies[2]["expiresAt"] = "2026-06-05T00:00:00Z"
    got = _refused(bodies)
    assert got["reason"] == "widens_audience"


def test_the_expiry_is_checked_before_the_budget():
    bodies = _default_chain()
    bodies[2]["expiresAt"] = "2026-06-05T00:00:00Z"
    bodies[2]["budget"] = {"uses": 6}
    got = _refused(bodies)
    assert got["reason"] == "widens_expiry"


def test_the_budget_is_checked_before_revocation():
    bodies = _default_chain()
    bodies[1]["budget"] = {"uses": 99}
    chain = _signed(bodies)
    got = dc.judge_record(_record(chain, revoked=[_digest(chain[1]["body"])]))
    assert got["reason"] == "widens_budget"
    assert got["finding"] == "budget_uses:1"


def test_revocation_is_checked_before_the_receiver():
    bodies = _default_chain()
    chain = _signed(bodies)
    got = dc.judge_record(_record(chain, receiver="agent-y",
                                  revoked=[_digest(chain[2]["body"])]))
    assert got["reason"] == "ancestor_revoked"


# Reading a file, and an unreadable file


def test_a_record_file_is_judged_and_an_unreadable_one_is_an_error_not_a_refusal():
    directory = tempfile.mkdtemp(prefix="dc-case-")
    good = os.path.join(directory, "good.json")
    with open(good, "w", encoding="utf-8") as handle:
        json.dump(_record(_signed(_default_chain())), handle)
    got = dc.judge_case(good)
    assert got["decision"] == "allow"
    broken = os.path.join(directory, "broken.json")
    with open(broken, "w", encoding="utf-8") as handle:
        handle.write("{")
    got = dc.judge_case(broken)
    assert got["decision"] is None
    assert got["error"].startswith("record_unreadable")


def test_a_directory_that_is_not_this_suite_is_refused():
    directory = tempfile.mkdtemp(prefix="dc-suite-")
    with open(os.path.join(directory, "MANIFEST.json"), "w", encoding="utf-8") as handle:
        json.dump({"suite": "something-else/v1", "vectors": []}, handle)
    with pytest.raises(ValueError):
        dc.load_suite(directory)


# The command line


def test_the_command_line_exits_by_the_decision():
    directory = tempfile.mkdtemp(prefix="dc-cli-")
    cases = []
    for ident, record, expected in (
            ("allow-one", _record(_signed(_default_chain())),
             {"decision": "allow", "reason": "chain_valid"}),
            ("deny-tools", _record(_signed(_widened_tools())),
             {"decision": "deny", "reason": "widens_tools"})):
        folder = os.path.join(directory, "cases", ident)
        os.makedirs(folder)
        with open(os.path.join(folder, "record.json"), "w", encoding="utf-8") as handle:
            json.dump(record, handle)
        cases.append({"id": ident, "path": f"cases/{ident}", "expected": expected})
    with open(os.path.join(directory, "MANIFEST.json"), "w", encoding="utf-8") as handle:
        json.dump({"suite": dc.SUITE, "vectors": cases}, handle)
    allow = os.path.join(directory, "cases", "allow-one", "record.json")
    deny = os.path.join(directory, "cases", "deny-tools", "record.json")
    for path, code in ((allow, 0), (deny, 1), (os.path.join(directory, "nope.json"), 3)):
        proc = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-delegation-chain",
                               "--case", path], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        assert proc.returncode == code, proc.stdout + proc.stderr
    report = os.path.join(directory, "report.jsonl")
    proc = subprocess.run([sys.executable, "-m", "uibc_core.cli", "verify-delegation-chain",
                           "--dir", directory, "--report", report],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "2/2 members conform" in proc.stdout
    with open(report, encoding="utf-8") as handle:
        lines = [json.loads(row) for row in handle if row.strip()]
    assert [line["result"] for line in lines] == ["PASS", "FAIL"]


def _widened_tools():
    bodies = _default_chain()
    bodies[1]["tools"]["admin"] = {"args": {"op": _constraint("read")}}
    return bodies
