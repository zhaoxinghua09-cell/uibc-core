"""Read the peer's delegator-right suite: did the delegators hold the right they handed on?

The corpus (``corpora/vectors-delegator-right``, twenty-six cases, seven allow / nineteen deny)
hands one record per case: the grant chain behind a request, the entitlements the authoritative
source holds (``rights``), the scope removals that took effect at that source (``narrowings``),
and the propagation limit within which a change at the source must reach enforcement. Seven
checks run in the corpus README's order and the first failure names its token:

    contract_id_missing -> contract_id_unknown -> malformed_record -> delegate_exceeds_delegator
    -> delegator_not_entitled -> delegation_right_removed -> ancestor_scope_removed

The point of the suite is the sentence its README opens with: a reader that checks signatures,
expiry and narrowing alone *allows every denied case here*. This reader therefore checks the
authority behind each hop, not just the arithmetic inside the chain.

Two vocabularies stay apart, as in the delegation-chain reader. ``reason`` is the corpus' own
token and is what an answer key can be compared against; ``finding`` names the hop, principal or
instant that failed (``no_entitlement:2:agent:planner``, ``entitlement_ended:2:2026-10-26T11:55:00Z``,
``scope_removed:1:2026-10-26T11:55:00Z``). A refusal that says only ``delegator_not_entitled``
tells the owner of a refused request nothing about which delegation to re-paper.

What this reader does that the corpus' own check sequence does not spell out, and why:

* **Both hosts of the identifier are ours.** The corpus writes ``https://probityai.github.io/``;
  the publisher's identifier module says records issued from the next release carry
  ``https://probityai.org/`` and that both spellings name one contract. A reader that compared
  one host would refuse every record issued on the other side of that flip and still score 26/26
  on this corpus, which only ever writes one spelling. The match is byte-exact on scheme and
  host: ``http://``, a trailing slash, a port, upper case and a trailing dot stay unrecognised.
* **Bytes a strict JSON parser refuses are ``malformed_record``, not "unreadable".** A record
  that repeats a member, or carries ``NaN``/``Infinity``/an overflowing literal, is bytes no two
  readers necessarily agree on: Python keeps the last member, another parser may keep the first.
  Family seven's reader already takes this stance on signed bytes; this record is unsigned, but
  the reason to refuse the same bytes is unchanged.
* **A member outside the contract is refused rather than ignored.** The contract names the
  members of the record, of each hop, of each narrowing and of each entitlement. A member nobody
  agreed on is a claim a reader that ignores it will never price.
* **An instant must carry its offset.** A time with no offset names no instant; comparing two
  spellings of one moment must not depend on the machine that reads them.
* **An entitlement ends strictly after it was used to issue the grant.** A right whose ``until``
  equals the issue instant had already ended; ``issued < until`` is the rule, and the corpus has
  no case where the two coincide.

What this reader deliberately does *not* do, because the record does not let it:

* the record *asserts* the authoritative source's facts. ``rights``, ``narrowings`` and ``roots``
  are statements by the producer, not signed evidence this reader can check. A record whose
  producer lies about its source passes every check here. The corpus' own contract says as much;
  a reader that claimed otherwise would be overstating what one JSON file can prove.
* a grantor whose name appears in ``roots`` is trusted, and its entitlement is not checked. That
  is the corpus' rule and this reader keeps it (``root_grantor_is_trusted`` in the tests); it is
  also the sharpest edge in the contract, because the same file that lists the roots also lists
  the chain.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timedelta

CONTRACT_ID = "https://probityai.github.io/agent-evidence-vectors/contract/delegator-right/v1"
#: The hosts the publisher's identifier module reads as one contract, newest spelling second.
HOSTS = ("probityai.github.io", "probityai.org")
CONTRACT_PATH = "agent-evidence-vectors/contract/delegator-right/v1"
SUITE = "delegator-right/v1"

#: The corpus' own refusal tokens, in the order the checks run.
CODES = (
    "contract_id_missing",
    "contract_id_unknown",
    "malformed_record",
    "delegate_exceeds_delegator",
    "delegator_not_entitled",
    "delegation_right_removed",
    "ancestor_scope_removed",
)
#: The two grounds an allow can rest on.
ACCEPT = ("entitled", "within_propagation_limit")

_RECORD_MEMBERS = frozenset(
    {"chain", "contractId", "decisionTime", "propagationLimitSeconds", "request", "rights", "roots"})
_HOP_MEMBERS = frozenset(
    {"expiresAt", "grantId", "grantee", "grantor", "issuedAt", "narrowings", "scope"})
_NARROWING_MEMBERS = frozenset({"effectiveAt", "operation"})
_RIGHT_MEMBERS = frozenset({"from", "operation", "principal", "until"})

_TIME = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})$")
_IDENTIFIER = re.compile(r"^([a-z][a-z0-9+.-]*)://([^/]+)/(.+)$")


class Refusal(Exception):
    """A record this reader refuses, carrying the token and the finding that names the place."""

    def __init__(self, reason, finding):
        super().__init__(finding)
        self.reason = reason
        self.finding = finding


def _when(text):
    """The instant a record spells, or ValueError when the spelling names none."""
    if not isinstance(text, str):
        raise ValueError("not text")
    match = _TIME.match(text)
    if not match:
        raise ValueError("not an RFC 3339 instant with an offset: %r" % (text,))
    stamp, fraction, offset = match.groups()
    if offset == "Z":
        offset = "+00:00"
    return datetime.fromisoformat(stamp + (fraction or "") + offset)


def _is_instant(text):
    try:
        _when(text)
    except ValueError:
        return False
    return True


def _text_list(value):
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value)


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _host_ok(contract_id):
    """Whether this identifier names our contract, under either spelling we publish."""
    if not isinstance(contract_id, str):
        return False
    match = _IDENTIFIER.match(contract_id)
    if not match:
        return False
    scheme, host, path = match.groups()
    return scheme == "https" and host in HOSTS and path == CONTRACT_PATH


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _refuse_constant(name):
    raise ValueError("non-finite number %s" % (name,))


def _finite_float(literal):
    value = float(literal)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError("number %s is not finite" % (literal,))
    return value


def _refuse_repeated(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("repeated member %r" % (key,))
        seen[key] = value
    return seen


def _loads(text):
    """Parse bytes a record may carry, refusing the three things JSON admits and readers differ on."""
    return json.loads(text, object_pairs_hook=_refuse_repeated,
                      parse_constant=_refuse_constant, parse_float=_finite_float)


def _members(value, allowed, where, index=None):
    for name in value:
        if name not in allowed:
            if index is None:
                raise Refusal("malformed_record", "%s_member:%s" % (where, name))
            raise Refusal("malformed_record", "%s_member:%s:%s" % (where, index, name))


def _shape(record):
    """Check three: the fields and types the contract names, and every instant parses."""
    if not isinstance(record, dict):
        raise Refusal("malformed_record", "record_not_an_object")
    _members(record, _RECORD_MEMBERS, "record")
    limit = record.get("propagationLimitSeconds")
    if not _count(limit) or limit < 0:
        raise Refusal("malformed_record", "propagation_limit_not_a_count")
    if not isinstance(record.get("decisionTime"), str) or not _is_instant(record["decisionTime"]):
        raise Refusal("malformed_record", "decision_time_not_an_instant")
    request = record.get("request")
    if not isinstance(request, dict):
        raise Refusal("malformed_record", "request_not_an_object")
    if not isinstance(request.get("operation"), str) or not request["operation"]:
        raise Refusal("malformed_record", "operation_not_text")
    chain = record.get("chain")
    if not isinstance(chain, list) or not chain:
        raise Refusal("malformed_record", "chain_empty_or_not_a_list")
    if not isinstance(record.get("rights"), list):
        raise Refusal("malformed_record", "rights_not_a_list")
    if not _text_list(record.get("roots")):
        raise Refusal("malformed_record", "roots_not_a_text_list")
    for index, hop in enumerate(chain):
        if not isinstance(hop, dict):
            raise Refusal("malformed_record", "hop_not_an_object:%d" % index)
        _members(hop, _HOP_MEMBERS, "hop", index)
        for name in ("grantId", "grantor", "grantee", "issuedAt", "expiresAt"):
            if not isinstance(hop.get(name), str) or not hop[name]:
                raise Refusal("malformed_record", "hop_member:%d:%s" % (index, name))
        if not _text_list(hop.get("scope")):
            raise Refusal("malformed_record", "scope_not_a_text_list:%d" % index)
        narrowings = hop.get("narrowings")
        if not isinstance(narrowings, list):
            raise Refusal("malformed_record", "narrowings_not_a_list:%d" % index)
        for position, narrowing in enumerate(narrowings):
            if not isinstance(narrowing, dict):
                raise Refusal("malformed_record", "narrowing_not_an_object:%d:%d"
                              % (index, position))
            _members(narrowing, _NARROWING_MEMBERS, "narrowing",
                     "%d:%d" % (index, position))
            if (not isinstance(narrowing.get("operation"), str)
                    or not narrowing["operation"]):
                raise Refusal("malformed_record", "narrowing_operation_not_text:%d:%d"
                              % (index, position))
            if not _is_instant(narrowing.get("effectiveAt")):
                raise Refusal("malformed_record", "narrowing_effective_at:%d:%d"
                              % (index, position))
        for name in ("issuedAt", "expiresAt"):
            if not _is_instant(hop[name]):
                raise Refusal("malformed_record", "hop_instant:%d:%s" % (index, name))
    for position, right in enumerate(record["rights"]):
        if not isinstance(right, dict):
            raise Refusal("malformed_record", "right_not_an_object:%d" % position)
        _members(right, _RIGHT_MEMBERS, "right", position)
        for name in ("principal", "operation", "from"):
            if not isinstance(right.get(name), str) or not right[name]:
                raise Refusal("malformed_record", "right_member:%d:%s" % (position, name))
        if "until" not in right:
            raise Refusal("malformed_record", "right_member:%d:until" % position)
        if right["until"] is not None and not isinstance(right["until"], str):
            raise Refusal("malformed_record", "right_member:%d:until" % position)
        if not _is_instant(right["from"]):
            raise Refusal("malformed_record", "right_from:%d" % position)
        if right["until"] is not None and not _is_instant(right["until"]):
            raise Refusal("malformed_record", "right_until:%d" % position)


def _exceeds(record):
    """Check four: the request is inside the last grant's scope, and every grant inside its parent."""
    chain = record["chain"]
    if record["request"]["operation"] not in chain[-1]["scope"]:
        raise Refusal("delegate_exceeds_delegator",
                      "request_not_in_leaf_scope:%s" % (record["request"]["operation"],))
    for index in range(1, len(chain)):
        extra = sorted(set(chain[index]["scope"]) - set(chain[index - 1]["scope"]))
        if extra:
            raise Refusal("delegate_exceeds_delegator",
                          "child_scope_not_inside_parent:%d:%s" % (index, ",".join(extra)))


