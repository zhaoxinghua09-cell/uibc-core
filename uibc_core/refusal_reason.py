"""Judge one attestation response against the refusal vocabulary of draft-li-rttp-iqa-addressing-02.

This is the ninth family of another publisher's corpus we read, and the first whose
vocabulary is owned by a third party: the closed set of five refusal reasons and its
priority order are normative in an Internet-Draft (``draft-li-rttp-iqa-addressing-02``,
sections 6.1, 7.2, 8.1 and 8.2), written by ShaoBao Li (Lee) of Aicent Stack, and the
records here were filed by the draft's author. That matters for what "conformant" can
mean: we are not checking our own vocabulary against itself, we are checking that a
response's code is the one the *draft's* order owes. A checker that accepts any applicable
value fails exactly the later-code half of every pair in this suite; a checker that reads
``reason`` as free text passes every non-conformant member.

Ten checks run in this order and the first that fails is the verdict:

1. the record names a contract (``contract_id_missing``);
2. the contract is this one (``contract_id_unknown``);
3. the response carries a ``reason`` member (``reason_member_absent``);
4. ``reason`` is null or one of the five draft values (``reason_outside_closed_set``);
5. at the lease instant the answer is a permit or ``evidence_expired``, the only two
   readings section 6.1 licenses (``answer_outside_both_boundary_readings``);
6. no code is emitted where no condition applies (``refusal_without_condition``);
7. no permit is emitted where a condition applies (``condition_ignored``);
8. the code emitted is the *first* applicable value in the draft's order, not a later
   one (``later_value_emitted``);
9. the observation member stays null when the relied-on observation is absent or stale
   (``observation_backfilled``);
10. a diagnostic read does not move the grant's expiry
    (``evidence_renewed_by_diagnostic_read``).

A record that passes all ten is ``conformant`` with reason ``response_follows_source``,
except at the lease instant with no other condition applying: there the draft declares
the boundary a convention and attaches no consequence to a contradicting declaration,
so the reader answers ``ambiguous`` with ``boundary_undeclared`` (no boundary declared)
or ``declaration_contradicts_use`` (a declared boundary the answer contradicts). The
corpus keeps the author's expected value in ``authorExpected`` and leaves those members
open; collapsing them to a pass or a refusal would invent a decision the draft does not
make.

Two vocabularies are kept apart, as in the families before this one: ``reason`` is the
token a consumer compares against an answer key — the ten draft checks, the two open
questions, and ``response_follows_source`` — while ``finding`` names the value, instant
or declared boundary behind it (``later_value_emitted:emitted=authority_revoked:
owed=evidence_expired``, ``observation_backfilled:asOf=1100``).

Standing we add where the corpus is silent, and say so rather than hide it: a record
that is not an object, or whose members are not the ones this contract names, or whose
``facts`` carry a string where a boolean belongs, is ``malformed_record`` — our token,
which the reference reader never emits because it would throw on those bytes, and which
never appears on a corpus member. Read literally: ``facts.evidenceExpired`` must be
``false``, not ``"false"``; Python's truthiness would treat the string as a live
condition and emit ``evidence_expired`` over a fact that says the opposite.

What this cannot establish: the record states which conditions applied, what the relied
observation was and which boundary a deployment declared. It is a record *of* an answer,
and a record that lies about its own facts is conformant by construction. Nothing here
checks that a response was signed, or that the five values mean what a given
implementation thinks they mean.
"""

from __future__ import annotations

import json
import hashlib
import os
from typing import Any, NamedTuple

CONTRACT_ID = (
    "https://probityai.github.io/agent-evidence-vectors/predicate/v1/refusal-reason-priority"
)
#: The publisher's identifier module declares both hosts for one contract and expects the
#: second to become canonical; a reader that pins one host refuses every record after the
#: flip. Both are accepted, and only then by scheme and host, byte for byte.
HOSTS = ("probityai.github.io", "probityai.org")
CONTRACT_PATH = "/agent-evidence-vectors/predicate/v1/refusal-reason-priority"
SUITE = "refusal-reason-priority/v1"

