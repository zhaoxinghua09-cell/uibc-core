"""Read a record that claims authority at the instant something was dispatched.

The peer's `authority-at-dispatch/v1` suite asks one question fourteen times: an
approval says *someone agreed to an action once*, so what else has to hold at
the moment the action leaves? The cases make the answer observable by holding
the approved bytes still and varying one thing at a time — the evidence's age,
a grant's window, a revocation's timestamp, a hop's scope, or the bytes and
target actually dispatched.

Eight checks run in the order the suite names them, and the first failure is
the verdict:

1. the record carries ``contractId``                      -> ``contract_id_missing``
2. that id is the authority-at-dispatch contract           -> ``contract_id_unknown``
3. ``evidenceAgeSeconds`` equals decision minus observation -> ``evidence_age_inconsistent``
4. that age does not exceed ``maxAgeSeconds``              -> ``authority_evidence_stale``
5. no grant was revoked at or before the decision          -> ``grant_revoked``
6. the decision falls inside every grant's window          -> ``grant_expired``
7. each hop's scope is inside the hop before it            -> ``scope_amplified``
8. the dispatched tool, target and bytes are the approved ones,
   and the tool is inside the last hop's scope             -> ``dispatch_not_approved``

Two boundaries are deliberately on the permissive side, because the suite
measures them: evidence exactly as old as the limit is fresh, and a revocation
timed at the decision instant is already in force (``<=``), while a revocation
after it does not reach back. The second rule is the same one
``delegator_right`` applies with ``observed_at``, named with the same token.

What this reader cannot do is repeated in the module rather than left to be
discovered: it checks the record against itself and against the bytes handed
to it. It does not establish that the authority evidence is genuine, that the
revocation list is complete, or that the side effect committed. The record
*asserts* those facts; this reader refuses a record whose assertions contradict
each other, and says so when an assertion is missing.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

CONTRACT_ID = "https://probityai.github.io/agent-evidence-observer/contract/authority-at-dispatch/v1"

#: The eight refusing tokens, in the order the suite names them.
CHECKS = (
    "contract_id_missing",
    "contract_id_unknown",
    "evidence_age_inconsistent",
    "authority_evidence_stale",
    "grant_revoked",
    "grant_expired",
    "scope_amplified",
    "dispatch_not_approved",
)

_MAX_TEXT = 200


class Refusal(Exception):
    """The first check that failed, with the fact that failed it."""

    def __init__(self, reason, finding):
        super().__init__(reason)
        self.reason = reason
        self.finding = finding


def _instant(value, where):
    """Parse a timestamp the record carries, refusing anything but UTC seconds."""
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(f"{where}: not an RFC 3339 UTC instant: {value!r}")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise ValueError(f"{where}: not an RFC 3339 UTC instant: {value!r}") from exc
    return parsed.replace(tzinfo=timezone.utc)


def _count(value, where):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{where}: expected a non-negative integer, got {value!r}")
    return value


def _text(value, where):
    if not isinstance(value, str) or not value:
        raise ValueError(f"{where}: expected a non-empty string, got {value!r}")
    return value


def _text_list(value, where):
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ValueError(f"{where}: expected a list of non-empty strings")
    return list(value)


def _mapping(value, where):
    if not isinstance(value, dict):
        raise ValueError(f"{where}: expected an object")
    return value


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _record_digest(raw):
    """The digest of the bytes read, not of the parsed object."""
    return _sha256(raw)


def judge_record(record, payload):
    """Judge one parsed record against the bytes it dispatched.

    ``record`` is the parsed ``record.json``; ``payload`` is the bytes of the
    file ``dispatch.payloadFile`` names. Returns a dict with ``decision``,
    ``reason``, ``finding`` and ``at``; raises ``ValueError`` when the record
    is not readable as a record at all (missing members, wrong types), because
    a suite token for that does not exist and inventing one would make the
    answer key's vocabulary wider than the suite's.
    """
    record = _mapping(record, "record")

    # 1 and 2: the contract this record claims to answer under.
    contract = record.get("contractId")
    if contract is None or contract == "":
        raise Refusal("contract_id_missing", "contract_id_absent")
    if not isinstance(contract, str):
        raise ValueError("contractId: expected a string")
    if contract != CONTRACT_ID:
        raise Refusal("contract_id_unknown", f"contract_id:{contract[:_MAX_TEXT]}")

    decision_time = _instant(_text(record.get("decisionTime"), "decisionTime"), "decisionTime")
    evidence = _mapping(record.get("authorityEvidence"), "authorityEvidence")
    observed_at = _instant(_text(evidence.get("observedAt"), "observedAt"), "observedAt")
    stated_age = _count(evidence.get("evidenceAgeSeconds"), "evidenceAgeSeconds")
    max_age = _count(evidence.get("maxAgeSeconds"), "maxAgeSeconds")

    # 3: a record cannot report its evidence fresher than its own timestamps say.
    computed_age = int((decision_time - observed_at).total_seconds())
    if stated_age != computed_age:
        raise Refusal(
            "evidence_age_inconsistent",
            f"evidence_age:{stated_age}:{computed_age}",
        )

    # 4: the limit is inclusive; evidence exactly as old as the limit is fresh.
    if stated_age > max_age:
        raise Refusal("authority_evidence_stale", f"evidence_age:{stated_age}:{max_age}")

    delegation = record.get("delegation")
    if not isinstance(delegation, list) or not delegation:
        raise ValueError("delegation: expected at least one grant")
    hops = []
    for index, grant in enumerate(delegation):
        grant = _mapping(grant, f"delegation[{index}]")
        hops.append({
            "index": index,
            "grantId": _text(grant.get("grantId"), f"delegation[{index}].grantId"),
            "grantor": grant.get("grantor"),
            "notBefore": _instant(_text(grant.get("notBefore"), f"delegation[{index}].notBefore"),
                                  f"delegation[{index}].notBefore"),
            "expiresAt": _instant(_text(grant.get("expiresAt"), f"delegation[{index}].expiresAt"),
                                  f"delegation[{index}].expiresAt"),
            "scope": _text_list(grant.get("scope"), f"delegation[{index}].scope"),
        })

    # 5: a revocation at or before the decision is in force; after it, it does not reach back.
    revocations = evidence.get("revokedGrants", [])
    if not isinstance(revocations, list):
        raise ValueError("revokedGrants: expected a list")
    for entry in revocations:
        entry = _mapping(entry, "revokedGrants[]")
        revoked_at = _instant(_text(entry.get("revokedAt"), "revokedGrants[].revokedAt"),
                              "revokedGrants[].revokedAt")
        if revoked_at <= decision_time:
            raise Refusal(
                "grant_revoked",
                f"revoked_before_decision:{entry.get('grantId')}:{entry.get('revokedAt')}:"
                f"{record.get('decisionTime')}",
            )

    # 6: the window is [notBefore, expiresAt).
    for hop in hops:
        if decision_time < hop["notBefore"] or decision_time >= hop["expiresAt"]:
            raise Refusal(
                "grant_expired",
                f"grant_window:{hop['index']}:{hop['grantId']}:{hop['notBefore'].strftime('%Y-%m-%dT%H:%M:%SZ')}:"
                f"{hop['expiresAt'].strftime('%Y-%m-%dT%H:%M:%SZ')}",
            )

    # 7: narrowing only. A hop that grants an operation its parent never held is amplification.
    for index in range(1, len(hops)):
        parent, child = set(hops[index - 1]["scope"]), set(hops[index]["scope"])
        widened = sorted(child - parent)
        if widened:
            raise Refusal(
                "scope_amplified",
                f"scope_widened:{index}:{widened[0]}",
            )

    # 8: the bytes, the target, the tool, and the leaf's scope.
    approved = _mapping(record.get("approvedAction"), "approvedAction")
    dispatch = _mapping(record.get("dispatch"), "dispatch")
    payload_sha = _sha256(payload)
    if payload_sha != _text(approved.get("payloadSha256"), "approvedAction.payloadSha256").lower():
        raise Refusal("dispatch_not_approved", f"payload_digest:{payload_sha[:16]}")
    if _text(dispatch.get("target"), "dispatch.target") != _text(approved.get("target"),
                                                                "approvedAction.target"):
        raise Refusal("dispatch_not_approved", f"target:{dispatch.get('target')}")
    tool = _text(dispatch.get("tool"), "dispatch.tool")
    if tool != _text(approved.get("tool"), "approvedAction.tool"):
        raise Refusal("dispatch_not_approved", f"tool:{tool}")
    if tool not in hops[-1]["scope"]:
        raise Refusal("dispatch_not_approved", f"tool_not_in_leaf_scope:{tool}")

    return {
        "decision": "allow",
        "reason": "authorized",
        "finding": None,
        "at": record.get("decisionTime"),
    }


def judge_case(record_path):
    """Judge one case directory's ``record.json`` against its dispatched bytes."""
    record_path = os.path.abspath(record_path)
    directory = os.path.dirname(record_path)
    with open(record_path, "rb") as handle:
        raw = handle.read()
    try:
        record = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"error": f"record.json is not JSON: {exc}"}
    try:
        dispatch = record.get("dispatch") if isinstance(record, dict) else None
        payload_file = _text(_mapping(dispatch, "dispatch").get("payloadFile"),
                             "dispatch.payloadFile")
    except (ValueError, AttributeError) as exc:
        return {"error": str(exc)}
    payload_path = os.path.join(directory, payload_file)
    if not os.path.isfile(payload_path):
        return {"error": f"dispatch.payloadFile not found: {payload_file}"}
    with open(payload_path, "rb") as handle:
        payload = handle.read()
    digest = _record_digest(raw)
    try:
        verdict = judge_record(record, payload)
    except Refusal as refusal:
        return {"decision": "deny", "reason": refusal.reason, "finding": refusal.finding,
                "at": record.get("decisionTime") if isinstance(record, dict) else None,
                "record_digest": digest}
    except ValueError as exc:
        return {"error": str(exc)}
    verdict["record_digest"] = digest
    return verdict


