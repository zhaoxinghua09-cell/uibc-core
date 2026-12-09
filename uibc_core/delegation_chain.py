"""Read the peer's delegation-chain suite: is a handed-down chain still inside the root's grant?

The corpus (``corpora/vectors-delegation-chain``, twenty cases, three allow / seventeen deny)
hands one record: four signed grants root to leaf, the trusted root key ids, the instant the
chain is judged at, the receiving agent, and the digests of revoked grants. Fifteen checks are
applied in the order the corpus README names them and the first failure names its coarse token:

    contract_id_missing -> contract_id_unknown -> malformed_record -> signature_invalid ->
    issuer_not_authorised -> parent_mismatch -> grant_not_in_window -> depth_exceeded ->
    widens_tools -> widens_arguments -> widens_audience -> widens_expiry -> widens_budget ->
    ancestor_revoked -> receiver_outside_audience

Two vocabularies are in play and this reader keeps them apart. The coarse token is the corpus'
own and is what an answer key can be compared against. The precise finding (``finding``) says
which grant, tool or argument failed, because a verdict of ``widens_arguments`` that does not
say *which* argument is of no use to the party deciding whether to re-issue a grant. A reader
that reported only the coarse token would agree with the corpus and still tell a caller
nothing it could act on.

What this reader refuses that the corpus' check sequence does not spell out, and why:

* a body member outside the contract (``body_member:<depth>:<name>``) — a grant is signed bytes;
  a member the contract does not name is a claim nobody agreed on, and silently ignoring it
  would let a producer smuggle meaning past every reader that does the same;
* a top-level record member outside the contract, for the same reason;
* an instant with no offset, or any instant outside the one grammar (RFC 3339 date-time, at
  most microseconds, offset required) — a time with no offset names no instant, and comparing
  two spellings of the same moment would answer differently on different machines;
* a chain where a *later* grant is signed by a key that is not the holder above it, before
  checking the parent digest — authority is checked before linkage because a spliced chain can
  be made to carry a correct digest with a foreign signer.

One thing the narrowing proof must not get wrong: an argument the child drops is *wider*, not
narrower. The corpus' closed-world argument rule means a call without that argument falls back
to the tool's default, which the parent's constraint bounded and the child's absence does not.
This reader refuses a dropped argument as ``widens_arguments`` (``argument_dropped``); the
corpus has no case for it, so the checked-in tests build one. The same reasoning applies to a
child that drops the audience its parent carried: no bound is the widest bound.

Nothing here compares two instants textually, and nothing here trusts a digest a record carries
about itself: the parent link is recomputed from the parent body's canonical bytes, and the
revocation test is against the digest recomputed the same way, so a record cannot pass by
naming a revocation that matches its own spelling of a digest.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone

from . import canonical, ed25519

CONTRACT_ID = "https://probityai.github.io/agent-evidence-vectors/contract/delegation-chain/v1"
DOMAIN = b"probity-grant-v1\x00"
SUITE = "delegation-chain/v1"

#: The corpus' own tokens, in the order the checks run; the first refusal names one of them.
CODES = (
    "contract_id_missing",
    "contract_id_unknown",
    "malformed_record",
    "signature_invalid",
    "issuer_not_authorised",
    "parent_mismatch",
    "grant_not_in_window",
    "depth_exceeded",
    "widens_tools",
    "widens_arguments",
    "widens_audience",
    "widens_expiry",
    "widens_budget",
    "ancestor_revoked",
    "receiver_outside_audience",
)

ACCEPT = "chain_valid"

_BODY_MEMBERS = {
    "grantId", "issuerKey", "holderKey", "parent", "notBefore", "expiresAt", "maxDepth",
    "context", "tools", "budget",
}
_RECORD_MEMBERS = {"contractId", "at", "chain", "receiver", "revoked", "rootKeyIds"}

#: RFC 3339 section 5.6 date-time, at most microseconds, years 0001 to 9999, offset required for
#: an instant to exist. Digits are 0-9 only: ``\d`` matches every script's digits and ``int``
#: reads them, so one instant would have many spellings.
_INSTANT = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})"
    r"(?:\.([0-9]{1,6}))?(Z|[+-][0-9]{2}:[0-9]{2})?"
)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class Refusal(Exception):
    """The first check that failed: its coarse token, and the precise finding behind it."""

    def __init__(self, reason: str, finding: str = ""):
        self.reason = reason
        self.finding = finding or reason
        super().__init__(self.finding)


def _b64(text: object) -> bytes:
    """The bytes a canonical base64 string names; ``ValueError`` for anything else."""
    if not isinstance(text, str):
        raise ValueError("not_base64_text")
    try:
        raw = base64.b64decode(text.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError):
        raise ValueError("not_base64") from None
    if base64.b64encode(raw).decode("ascii") != text:
        raise ValueError("not_canonical_base64")
    return raw


def _key_id(raw_key: bytes) -> str:
    return hashlib.sha256(raw_key).hexdigest()


def _digest(body: dict) -> str:
    return hashlib.sha256(canonical.canonicalize(body)).hexdigest()


def _micros(text: object) -> int:
    """The instant an RFC 3339 timestamp names, as epoch microseconds; refuses anything else."""
    match = _INSTANT.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        raise ValueError("instant_invalid")
    year, month, day, hour, minute, second, fraction, offset = match.groups()
    if offset is None:
        raise ValueError("instant_offset_missing")
    if offset == "Z":
        zone = timezone.utc
    else:
        hours, minutes = int(offset[1:3]), int(offset[4:6])
        if hours > 23 or minutes > 59:
            raise ValueError("instant_invalid")
        zone = timezone((-1 if offset[0] == "-" else 1) * timedelta(hours=hours, minutes=minutes))
    try:
        moment = datetime(int(year), int(month), int(day), int(hour), int(minute), int(second),
                          int((fraction or "0").ljust(6, "0")), zone)
    except ValueError:
        raise ValueError("instant_invalid") from None
    return (moment - _EPOCH) // timedelta(microseconds=1)


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _check_record(record: object) -> tuple[list[dict], int]:
    """The four bodies and the judging instant, or the first refusal of the shape checks."""
    if not isinstance(record, dict):
        raise Refusal("malformed_record", "record_not_an_object")
    if "contractId" not in record:
        raise Refusal("contract_id_missing")
    if record["contractId"] != CONTRACT_ID:
        raise Refusal("contract_id_unknown", "contract_id_not_this_contract")
    members = set(record) - _RECORD_MEMBERS
    if members:
        raise Refusal("malformed_record", "record_member:" + sorted(members)[0])
    chain = record.get("chain")
    if not isinstance(chain, list) or not chain:
        raise Refusal("malformed_record", "chain_empty_or_not_a_list")
    try:
        when = _micros(record.get("at"))
    except ValueError as exc:
        raise Refusal("malformed_record", f"at:{exc}") from None
    if not isinstance(record.get("receiver"), str) or not record["receiver"]:
        raise Refusal("malformed_record", "receiver_not_text")
    for name in ("revoked", "rootKeyIds"):
        value = record.get(name)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise Refusal("malformed_record", f"{name}_not_a_text_list")
    bodies = []
    for depth, signed in enumerate(chain):
        if not isinstance(signed, dict) or set(signed) != {"body", "sig"}:
            raise Refusal("malformed_record", f"grant_members:{depth}")
        body = signed["body"]
        if not isinstance(body, dict):
            raise Refusal("malformed_record", f"body_not_an_object:{depth}")
        extra = set(body) - _BODY_MEMBERS
        if extra:
            raise Refusal("malformed_record", f"body_member:{depth}:{sorted(extra)[0]}")
        for name in ("grantId", "issuerKey", "holderKey"):
            if not isinstance(body.get(name), str) or not body[name]:
                raise Refusal("malformed_record", f"{name}_not_text:{depth}")
        tools = body.get("tools")
        if not isinstance(tools, dict) or not tools:
            raise Refusal("malformed_record", f"tools_not_an_object:{depth}")
        context = body.get("context")
        if not isinstance(context, dict):
            raise Refusal("malformed_record", f"context_not_an_object:{depth}")
        if not _is_count(body.get("maxDepth")):
            raise Refusal("malformed_record", f"maxDepth_not_a_count:{depth}")
        budget = body.get("budget", None)
        if "budget" in body:
            if not isinstance(budget, dict) or not budget or set(budget) - {"uses", "spend"}:
                raise Refusal("malformed_record", f"budget_shape:{depth}")
            if "uses" in budget and not _is_count(budget["uses"]):
                raise Refusal("malformed_record", f"budget_uses_not_a_count:{depth}")
            if "spend" in budget:
                spend = budget["spend"]
                if (not isinstance(spend, dict) or set(spend) != {"arg", "max"}
                        or not isinstance(spend["arg"], str)
                        or not isinstance(spend["max"], (int, float))
                        or isinstance(spend["max"], bool) or spend["max"] < 0):
                    raise Refusal("malformed_record", f"budget_spend_shape:{depth}")
        for name in ("notBefore", "expiresAt"):
            try:
                _micros(body.get(name))
            except ValueError as exc:
                raise Refusal("malformed_record", f"{name}:{exc}:{depth}") from None
        for tool in sorted(tools):
            spec = tools[tool]
            if not isinstance(spec, dict) or set(spec) - {"args"}:
                raise Refusal("malformed_record", f"tool_member:{depth}:{tool}")
            if not isinstance(spec.get("args"), dict):
                raise Refusal("malformed_record", f"tool_args_not_an_object:{depth}:{tool}")
            for arg in sorted(spec["args"]):
                _constraint(spec["args"][arg], "malformed_record", f"arg_constraint:{depth}:{tool}.{arg}")
        for key in sorted(context):
            _constraint(context[key], "malformed_record", f"context_constraint:{depth}:{key}")
        bodies.append(body)
    return bodies, when


def _constraint(value: object, reason: str, finding: str) -> dict:
    """The one constraint shape this contract names: a closed ``one_of`` over a value list."""
    if not isinstance(value, dict) or set(value) != {"type", "values"} or value["type"] != "one_of":
        raise Refusal(reason, finding)
    values = value["values"]
    if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
        raise Refusal(reason, finding)
    return value


def judge_record(record: object) -> dict:
    """The verdict for one record: allow with ``chain_valid``, or deny with the first refusal.

    The returned dict carries both vocabularies: ``reason`` is the corpus' token and ``finding``
    names the grant, tool or argument behind it. ``refused_at`` is the index of the failing
    grant where one can be named, and null otherwise. A refusal is a verdict, not an exception:
    ``{"decision": None}`` is reserved for a record that could not be read at all.
    """
    try:
        return _decide(record)
    except Refusal as exc:
        return _refusal(record, exc)


def _refusal(record: object, exc: Refusal) -> dict:
    """The line a refusal becomes: the token, the finding, and the digests it could form."""
    refused_at = None
    tail = exc.finding.rsplit(":", 1)[-1]
    if tail.isdigit():
        refused_at = int(tail)
    digests = None
    if isinstance(record, dict) and isinstance(record.get("chain"), list):
        digests = []
        for signed in record["chain"]:
            body = signed.get("body") if isinstance(signed, dict) else None
            if not isinstance(body, dict):
                break
            try:
                digests.append(_digest(body))
            except (ValueError, TypeError):
                break
    return {"decision": "deny", "reason": exc.reason, "finding": exc.finding,
            "refused_at": refused_at, "digests": digests,
            "at": record.get("at") if isinstance(record, dict) else None}


def _decide(record: object) -> dict:
    """The checks in order; each failure raises the refusal that names it."""
    bodies, when = _check_record(record)
    chain = record["chain"]
    # 4. every signature verifies under the grant's own issuer key
    for depth, signed in enumerate(chain):
        body = bodies[depth]
        try:
            raw = _b64(body["issuerKey"])
            if len(raw) != 32:
                raise ValueError("issuer_key_not_ed25519")
            if not ed25519.verify(raw, DOMAIN + canonical.canonicalize(body), _b64(signed["sig"])):
                raise ValueError("signature_does_not_verify")
        except ValueError as exc:
            raise Refusal("signature_invalid", f"{exc}:{depth}") from None
    roots = set(record["rootKeyIds"])
    # 5. the first issuer is a pinned root; each later issuer is the holder of the grant above
    for depth, body in enumerate(bodies):
        if depth == 0:
            if _key_id(_b64(body["issuerKey"])) not in roots:
                raise Refusal("issuer_not_authorised", "root_not_pinned")
        elif body["issuerKey"] != bodies[depth - 1]["holderKey"]:
            raise Refusal("issuer_not_authorised", f"issuer_not_parent_holder:{depth}")
    # 6. the first grant has no parent; each later parent is the digest of the grant above
    for depth, body in enumerate(bodies):
        if depth == 0:
            if body.get("parent") is not None:
                raise Refusal("parent_mismatch", "root_names_a_parent")
        elif body.get("parent") != _digest(bodies[depth - 1]):
            raise Refusal("parent_mismatch", f"parent_not_parent_digest:{depth}")
    # 7. the judging instant is inside every grant's window
    for depth, body in enumerate(bodies):
        if not _micros(body["notBefore"]) <= when <= _micros(body["expiresAt"]):
            raise Refusal("grant_not_in_window", f"outside_window:{depth}")
    # 8. depth falls by at least one per hop
    for depth in range(1, len(bodies)):
        if bodies[depth]["maxDepth"] > bodies[depth - 1]["maxDepth"] - 1:
            raise Refusal("depth_exceeded", f"depth_not_falling:{depth}")
    # 9. each grant's tools are inside its parent's
    for depth in range(1, len(bodies)):
        child, parent = bodies[depth], bodies[depth - 1]
        added = sorted(set(child["tools"]) - set(parent["tools"]))
        if added:
            raise Refusal("widens_tools", f"tool_added:{depth}:{added[0]}")
    # 10. each tool's arguments are inside the parent's, name by name and value by value
    for depth in range(1, len(bodies)):
        child, parent = bodies[depth], bodies[depth - 1]
        for tool in sorted(child["tools"]):
            child_args = child["tools"][tool]["args"]
            parent_args = parent["tools"][tool]["args"]
            added = sorted(set(child_args) - set(parent_args))
            if added:
                raise Refusal("widens_arguments", f"argument_added:{depth}:{tool}.{added[0]}")
            dropped = sorted(set(parent_args) - set(child_args))
            if dropped:
                raise Refusal("widens_arguments", f"argument_dropped:{depth}:{tool}.{dropped[0]}")
            for name in sorted(child_args):
                widened = sorted(set(child_args[name]["values"]) - set(parent_args[name]["values"]))
                if widened:
                    raise Refusal("widens_arguments",
                                  f"argument_widened:{depth}:{tool}.{name}:{widened[0]}")
    # 11. each audience is inside its parent's
    for depth in range(1, len(bodies)):
        child, parent = bodies[depth], bodies[depth - 1]
        child_audience = child["context"].get("audience")
        parent_audience = parent["context"].get("audience")
        if child_audience is None:
            if parent_audience is not None:
                raise Refusal("widens_audience", f"audience_dropped:{depth}")
            continue
        if parent_audience is None:
            raise Refusal("widens_audience", f"audience_added:{depth}")
        widened = sorted(set(child_audience["values"]) - set(parent_audience["values"]))
        if widened:
            raise Refusal("widens_audience", f"audience_widened:{depth}:{widened[0]}")
    # 12. each grant expires no later than its parent
    for depth in range(1, len(bodies)):
        if _micros(bodies[depth]["expiresAt"]) > _micros(bodies[depth - 1]["expiresAt"]):
            raise Refusal("widens_expiry", f"expiry_extended:{depth}")
    # 13. each budget is no larger than its parent's
    for depth in range(1, len(bodies)):
        child, parent = bodies[depth], bodies[depth - 1]
        if "budget" not in parent:
            continue
        if "budget" not in child:
            raise Refusal("widens_budget", f"budget_dropped:{depth}")
        if "uses" in parent["budget"]:
            child_uses = child["budget"].get("uses", parent["budget"]["uses"] + 1)
            if child_uses > parent["budget"]["uses"]:
                raise Refusal("widens_budget", f"budget_uses:{depth}")
        if "spend" in parent["budget"]:
            child_spend = child["budget"].get("spend")
            if (child_spend is None or child_spend["arg"] != parent["budget"]["spend"]["arg"]
                    or child_spend["max"] > parent["budget"]["spend"]["max"]):
                raise Refusal("widens_budget", f"budget_spend:{depth}")
    # 14. no grant in the chain is revoked; the digest is recomputed, never read from the record
    revoked = set(record["revoked"])
    for depth, body in enumerate(bodies):
        if _digest(body) in revoked:
            raise Refusal("ancestor_revoked", f"revoked:{depth}")
    # 15. the receiving agent is in the last grant's audience
    audience = bodies[-1]["context"].get("audience")
    if audience is None or record["receiver"] not in audience["values"]:
        raise Refusal("receiver_outside_audience", "receiver_not_in_leaf_audience")
    digests = [_digest(body) for body in bodies]
    return {"decision": "allow", "reason": ACCEPT, "finding": ACCEPT, "refused_at": None,
            "digests": digests, "at": record["at"]}


def judge_case(path: str) -> dict:
    """Judge one record file.

    An unreadable file is an error, not a refusal: ``{"decision": None, "error": ...}``, because
    "I could not read it" and "it is invalid" are the two things a caller must keep apart.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        return {"decision": None, "error": f"record_unreadable: {exc}", "reason": None,
                "finding": None, "refused_at": None, "digests": None, "at": None}
    return judge_record(record)