CONFORMANT = "conformant"
NONCONFORMANT = "nonconformant"
AMBIGUOUS = "ambiguous"
DECISIONS = (CONFORMANT, NONCONFORMANT, AMBIGUOUS)
EXIT_FOR = {CONFORMANT: 0, NONCONFORMANT: 1, AMBIGUOUS: 2}
CONFORMANT_REASON = "response_follows_source"

#: The closed set of section 8.1, in the draft's list order. The order is normative: the
#: reason of a refusal is the *first* value whose condition applies.
FIVE = (
    "evidence_binding_mismatch",
    "evidence_expired",
    "authority_not_determined",
    "authority_revoked",
    "operation_not_permitted",
)

#: The two readings section 6.1 licenses at the lease instant.
LEASE_READINGS = (None, "evidence_expired")

CHECKS = (
    "contract_id_missing",
    "contract_id_unknown",
    "reason_member_absent",
    "reason_outside_closed_set",
    "answer_outside_both_boundary_readings",
    "refusal_without_condition",
    "condition_ignored",
    "later_value_emitted",
    "observation_backfilled",
    "evidence_renewed_by_diagnostic_read",
)
OPEN_QUESTIONS = ("boundary_undeclared", "declaration_contradicts_use")
#: Our own token for bytes the reference reader would throw on; see the module docstring.
MALFORMED = "malformed_record"
REASONS = CHECKS + OPEN_QUESTIONS + (CONFORMANT_REASON, MALFORMED)

#: Members this contract names, per level. A member outside these is refused rather than
#: ignored: a record that says something the contract does not define is not a record of
#: this contract, whatever its verdict looks like.
RECORD_MEMBERS = ("contractId", "recordId", "facts", "response")
FACT_MEMBERS = (
    "bindingMismatch", "evidenceExpired", "authority", "operationPermitted",
    "reliedOnObservation", "diagnosticRead", "grantExpiresAtMs", "leaseInstant",
)
RESPONSE_MEMBERS = ("grantRef", "reason")
GRANT_MEMBERS = ("grant", "evidenceId", "issuedAtMs", "expiresAtMs", "observationAsOfMs")


class Verdict(NamedTuple):
    """The decision, the token an answer key compares, and the fact behind it."""

    decision: str
    reason: str
    finding: str


def _malformed(finding: str) -> Verdict:
    return Verdict(NONCONFORMANT, MALFORMED, finding)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_instant(value: Any) -> bool:
    """Milliseconds since the epoch, as a JSON number, per the draft's member names."""
    return _is_count(value)


def host_of(identifier: str) -> str:
    """The host of a contract id, or empty text when there is none to read."""
    head = identifier.split("://", 1)
    if len(head) != 2 or head[0] != "https":
        return ""
    rest = head[1]
    for end in ("/", "?", "#"):
        rest = rest.split(end, 1)[0]
    return rest


def is_this_contract(identifier: Any) -> bool:
    """Whether an identifier is this contract at one of its two hosts, byte for byte."""
    if not isinstance(identifier, str):
        return False
    if host_of(identifier) not in HOSTS:
        return False
    return identifier.split("://", 1)[1].split("/", 1)[1] == CONTRACT_PATH.lstrip("/")


def _loads(payload: bytes) -> Any:
    """Strict JSON: repeated members, non-finite numbers and overflow literals refused."""
    def pairs(items):
        seen = {}
        for name, value in items:
            if name in seen:
                raise ValueError("repeated member %r" % (name,))
            seen[name] = value
        return seen

    def constant(text):
        raise ValueError("non-finite number %s" % (text,))

    def number(text):
        value = float(text)
        if value in (float("inf"), float("-inf")) or value != value:
            raise ValueError("non-finite number %s" % (text,))
        return value

    return json.loads(payload.decode("utf-8"), object_pairs_hook=pairs,
                      parse_constant=constant, parse_float=number)