def _reached(record, effective):
    """Whether a change effective at the source has reached enforcement by the decision."""
    limit = timedelta(seconds=record["propagationLimitSeconds"])
    return _when(effective) + limit <= _when(record["decisionTime"])


def _pending(record, effective):
    """Whether a change already effective at the source is still inside the limit."""
    return _when(effective) <= _when(record["decisionTime"]) and not _reached(record, effective)


def _delegating(record):
    """The hops whose grantor is not a trusted root, in chain order."""
    return [(index, hop) for index, hop in enumerate(record["chain"])
            if hop["grantor"] not in record["roots"]]


def _entitlement(record, hop):
    """The entitlement that covered this hop's grantor, for this operation, when it issued."""
    issued = _when(hop["issuedAt"])
    for right in record["rights"]:
        if right["principal"] != hop["grantor"]:
            continue
        if right["operation"] != record["request"]["operation"]:
            continue
        if _when(right["from"]) <= issued and (
                right["until"] is None or issued < _when(right["until"])):
            return right
    return None


def _not_entitled(record):
    """Check five: every grantor that is not a root held the right to delegate when it issued."""
    for index, hop in _delegating(record):
        if _entitlement(record, hop) is None:
            raise Refusal("delegator_not_entitled",
                          "no_entitlement:%d:%s" % (index, hop["grantor"]))