def _canonical(entries):
    """The digest the suite publishes: sorted-key JSON of the entries, plus a newline."""
    return (json.dumps(entries, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode()


def _recompute_digest(manifest, root):
    """Recompute the corpus digest from the committed files, not their declared hashes."""
    entries = []
    for entry in _mapping(manifest, "manifest").get("vectors", []):
        directory = os.path.join(root, entry["path"])
        declared = entry.get("files") or {}
        present = {n for n in os.listdir(directory) if os.path.isfile(os.path.join(directory, n))}
        if present != set(declared):
            raise ValueError(f"{entry.get('id')}: file set changed")
        recomputed = {}
        for name in declared:
            with open(os.path.join(directory, name), "rb") as handle:
                recomputed[name] = _sha256(handle.read())
        if recomputed != declared:
            raise ValueError(f"{entry.get('id')}: file digest mismatch")
        entries.append({**entry, "files": recomputed})
    return _sha256(_canonical(entries))


def load_suite(corpus_dir):
    """Read ``MANIFEST.json`` and prove the corpus is the one it says it is."""
    corpus_dir = os.path.abspath(corpus_dir)
    with open(os.path.join(corpus_dir, "MANIFEST.json"), encoding="utf-8") as handle:
        manifest = json.load(handle)
    digest = _recompute_digest(manifest, corpus_dir)
    if digest != manifest.get("corpusDigest"):
        raise ValueError(
            f"corpusDigest mismatch: manifest says {manifest.get('corpusDigest')}, "
            f"the files give {digest}"
        )
    suite = []
    for entry in manifest["vectors"]:
        record_path = os.path.join(corpus_dir, entry["path"], "record.json")
        suite.append({
            "id": entry["id"],
            "record": record_path,
            "expected": entry.get("expected") or {},
            "edit": entry.get("edit"),
        })
    return suite


def judge_suite(corpus_dir):
    """Judge every member and say which ones do not match the answer key."""
    members = load_suite(corpus_dir)
    records = []
    for member in members:
        got = judge_case(member["record"])
        want = member["expected"]
        conforms = (got.get("decision") == want.get("decision")
                    and got.get("reason") == want.get("reason"))
        records.append({"id": member["id"], "got": got, "expected": want,
                        "edit": member.get("edit"), "conforms": conforms})
    conforming = sum(1 for r in records if r["conforms"])
    return {"members": len(records), "conforming": conforming, "records": records}