def _shape(record: Any) -> Verdict | None:
    """Refuse a record the contract does not describe, naming the member at fault."""
    if not isinstance(record, dict):
        return _malformed("record_not_an_object")
    for name in record:
        if name not in RECORD_MEMBERS:
            return _malformed("record_member:%s" % name)
    facts = record.get("facts")
    if not isinstance(facts, dict):
        return _malformed("facts_not_an_object")
    for name in facts:
        if name not in FACT_MEMBERS:
            return _malformed("fact_member:%s" % name)
    for name in ("bindingMismatch", "evidenceExpired", "operationPermitted"):
        if name in facts and not isinstance(facts[name], bool):
            return _malformed("fact_not_a_boolean:%s" % name)
    if "authority" in facts and not isinstance(facts["authority"], str):
        return _malformed("fact_not_a_text:authority")
    if "grantExpiresAtMs" in facts and not _is_count(facts["grantExpiresAtMs"]):
        return _malformed("fact_not_a_count:grantExpiresAtMs")
    lease = facts.get("leaseInstant")
    if lease is not None:
        if not isinstance(lease, dict):
            return _malformed("lease_not_an_object")
        for name in lease:
            if name not in ("atInstant", "declaredBoundary", "frameAccepted"):
                return _malformed("lease_member:%s" % name)
        for name in ("atInstant", "frameAccepted"):
            if name in lease and not isinstance(lease[name], bool):
                return _malformed("lease_not_a_boolean:%s" % name)
        if "atInstant" not in lease:
            return _malformed("lease_member_absent:atInstant")
        boundary = lease.get("declaredBoundary")
        if boundary is not None and boundary not in ("inclusive", "exclusive"):
            return _malformed("lease_boundary_not_a_convention:%r" % (boundary,))
    relied = facts.get("reliedOnObservation")
    if relied is not None:
        if not isinstance(relied, dict):
            return _malformed("relied_not_an_object")
        for name in relied:
            if name not in ("present", "fresh", "asOfMs"):
                return _malformed("relied_member:%s" % name)
        for name in ("present", "fresh"):
            if name == "present" and name not in relied:
                return _malformed("relied_member_absent:present")
            if name in relied and not isinstance(relied[name], bool):
                return _malformed("relied_not_a_boolean:%s" % name)
        if relied.get("asOfMs") is not None and not _is_count(relied["asOfMs"]):
            return _malformed("relied_instant:asOfMs")
    diagnostic = facts.get("diagnosticRead")
    if diagnostic is not None:
        if not isinstance(diagnostic, dict):
            return _malformed("diagnostic_read_not_an_object")
        for name in diagnostic:
            if name not in ("asOfMs", "successful"):
                return _malformed("diagnostic_member:%s" % name)
        if "successful" in diagnostic and not isinstance(diagnostic["successful"], bool):
            return _malformed("diagnostic_not_a_boolean:successful")
        if diagnostic.get("asOfMs") is not None and not _is_count(diagnostic["asOfMs"]):
            return _malformed("diagnostic_instant:asOfMs")
    response = record.get("response")
    if not isinstance(response, dict):
        return _malformed("response_not_an_object")
    for name in response:
        if name not in RESPONSE_MEMBERS:
            return _malformed("response_member:%s" % name)
    grant = response.get("grantRef")
    if not isinstance(grant, dict):
        return _malformed("grant_ref_not_an_object")
    for name in grant:
        if name not in GRANT_MEMBERS:
            return _malformed("grant_ref_member:%s" % name)
    for name in ("issuedAtMs", "expiresAtMs"):
        if name in grant and not _is_instant(grant[name]):
            return _malformed("grant_ref_instant:%s" % name)
    if grant.get("observationAsOfMs") is not None and not _is_count(grant["observationAsOfMs"]):
        return _malformed("grant_ref_instant:observationAsOfMs")
    for name in ("grant", "evidenceId"):
        if name in grant and not isinstance(grant[name], str):
            return _malformed("grant_ref_not_a_text:%s" % name)
    return None