def load_suite(directory: str) -> list[dict]:
    """Every case of a corpus directory, with the answer key its manifest declares."""
    with open(os.path.join(directory, "MANIFEST.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    if manifest.get("suite") != SUITE:
        raise ValueError(f"not the {SUITE} suite: {manifest.get('suite')!r}")
    return [{"id": vector["id"], "path": os.path.join(directory, vector["path"], "record.json"),
             "expected": vector["expected"], "edit": vector.get("edit", "")}
            for vector in manifest["vectors"]]


def judge_suite(directory: str) -> dict:
    """Judge the whole corpus: per-case verdicts, and the fields an answer key records.

    A case whose record could not be read is counted in ``unjudged``, apart from
    the cases that answered wrong: one is a finding about the reader, the other
    about the chain.
    """
    cases = load_suite(directory)
    records = []
    for case in cases:
        got = judge_case(case["path"])
        expected = case["expected"]
        record = {"id": case["id"], "expected": expected, "got": got}
        if got.get("error"):
            record["conforms"] = False
            record["mismatched"] = ["unreadable"]
            record["unjudged"] = True
        else:
            fields = [name for name in ("decision", "reason") if got.get(name) != expected.get(name)]
            record["conforms"] = not fields
            record["mismatched"] = fields
            record["unjudged"] = False
        records.append(record)
    members = len(records)
    conforming = sum(1 for record in records if record["conforms"])
    unjudged = sum(1 for record in records if record["unjudged"])
    return {"suite": SUITE, "members": members, "conforming": conforming,
            "unjudged": unjudged, "records": records}