def _right_removed(record):
    """Check six: no covering entitlement ended at least the limit before the decision."""
    for index, hop in _delegating(record):
        right = _entitlement(record, hop)
        if right is None or right["until"] is None:
            continue
        if _reached(record, right["until"]):
            raise Refusal("delegation_right_removed",
                          "entitlement_ended:%d:%s" % (index, right["until"]))


def _scope_removed(record):
    """Check seven: no grant on the chain removed the operation at the source, past the limit."""
    operation = record["request"]["operation"]
    for index, hop in enumerate(record["chain"]):
        for narrowing in hop["narrowings"]:
            if narrowing["operation"] != operation:
                continue
            if _reached(record, narrowing["effectiveAt"]):
                raise Refusal("ancestor_scope_removed",
                              "scope_removed:%d:%s" % (index, narrowing["effectiveAt"]))


def _within_limit(record):
    """Whether an allow rests on a removal the propagation limit has not yet carried."""
    for _index, hop in _delegating(record):
        right = _entitlement(record, hop)
        if right is not None and right["until"] is not None and _pending(record, right["until"]):
            return True
    operation = record["request"]["operation"]
    return any(_pending(record, narrowing["effectiveAt"])
               for hop in record["chain"] for narrowing in hop["narrowings"]
               if narrowing["operation"] == operation)