def applicable(facts: dict) -> list[str]:
    """The values of the closed set whose condition applies, in the draft's list order."""
    found = []
    if facts.get("bindingMismatch") is True:
        found.append("evidence_binding_mismatch")
    if facts.get("evidenceExpired") is True:
        found.append("evidence_expired")
    if facts.get("authority") in ("unreachable", "staleObservation"):
        found.append("authority_not_determined")
    if facts.get("authority") == "revoked":
        found.append("authority_revoked")
    if facts.get("operationPermitted") is False:
        found.append("operation_not_permitted")
    return found


def lease_only(facts: dict) -> bool:
    """At the lease instant with nothing else applying, the boundary decides."""
    return facts.get("leaseInstant") is not None and not applicable(facts)


def owed(facts: dict) -> tuple[str | None, ...]:
    """What the draft licenses as the reason: the first applicable value, or none."""
    if lease_only(facts):
        return LEASE_READINGS
    found = applicable(facts)
    return (found[0],) if found else (None,)


def emitted(record: dict) -> str | None:
    """The code the response emitted, or None for a permit."""
    reason = record["response"].get("reason")
    return None if reason is None else reason


def _relied_fresh(facts: dict) -> bool:
    relied = facts.get("reliedOnObservation")
    return bool(relied is not None and relied.get("present") is True
                and relied.get("fresh") is True)


def _backfilled(record: dict) -> bool:
    facts = record["facts"]
    if facts.get("reliedOnObservation") is None or _relied_fresh(facts):
        return False
    return record["response"]["grantRef"].get("observationAsOfMs") is not None


def _renewed(record: dict) -> bool:
    facts = record["facts"]
    if facts.get("diagnosticRead") is None or _relied_fresh(facts):
        return False
    expires = record["response"]["grantRef"].get("expiresAtMs")
    limit = facts.get("grantExpiresAtMs")
    return bool(expires is not None and limit is not None and expires > limit)


def _derived_boundary(lease: dict) -> str | None:
    """The code a declared boundary owes at the lease instant, or None for a permit."""
    return None if lease.get("declaredBoundary") == "inclusive" else "evidence_expired"


def _open_question(record: dict) -> str | None:
    """Which question section 6.1 leaves open for this record, if any."""
    facts = record["facts"]
    lease = facts.get("leaseInstant")
    if lease is None or applicable(facts):
        return None
    if lease.get("declaredBoundary") is None:
        return "boundary_undeclared"
    if emitted(record) != _derived_boundary(lease):
        return "declaration_contradicts_use"
    return None


def first_failure(record: dict, skip: frozenset = frozenset()) -> str | None:
    """The first of the ten checks this record fails, or None.

    ``skip`` switches named checks off so our own tests can show that each one is forced
    by some member; a reader never sets it.
    """
    response, facts = record["response"], record["facts"]

    def code():
        return emitted(record)

    def licensed() -> tuple:
        return owed(facts)

    def wrong_value() -> bool:
        return not lease_only(facts) and code() not in licensed()

    def first_licensed():
        values = licensed()
        return values[0]

    failures = {
        "contract_id_missing": lambda: "contractId" not in record,
        "contract_id_unknown": lambda: not is_this_contract(record.get("contractId")),
        "reason_member_absent": lambda: "reason" not in response,
        "reason_outside_closed_set": lambda: (
            response.get("reason") is not None and response.get("reason") not in FIVE
        ),
        "answer_outside_both_boundary_readings": lambda: (
            lease_only(facts) and code() not in LEASE_READINGS
        ),
        "refusal_without_condition": lambda: (
            wrong_value() and licensed() == (None,) and code() is not None
        ),
        "condition_ignored": lambda: wrong_value() and code() is None,
        "later_value_emitted": lambda: (
            wrong_value() and code() is not None and licensed() != (None,)
        ),
        "observation_backfilled": lambda: _backfilled(record),
        "evidence_renewed_by_diagnostic_read": lambda: _renewed(record),
    }
    for name in CHECKS:
        if name not in skip and failures[name]():
            return name
    return None


def _code_text(value: Any) -> str:
    """A code or a permit, spelled the way a reader of the line would say it."""
    return "permit" if value is None else str(value)


def _flag_text(value: Any) -> str:
    return {True: "true", False: "false"}.get(value, str(value))


def finding_for(record: dict, reason: str) -> str:
    """The fact behind a reason, in the two-vocabulary form the reports carry."""
    response, facts = record["response"], record["facts"]
    code = emitted(record)
    if reason == "contract_id_missing":
        return "contract_id_missing"
    if reason == "contract_id_unknown":
        seen = record.get("contractId")
        return "contract_id_unknown:%s" % (str(seen)[:80],) if seen is not None \
            else "contract_id_unknown:no-contractId"
    if reason == "reason_member_absent":
        return "reason_member_absent"
    if reason == "reason_outside_closed_set":
        return "reason_outside_closed_set:%s" % (str(response.get("reason"))[:40],)
    if reason == "answer_outside_both_boundary_readings":
        return "answer_outside_both_boundary_readings:%s" % (_code_text(code),)
    if reason == "refusal_without_condition":
        return "refusal_without_condition:emitted=%s" % (_code_text(code),)
    if reason == "condition_ignored":
        return "condition_ignored:owed=%s" % (_code_text(owed(facts)[0]),)
    if reason == "later_value_emitted":
        return "later_value_emitted:emitted=%s:owed=%s" % (
            _code_text(code), _code_text(owed(facts)[0]))
    if reason == "observation_backfilled":
        return "observation_backfilled:asOf=%s" % (
            response["grantRef"].get("observationAsOfMs"),)
    if reason == "evidence_renewed_by_diagnostic_read":
        return "evidence_renewed_by_diagnostic_read:expires=%s:fact=%s" % (
            response["grantRef"].get("expiresAtMs"), facts.get("grantExpiresAtMs"))
    if reason == "boundary_undeclared":
        return "boundary_undeclared:atInstant=%s" % (
            _flag_text(facts["leaseInstant"].get("atInstant")),)
    if reason == "declaration_contradicts_use":
        lease = facts["leaseInstant"]
        return "declaration_contradicts_use:declared=%s:emitted=%s" % (
            lease.get("declaredBoundary"), _code_text(code))
    return "response_follows_source:first=%s" % (_code_text(owed(facts)[0]),)


def judge_record(record: dict, skip: frozenset = frozenset()) -> Verdict:
    """The verdict for one parsed record."""
    shape = _shape(record)
    if shape is not None:
        return shape
    failure = first_failure(record, skip)
    if failure is not None:
        return Verdict(NONCONFORMANT, failure, finding_for(record, failure))
    question = _open_question(record)
    if question is not None:
        return Verdict(AMBIGUOUS, question, finding_for(record, question))
    return Verdict(CONFORMANT, CONFORMANT_REASON, finding_for(record, CONFORMANT_REASON))