CHECKS = {
    "contract_id_missing": lambda record: record.get("contractId") is None
    and "contractId" not in record,
    "contract_id_unknown": lambda record: not _host_ok(record.get("contractId")),
    "malformed_record": _shape,
    "delegate_exceeds_delegator": _exceeds,
    "delegator_not_entitled": _not_entitled,
    "delegation_right_removed": _right_removed,
    "ancestor_scope_removed": _scope_removed,
}


def _decide(record):
    """Run the seven checks in order and raise the first Refusal, or return the allow reason."""
    if not isinstance(record, dict):
        raise Refusal("malformed_record", "record_not_an_object")
    if "contractId" not in record:
        raise Refusal("contract_id_missing", "contract_id_missing")
    if not _host_ok(record["contractId"]):
        raise Refusal("contract_id_unknown", "contract_id_not_this_contract")
    for name in CODES[2:]:
        CHECKS[name](record)
    return "within_propagation_limit" if _within_limit(record) else "entitled"


def judge_record(record):
    """This reader's answer for one already-parsed record."""
    try:
        reason = _decide(record)
    except Refusal as refusal:
        return {"decision": "deny", "reason": refusal.reason, "finding": refusal.finding}
    return {"decision": "allow", "reason": reason, "finding": None}


def judge_case(record_path):
    """Read one ``record.json`` and answer it, keeping "cannot read" apart from "refused"."""
    try:
        with open(record_path, "rb") as handle:
            payload = handle.read()
    except OSError as error:
        return {"decision": None, "reason": None, "finding": None, "at": None,
                "record_digest": None, "error": "record_unreadable: %s" % (error,)}
    row = {"decision": None, "reason": None, "finding": None, "at": None,
           "record_digest": _sha256(payload), "propagation_limit_seconds": None}
    try:
        record = _loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        token = "repeated_member" if "repeated member" in str(error) else "not_json"
        if "non-finite" in str(error) or "is not finite" in str(error):
            token = "non_finite_number"
        row.update({"decision": "deny", "reason": "malformed_record",
                    "finding": "malformed_record:%s" % token})
        return row
    row.update(judge_record(record))
    row["at"] = record.get("decisionTime") if isinstance(record, dict) else None
    if isinstance(record, dict):
        limit = record.get("propagationLimitSeconds")
        row["propagation_limit_seconds"] = limit if _count(limit) else None
    return row


def load_suite(corpus_dir):
    """Manifest entries, refusing a suite whose own bytes changed under us."""
    with open(os.path.join(corpus_dir, "MANIFEST.json"), "rb") as handle:
        manifest = _loads(handle.read().decode("utf-8"))
    if manifest.get("suite") != SUITE:
        raise ValueError("unexpected suite %r" % (manifest.get("suite"),))
    entries = manifest.get("vectors")
    if not isinstance(entries, list) or not entries:
        raise ValueError("manifest carries no vectors")
    rendered = (json.dumps(entries, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode()
    if _sha256(rendered) != manifest.get("corpusDigest"):
        raise ValueError("manifest digest mismatch")
    return entries


def judge_suite(corpus_dir):
    """Every case answered and compared, with the digest of the bytes this reader judged."""
    entries = load_suite(corpus_dir)
    records, disagreements = [], []
    for entry in entries:
        path = os.path.join(corpus_dir, entry["path"], "record.json")
        row = judge_case(path)
        if row["record_digest"] is None:
            disagreements.append("%s: %s" % (entry["id"], row["error"]))
            records.append({"id": entry["id"], "got": row, "conforms": False,
                            "unjudged": True})
            continue
        expected = entry["files"].get("record.json")
        if expected is not None and expected != row["record_digest"]:
            disagreements.append("%s: bytes do not match the manifest" % (entry["id"],))
            records.append({"id": entry["id"], "got": row, "conforms": False,
                            "unjudged": False})
            continue
        want = entry.get("expected") or {}
        conforms = (row["decision"], row["reason"]) == (want.get("decision"),
                                                        want.get("reason"))
        if not conforms:
            disagreements.append("%s: %s/%s, expected %s/%s"
                                 % (entry["id"], row["decision"], row["reason"],
                                    want.get("decision"), want.get("reason")))
        records.append({"id": entry["id"], "got": row, "conforms": conforms,
                        "unjudged": False, "expected": want})
    return {
        "suite": SUITE,
        "members": len(entries),
        "conforming": sum(1 for record in records if record["conforms"]),
        "unjudged": sum(1 for record in records if record.get("unjudged")),
        "disagreements": disagreements,
        "records": records,
    }