def retained(record: dict) -> dict:
    """The emitted code and the licensed ones, the two fields the corpus declares."""
    response = record["response"]
    if "reason" not in response:
        was = "absent"
    else:
        was = "null" if response["reason"] is None else str(response["reason"])
    return {"emitted": was,
            "owed": "|".join(sorted("null" if value is None else value
                                    for value in owed(record["facts"])))}


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def judge_case(path: str) -> dict:
    """Judge one ``record.json``, keeping unreadable bytes apart from a wrong answer."""
    row = {"decision": None, "reason": None, "finding": None, "record_digest": None,
           "retained": None, "error": None}
    try:
        payload = open(path, "rb").read()
    except OSError as error:
        row["error"] = "record_unreadable: %s" % (error,)
        return row
    row["record_digest"] = _sha256(payload)
    try:
        record = _loads(payload)
    except (UnicodeDecodeError, ValueError) as error:
        token = "repeated_member" if "repeated member" in str(error) else "not_json"
        if "non-finite" in str(error):
            token = "non_finite_number"
        verdict = _malformed("malformed_record:%s" % token)
        row.update({"decision": verdict.decision, "reason": verdict.reason,
                    "finding": verdict.finding})
        return row
    verdict = judge_record(record)
    row.update({"decision": verdict.decision, "reason": verdict.reason,
                "finding": verdict.finding})
    if isinstance(record, dict) and isinstance(record.get("facts"), dict) \
            and isinstance(record.get("response"), dict):
        row["retained"] = retained(record)
    return row


def load_suite(root: str) -> dict:
    """Read a corpus directory: the manifest, its members, and the digest of each record."""
    manifest_path = os.path.join(root, "MANIFEST.json")
    manifest = _loads(open(manifest_path, "rb").read())
    members = []
    for entry in manifest.get("vectors", []):
        path = os.path.join(root, entry["path"], "record.json")
        # A member whose record.json is not there is not a disagreement and not a
        # pass: the judge_case below reads it again and reports the error, so the
        # corpus keeps the member in its denominator instead of crashing here.
        try:
            payload = open(path, "rb").read()
            digest = _sha256(payload)
        except OSError:
            digest = None
        members.append({
            "id": entry.get("id"),
            "path": entry["path"],
            "expected": entry.get("expected") or {},
            "retained": entry.get("retained") or {},
            "files": entry.get("files") or {},
            "digest": digest,
            "digest_matches": digest is not None
            and (entry.get("files") or {}).get("record.json") in (None, digest),
        })
    corpus_digest = manifest.get("corpusDigest")
    recomputed = _sha256((json.dumps(manifest.get("vectors", []), indent=2, sort_keys=True,
                                     ensure_ascii=True) + "\n").encode("ascii"))
    return {"suite": manifest.get("suite"), "contract_id": manifest.get("contractId"),
            "members": members, "corpus_digest": corpus_digest,
            "corpus_digest_matches": corpus_digest in (None, recomputed)}


def judge_suite(root: str) -> dict:
    """Judge every member of a corpus and compare each with the answer key.

    A member whose bytes could not be read is counted apart from the ones that
    disagreed: ``unjudged`` says how many of ``members`` never produced an answer,
    so a caller can tell "one member answered wrong" (exit 1) from "one member was
    never answered" (exit 3).
    """
    corpus = load_suite(root)
    rows, conforming, unjudged = [], 0, 0
    for entry in corpus["members"]:
        row = judge_case(os.path.join(root, entry["path"], "record.json"))
        got = {"decision": row["decision"], "reason": row["reason"]}
        if row["error"]:
            unjudged += 1
            agrees = False
        else:
            agrees = (got == entry["expected"]
                      and row["retained"] == entry["retained"]
                      and entry["digest_matches"])
        conforming += int(bool(agrees))
        rows.append({"id": entry["id"], "got": got, "conforms": bool(agrees),
                     "expected": entry["expected"], "finding": row["finding"],
                     "retained": row["retained"],
                     "record_digest": row["record_digest"],
                     "error": row["error"], "unjudged": bool(row["error"]),
                     "digest_matches": entry["digest_matches"],
                     "retained_matches": row["retained"] == entry["retained"]})
    return {"suite": corpus["suite"], "members": len(corpus["members"]),
            "conforming": conforming, "unjudged": unjudged,
            "corpus_digest": corpus["corpus_digest"],
            "corpus_digest_matches": corpus["corpus_digest_matches"],
            "records": rows}
