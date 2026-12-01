"""Lint a verify-report JSONL file against the schema that shape belongs to.

Why a separate linter: the schema is a promise to someone outside this
repository. Testing our own output against a schema we wrote and validating
*their* file with the same rules are different jobs, and the second one is what
makes the promise usable. This tool takes any producer's file - ours, a
competitor's, a stranger's - and says which lines do not hold.

No third-party dependency: the schema subset used here is small enough to check
by hand, and a consumer who cannot install `jsonschema` should still be able to
read the rules.

    python tools/report_lint.py runs.jsonl

Six shapes are in use, and a line is judged only by the rules its own `format`
names. That is deliberate: a linter that accepts anything recognisable is a
linter that promises nothing. The pair of formats added on 2026-11-28 (the
readers for the peer's MCP authorization and revocation-list corpora) follow the
same rule — a valid answer carries no finding, a refusal carries at least one,
and `no statement` is never written as `not revoked`. The sixth shape, a receipt
over an A2A card, adds one rule of its own: `accept` has exactly one reason and
a PASS line cannot carry a refusing one. The eighth shape, a delegation chain,
carries two vocabularies at once — the corpus' coarse token and the reader's own
finding — and pins them to each other: every finding prefix this reader can write
is listed with the one token it belongs to, so the two cannot drift apart.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = os.path.join(HERE, "interop", "verify-report.schema.json")
COSE_SCHEMA = os.path.join(HERE, "interop", "scitt-cose-report.schema.json")
MCP_SCHEMA = os.path.join(HERE, "interop", "mcp-authz-report.schema.json")
REVOKE_SCHEMA = os.path.join(HERE, "interop", "revocation-list-report.schema.json")
KEY_REVOKE_SCHEMA = os.path.join(HERE, "interop", "key-revocation-list-report.schema.json")
RECEIPT_SCHEMA = os.path.join(HERE, "interop", "agent-card-receipt-report.schema.json")
DELTA_SCHEMA = os.path.join(HERE, "interop", "revocation-delta-report.schema.json")
CHAIN_SCHEMA = os.path.join(HERE, "interop", "delegation-chain-report.schema.json")

DELEGATOR_SCHEMA = os.path.join(HERE, "interop", "delegator-right-report.schema.json")
REFUSAL_REASON_SCHEMA = os.path.join(HERE, "interop", "refusal-reason-report.schema.json")

FORMAT = "uibc-verify-report/1"
COSE_FORMAT = "uibc-scitt-cose-report/1"
MCP_FORMAT = "uibc-mcp-authz-report/1"
REVOKE_FORMAT = "uibc-revocation-list-report/1"
KEY_REVOKE_FORMAT = "uibc-key-revocation-list-report/1"
RECEIPT_FORMAT = "uibc-agent-card-receipt-report/1"
DELTA_FORMAT = "uibc-revocation-delta-report/1"
CHAIN_FORMAT = "uibc-delegation-chain-report/1"
DELEGATOR_FORMAT = "uibc-delegator-right-report/1"
REFUSAL_REASON_FORMAT = "uibc-refusal-reason-report/1"
SCHEMAS = {
    FORMAT: SCHEMA,
    COSE_FORMAT: COSE_SCHEMA,
    MCP_FORMAT: MCP_SCHEMA,
    REVOKE_FORMAT: REVOKE_SCHEMA,
    KEY_REVOKE_FORMAT: KEY_REVOKE_SCHEMA,
    RECEIPT_FORMAT: RECEIPT_SCHEMA,
    DELTA_FORMAT: DELTA_SCHEMA,
    CHAIN_FORMAT: CHAIN_SCHEMA,
    DELEGATOR_FORMAT: DELEGATOR_SCHEMA,
    REFUSAL_REASON_FORMAT: REFUSAL_REASON_SCHEMA,
}
COSE_CODE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
RESULTS = {"PASS", "FAIL", "INCONCLUSIVE", "ERROR"}
EXITS = {0, 1, 2, 3}
WHEN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
CHECK_ID = re.compile(r"^S[0-9]+$")
#: The ten refusals the peer's revocation-list suite defines, in its order.
REVOKE_REASONS = (
    "revocation_list_shape",
    "revocation_list_signer_not_a_root",
    "revocation_list_signature_unverified",
    "revocation_list_other_chain",
    "revocation_list_rollback",
    "revocation_list_gap",
    "revocation_list_previous_mismatch",
    "revocation_list_time_reversed",
    "revocation_entry_from_future",
    "revocation_list_drops_entry",
)
#: The nine reasons and five decisions of the key-revocation suite.
KEY_REVOKE_REASONS = (
    "signer_not_trusted",
    "list_signature_invalid",
    "list_older_than_accepted",
    "list_stale",
    "revoked_in_list",
    "revoked_kept_from_earlier_list",
    "revocation_not_yet_effective",
    "key_not_covered",
    "covered_no_entry",
)
KEY_REVOKE_DECISIONS = ("revoked", "not_revoked", "no_statement", "rejected", "stale")
KEY_REVOKE_EXIT = {"revoked": 0, "not_revoked": 1, "no_statement": 2, "rejected": 3, "stale": 4}
KEY_REVOKE_BASIS = ("trusted_by_recomputed_thumbprint", "signature", "freshness",
                    "in_list", "retained", "absent", "shape")
#: The sixteen reasons of the agent-card-receipt suite: one accepting, fifteen refusing.
RECEIPT_REASONS = (
    "receipt_current",
    "statement_malformed",
    "statement_type_wrong",
    "predicate_type_wrong",
    "subject_malformed",
    "predicate_malformed",
    "validity_window_inverted",
    "card_malformed",
    "card_digest_mismatch",
    "receipt_not_yet_valid",
    "receipt_expired",
    "revocation_list_absent",
    "revocation_list_malformed",
    "revocation_list_signature",
    "revocation_list_stale",
    "receipt_revoked",
)
REQUIRED = ("format", "vector", "result", "checks_failed", "verifier_id",
            "verifier_version", "when_utc", "exit")
OPTIONAL = ("error",)


def problems(line):
    """Every reason this object is not a report line, in plain words."""
    if not isinstance(line, dict):
        return ["not a JSON object"]
    out = []
    for k in REQUIRED:
        if k not in line:
            out.append("missing %r" % k)
    for k in sorted(set(line) - set(REQUIRED) - set(OPTIONAL)):
        out.append("unknown key %r" % k)
    if out:
        return out
    if line["format"] != FORMAT:
        out.append("format is %r, expected %r" % (line["format"], FORMAT))
    for k in ("vector", "verifier_id", "verifier_version"):
        if not isinstance(line[k], str) or not line[k]:
            out.append("%s must be a non-empty string" % k)
    if line["result"] not in RESULTS:
        out.append("result %r is not one of %s" % (line["result"], sorted(RESULTS)))
    cf = line["checks_failed"]
    if not isinstance(cf, list) or any(not isinstance(c, str) or not CHECK_ID.match(c) for c in cf):
        out.append("checks_failed must be a list of check ids like S4")
    elif line["result"] == "FAIL" and not cf:
        out.append("a FAIL line with no failing check names nothing")
    elif line["result"] != "FAIL" and cf:
        out.append("result %r must not carry failed checks" % line["result"])
    if not isinstance(line["when_utc"], str) or not WHEN.match(line["when_utc"]):
        out.append("when_utc must be YYYY-MM-DDTHH:MM:SSZ")
    if line["exit"] not in EXITS or isinstance(line["exit"], bool):
        out.append("exit must be one of 0, 1, 2, 3")
    elif line["result"] == "ERROR" and line["exit"] != 3:
        out.append("an ERROR line exits 3, not %r" % line["exit"])
    if line["result"] == "ERROR":
        if "error" not in line:
            out.append("an ERROR line must say why")
    elif "error" in line:
        out.append("only an ERROR line carries 'error'")
    if "error" in line:
        e = line["error"]
        if not isinstance(e, str) or not e or len(e) > 300:
            out.append("error must be a string of 1..300 characters")
    return out


COSE_REQUIRED = ("format", "vector", "verdict", "codes", "notes", "verifier_id",
                 "verifier_version", "when_utc", "exit")
COSE_OPTIONAL = ("conforms_to_expected",)


def cose_problems(line):
    """The second shape: what a verifier decided about one Transparent Statement.

    Kept separate from `problems` rather than generalised into it: the two
    shapes answer different questions, and a validator that accepts either
    without saying which rules it applied is the failure mode this file exists
    to catch. The contract is small enough to state: a valid verdict carries no
    codes, a refusal carries at least one and exits 1.
    """
    if not isinstance(line, dict):
        return ["not a JSON object"]
    out = []
    for k in COSE_REQUIRED:
        if k not in line:
            out.append("missing %r" % k)
    for k in sorted(set(line) - set(COSE_REQUIRED) - set(COSE_OPTIONAL)):
        out.append("unknown key %r" % k)
    if out:
        return out
    if line["format"] != COSE_FORMAT:
        out.append("format is %r, expected %r" % (line["format"], COSE_FORMAT))
    for k in ("vector", "verifier_id", "verifier_version"):
        if not isinstance(line[k], str) or not line[k]:
            out.append("%s must be a non-empty string" % k)
    if line["verdict"] not in ("valid", "invalid"):
        out.append("verdict %r is neither 'valid' nor 'invalid'" % (line["verdict"],))
    codes = line["codes"]
    if not isinstance(codes, list) or any(
            not isinstance(c, str) or not COSE_CODE.match(c) for c in codes):
        out.append("codes must be a list of lower-case hyphenated tokens")
    elif line["verdict"] == "invalid" and not codes:
        out.append("an invalid verdict with no code names no ground for the refusal")
    elif line["verdict"] == "valid" and codes:
        out.append("a valid verdict must not carry refusal codes")
    notes = line["notes"]
    if not isinstance(notes, list) or any(not isinstance(n, str) for n in notes):
        out.append("notes must be a list of strings")
    if "conforms_to_expected" in line:
        v = line["conforms_to_expected"]
        if v is not None and not isinstance(v, bool):
            out.append("conforms_to_expected must be true, false or null")
    if not isinstance(line["when_utc"], str) or not WHEN.match(line["when_utc"]):
        out.append("when_utc must be YYYY-MM-DDTHH:MM:SSZ")
    if line["exit"] not in (0, 1) or isinstance(line["exit"], bool):
        out.append("exit must be 0 (valid) or 1 (refused)")
    elif (line["verdict"] == "valid") != (line["exit"] == 0):
        out.append("exit %r does not match verdict %r" % (line["exit"], line["verdict"]))
    return out


MCP_REQUIRED = ("format", "vector", "result", "verdict", "codes", "verifier_id",
                "verifier_version", "when_utc", "exit")
MCP_OPTIONAL = ("error",)


def _scaffold(line, required, optional, fmt):
    """Shape checks every line of every format owes, or None when they hold."""
    if not isinstance(line, dict):
        return ["not a JSON object"]
    out = []
    for k in required:
        if k not in line:
            out.append("missing %r" % k)
    for k in sorted(set(line) - set(required) - set(optional)):
        out.append("unknown key %r" % k)
    if out:
        return out
    if line["format"] != fmt:
        out.append("format is %r, expected %r" % (line["format"], fmt))
    for k in ("vector", "verifier_id", "verifier_version"):
        if not isinstance(line[k], str) or not line[k]:
            out.append("%s must be a non-empty string" % k)
    if not isinstance(line["when_utc"], str) or not WHEN.match(line["when_utc"]):
        out.append("when_utc must be YYYY-MM-DDTHH:MM:SSZ")
    return out


def _error_block(line, out):
    """The error field's own contract, shared by the four non-legacy shapes."""
    if line["result"] == "ERROR":
        if "error" not in line:
            out.append("an ERROR line must say why")
        return
    if "error" in line:
        out.append("only an ERROR line carries 'error'")


def mcp_problems(line):
    """What a verifier observed about one MCP authorization chain.

    A valid observation carries no code; a refusal carries at least one. Keeping
    that pair tied to the exit code is the point of linting the line at all: a
    refusal that exits 0 would be read as an approval by any harness.
    """
    out = _scaffold(line, MCP_REQUIRED, MCP_OPTIONAL, MCP_FORMAT)
    if out:
        return out
    if line["result"] not in ("PASS", "FAIL", "ERROR"):
        out.append("result %r is not one of PASS, FAIL, ERROR" % (line["result"],))
    codes = line["codes"]
    if not isinstance(codes, list) or any(
            not isinstance(c, str) or not COSE_CODE.match(c) for c in codes):
        out.append("codes must be a list of lower-case hyphenated tokens")
        codes = None
    if line["verdict"] is not None and line["verdict"] not in ("valid", "invalid"):
        out.append("verdict %r is neither 'valid' nor 'invalid'" % (line["verdict"],))
    expected_exit = {"PASS": 0, "FAIL": 1, "ERROR": 3}[line["result"]] \
        if line["result"] in ("PASS", "FAIL", "ERROR") else None
    if expected_exit is not None and line["exit"] != expected_exit:
        out.append("result %r exits %d, not %r" % (line["result"], expected_exit, line["exit"]))
    if line["result"] == "PASS":
        if line["verdict"] != "valid":
            out.append("a PASS line carries verdict 'valid', not %r" % (line["verdict"],))
        if codes:
            out.append("a valid observation must not carry findings")
    elif line["result"] == "FAIL":
        if line["verdict"] != "invalid":
            out.append("a FAIL line carries verdict 'invalid', not %r" % (line["verdict"],))
        if codes is not None and not codes:
            out.append("a refusal with no code names no ground for it")
    elif line["result"] == "ERROR":
        if line["verdict"] is not None:
            out.append("an ERROR line carries verdict null, not %r" % (line["verdict"],))
        if codes:
            out.append("an ERROR line carries no findings")
    _error_block(line, out)
    return out


REVOKE_REQUIRED = ("format", "vector", "result", "verdict", "reason", "index",
                   "verifier_id", "verifier_version", "when_utc", "exit")
REVOKE_OPTIONAL = ("error",)


def revoke_problems(line):
    """What a signed cumulative revocation chain forced, and where it stopped."""
    out = _scaffold(line, REVOKE_REQUIRED, REVOKE_OPTIONAL, REVOKE_FORMAT)
    if out:
        return out
    if line["result"] not in ("PASS", "FAIL", "ERROR"):
        out.append("result %r is not one of PASS, FAIL, ERROR" % (line["result"],))
    if line["verdict"] is not None and line["verdict"] not in ("valid", "invalid"):
        out.append("verdict %r is neither 'valid' nor 'invalid'" % (line["verdict"],))
    reason = line["reason"]
    idx = line["index"]
    if idx is not None and (isinstance(idx, bool) or not isinstance(idx, int) or idx < 0):
        out.append("index must be a non-negative integer or null")
        idx = None
    if line["result"] == "PASS":
        if line["verdict"] != "valid":
            out.append("a PASS line carries verdict 'valid', not %r" % (line["verdict"],))
        if reason is not None:
            out.append("a valid chain carries no reason")
        if idx is not None:
            out.append("a valid chain names no position")
    elif line["result"] == "FAIL":
        if line["verdict"] != "invalid":
            out.append("a FAIL line carries verdict 'invalid', not %r" % (line["verdict"],))
        if reason not in REVOKE_REASONS:
            out.append("reason %r is not one of the ten revocation_list_* tokens" % (reason,))
    elif line["result"] == "ERROR":
        if line["verdict"] is not None or reason is not None or idx is not None:
            out.append("an ERROR line carries null verdict, reason and index")
    expected_exit = {"PASS": 0, "FAIL": 1, "ERROR": 3}.get(line["result"])
    if expected_exit is not None and line["exit"] != expected_exit:
        out.append("result %r exits %d, not %r" % (line["result"], expected_exit, line["exit"]))
    _error_block(line, out)
    return out


KEY_REVOKE_REQUIRED = ("format", "vector", "result", "decision", "reason", "basis",
                       "verifier_id", "verifier_version", "when_utc", "exit")
KEY_REVOKE_OPTIONAL = ("error",)


def key_revoke_problems(line):
    """Whether this key is revoked at this time, and the rule that said so.

    The suite's whole point is that three different answers all count as
    reached — revoked, not revoked, and no statement — and that `rejected` and
    `stale` are refusals. A line that files no_statement under FAIL, or that
    lets a refusal exit 0, would hand the reader the exact confusion the reader
    exists to prevent.
    """
    out = _scaffold(line, KEY_REVOKE_REQUIRED, KEY_REVOKE_OPTIONAL, KEY_REVOKE_FORMAT)
    if out:
        return out
    if line["result"] not in ("PASS", "FAIL", "ERROR"):
        out.append("result %r is not one of PASS, FAIL, ERROR" % (line["result"],))
    dec = line["decision"]
    reason = line["reason"]
    basis = line["basis"]
    if dec is not None and dec not in KEY_REVOKE_DECISIONS:
        out.append("decision %r is not one of %s" % (dec, list(KEY_REVOKE_DECISIONS)))
        dec = None
    if reason is not None and reason not in KEY_REVOKE_REASONS:
        out.append("reason %r is not one of the nine suite tokens" % (reason,))
    rule = None
    if basis is not None:
        if not isinstance(basis, dict):
            out.append("basis must be an object like {\"rule\": ...}")
        else:
            rule = basis.get("rule")
            if rule not in KEY_REVOKE_BASIS:
                out.append("basis rule %r is not one of %s" % (rule, list(KEY_REVOKE_BASIS)))
    if line["result"] == "ERROR":
        if dec is not None or reason is not None or basis is not None:
            out.append("an ERROR line carries null decision, reason and basis")
        if line["exit"] != 3:
            out.append("an ERROR line exits 3, not %r" % (line["exit"],))
    elif dec is not None:
        if line["result"] == "PASS" and dec in ("rejected", "stale"):
            out.append("decision %r is a refusal and cannot be filed as PASS" % (dec,))
        if line["result"] == "FAIL" and dec in ("revoked", "not_revoked", "no_statement"):
            out.append("decision %r is an answer that was reached and cannot be filed "
                       "as FAIL" % (dec,))
        if line["exit"] != KEY_REVOKE_EXIT[dec]:
            out.append("decision %r exits %d, not %r"
                       % (dec, KEY_REVOKE_EXIT[dec], line["exit"]))
    if line["result"] != "ERROR" and basis is None:
        out.append("a reached decision must name the rule that produced it")
    if line["result"] == "FAIL" and reason is None:
        out.append("a refusal with no reason names no ground for it")
    _error_block(line, out)
    return out


RECEIPT_REQUIRED = ("format", "vector", "result", "decision", "reason", "subject_digest",
                    "verifier_id", "verifier_version", "when_utc", "exit")
RECEIPT_OPTIONAL = ("error",)
DIGEST64 = re.compile(r"^[0-9a-f]{64}$")


def receipt_problems(line):
    """What a verifier decided about one receipt over an A2A card.

    Two things are worth pinning here, because both are easy to get subtly
    wrong and neither shows in the exit code alone: `accept` has exactly one
    reason and every other decision has a refusing one, so a PASS line cannot
    smuggle a `revocation_list_absent` past a reader; and the digest the line
    prints is the one the verifier computed, so a third party can recompute it
    from the card and check the arithmetic rather than the assertion.
    """
    out = _scaffold(line, RECEIPT_REQUIRED, RECEIPT_OPTIONAL, RECEIPT_FORMAT)
    if out:
        return out
    if line["result"] not in ("PASS", "FAIL", "ERROR"):
        out.append("result %r is not one of PASS, FAIL, ERROR" % (line["result"],))
    dec, reason, digest = line["decision"], line["reason"], line["subject_digest"]
    if dec not in ("accept", "reject", None):
        out.append("decision %r is neither 'accept' nor 'reject'" % (dec,))
        dec = None
    if reason is not None and reason not in RECEIPT_REASONS:
        out.append("reason %r is not one of the sixteen suite tokens" % (reason,))
    if digest is not None and (not isinstance(digest, str) or not DIGEST64.match(digest)):
        out.append("subject_digest must be 64 lowercase hex characters or null")
    if line["result"] == "PASS":
        if dec != "accept" or reason != "receipt_current":
            out.append("a PASS line carries accept/receipt_current, not %r/%r"
                       % (dec, reason))
        if digest is None:
            out.append("a PASS line must carry the digest it computed")
    elif line["result"] == "FAIL":
        if dec != "reject":
            out.append("a FAIL line carries decision 'reject', not %r" % (dec,))
        if reason is None or reason == "receipt_current":
            out.append("a refusal must name a refusing reason, not %r" % (reason,))
    elif line["result"] == "ERROR":
        if dec is not None or reason is not None or digest is not None:
            out.append("an ERROR line carries null decision, reason and subject_digest")
        if line["exit"] != 3:
            out.append("an ERROR line exits 3, not %r" % (line["exit"],))
    expected_exit = {"PASS": 0, "FAIL": 1}.get(line["result"])
    if expected_exit is not None and line["exit"] != expected_exit:
        out.append("result %r exits %d, not %r" % (line["result"], expected_exit, line["exit"]))
    _error_block(line, out)
    return out


DELTA_REQUIRED = ("format", "vector", "result", "decision", "reason", "index", "head", "seq",
                  "verifier_id", "verifier_version", "when_utc", "exit")
DELTA_OPTIONAL = ("error",)
DELTA_REASONS = (
    "revocation_list_shape",
    "revocation_list_signer_not_a_root",
    "revocation_list_signature_unverified",
    "revocation_list_other_chain",
    "revocation_list_rollback",
    "revocation_list_gap",
    "revocation_list_previous_mismatch",
    "revocation_list_time_reversed",
    "revocation_entry_from_future",
    "revocation_entry_repeated",
)
LIST_HEAD = re.compile(r"^sha256:[0-9a-f]{64}$")


def delta_problems(line):
    """What a verifier holding a delta-form chain says it holds.

    Three things are pinned: an acceptance names the head a reader would pin
    next and the sequence it reached (a "the chain holds" with no head cannot
    be carried forward); a refusal names neither, because a head for a list that
    was never installed is the mistake the refusal exists to prevent; and the
    ten tokens are the whole vocabulary, so a refusal invented outside them
    would pass an exit-code check while saying nothing a reader can act on.
    """
    out = _scaffold(line, DELTA_REQUIRED, DELTA_OPTIONAL, DELTA_FORMAT)
    if out:
        return out
    if line["result"] not in ("PASS", "FAIL", "ERROR"):
        out.append("result %r is not one of PASS, FAIL, ERROR" % (line["result"],))
    dec, reason, idx = line["decision"], line["reason"], line["index"]
    head, seq = line["head"], line["seq"]
    if dec not in ("accept", "reject", None):
        out.append("decision %r is neither 'accept' nor 'reject'" % (dec,))
        dec = None
    if reason is not None and reason != "in_force" and reason not in DELTA_REASONS:
        out.append("reason %r is not 'in_force' or one of the ten suite tokens" % (reason,))
    if idx is not None and (isinstance(idx, bool) or not isinstance(idx, int) or idx < 0):
        out.append("index must be a non-negative integer or null")
        idx = None
    if head is not None and (not isinstance(head, str) or not LIST_HEAD.match(head)):
        out.append("head must be 'sha256:' plus 64 lowercase hex, or null")
    if seq is not None and (isinstance(seq, bool) or not isinstance(seq, int) or seq < 1):
        out.append("seq must be a positive integer or null")
    if line["result"] == "PASS":
        if dec != "accept" or reason != "in_force":
            out.append("a PASS line carries accept/in_force, not %r/%r" % (dec, reason))
        if idx is not None:
            out.append("an accepted chain names no position")
        if head is None or seq is None:
            out.append("a PASS line must carry the head and seq it holds")
    elif line["result"] == "FAIL":
        if dec != "reject":
            out.append("a FAIL line carries decision 'reject', not %r" % (dec,))
        if reason not in DELTA_REASONS:
            out.append("a refusal must name one of the ten suite tokens, not %r" % (reason,))
        if idx is None:
            out.append("a refusal must name the position it stopped on")
        if head is not None or seq is not None:
            out.append("a refusal installs nothing, so it carries null head and seq")
    elif line["result"] == "ERROR":
        if dec is not None or reason is not None or idx is not None or head is not None or seq is not None:
            out.append("an ERROR line carries null decision, reason, index, head and seq")
        if line["exit"] != 3:
            out.append("an ERROR line exits 3, not %r" % (line["exit"],))
    expected_exit = {"PASS": 0, "FAIL": 1}.get(line["result"])
    if expected_exit is not None and line["exit"] != expected_exit:
        out.append("result %r exits %d, not %r" % (line["result"], expected_exit, line["exit"]))
    _error_block(line, out)
    return out


CHAIN_REQUIRED = ("format", "vector", "result", "decision", "reason", "finding", "refused_at",
                  "digests", "at", "verifier_id", "verifier_version", "when_utc", "exit")
CHAIN_OPTIONAL = ("error",)
CHAIN_REASON_ACCEPT = "chain_valid"
CHAIN_REASONS = (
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

#: Every finding this reader can write, against the one coarse token it belongs to. The two
#: vocabularies are in the same line, and a line where they disagree says two different things
#: about one chain; this table is what stops that from shipping. A finding may carry detail
#: after its prefix (`argument_widened:3:search.region:ap`), but the prefix decides the token.
CHAIN_FINDING_REASONS = {
    # the record could not be read as this contract
    "record_not_an_object": "malformed_record",
    "record_member": "malformed_record",
    "chain_empty_or_not_a_list": "malformed_record",
    "at": "malformed_record",
    "receiver_not_text": "malformed_record",
    "revoked_not_a_text_list": "malformed_record",
    "rootKeyIds_not_a_text_list": "malformed_record",
    "grant_members": "malformed_record",
    "body_not_an_object": "malformed_record",
    "body_member": "malformed_record",
    "grantId_not_text": "malformed_record",
    "issuerKey_not_text": "malformed_record",
    "holderKey_not_text": "malformed_record",
    "tools_not_an_object": "malformed_record",
    "context_not_an_object": "malformed_record",
    "maxDepth_not_a_count": "malformed_record",
    "budget_shape": "malformed_record",
    "budget_uses_not_a_count": "malformed_record",
    "budget_spend_shape": "malformed_record",
    "notBefore": "malformed_record",
    "expiresAt": "malformed_record",
    "tool_member": "malformed_record",
    "tool_args_not_an_object": "malformed_record",
    "arg_constraint": "malformed_record",
    "context_constraint": "malformed_record",
    # a grant's own signature
    "not_base64_text": "signature_invalid",
    "not_base64": "signature_invalid",
    "not_canonical_base64": "signature_invalid",
    "issuer_key_not_ed25519": "signature_invalid",
    "signature_does_not_verify": "signature_invalid",
    # authority, linkage, time, depth
    "root_not_pinned": "issuer_not_authorised",
    "issuer_not_parent_holder": "issuer_not_authorised",
    "root_names_a_parent": "parent_mismatch",
    "parent_not_parent_digest": "parent_mismatch",
    "outside_window": "grant_not_in_window",
    "depth_not_falling": "depth_exceeded",
    # the narrowing axes
    "tool_added": "widens_tools",
    "argument_added": "widens_arguments",
    "argument_dropped": "widens_arguments",
    "argument_widened": "widens_arguments",
    "audience_added": "widens_audience",
    "audience_dropped": "widens_audience",
    "audience_widened": "widens_audience",
    "expiry_extended": "widens_expiry",
    "budget_dropped": "widens_budget",
    "budget_uses": "widens_budget",
    "budget_spend": "widens_budget",
    # revocation and the receiver
    "revoked": "ancestor_revoked",
    "receiver_not_in_leaf_audience": "receiver_outside_audience",
    # the contract id, where the finding is the token itself
    "contract_id_missing": "contract_id_missing",
    "contract_id_not_this_contract": "contract_id_unknown",
    "chain_valid": CHAIN_REASON_ACCEPT,
}


def chain_problems(line):
    """What a reader of a delegation chain says about one case.

    Four things are pinned: a PASS line carries `allow`/`chain_valid` and null
    `refused_at`, with one digest per grant so an outsider can recompute every
    parent link; a FAIL line's honest refusal is one of the corpus' fifteen
    tokens, and its `finding` belongs to that token in the table above; `digests`
    holds the prefix the reader actually reached — a denial may stop short, and
    `refused_at` cannot sit further along than the digests printed, so a line
    cannot claim to have refused at grant three while showing one digest; and the
    exit code follows the suite (0/1/3), so a denial never exits 0.
    """
    out = _scaffold(line, CHAIN_REQUIRED, CHAIN_OPTIONAL, CHAIN_FORMAT)
    if out:
        return out
    if line["result"] not in ("PASS", "FAIL", "ERROR"):
        out.append("result %r is not one of PASS, FAIL, ERROR" % (line["result"],))
    dec, reason, finding = line["decision"], line["reason"], line["finding"]
    at, refused_at, digests = line["at"], line["refused_at"], line["digests"]
    if dec not in ("allow", "deny", None):
        out.append("decision %r is neither 'allow' nor 'deny'" % (dec,))
        dec = None
    if reason is not None and reason != CHAIN_REASON_ACCEPT and reason not in CHAIN_REASONS:
        out.append("reason %r is not 'chain_valid' or one of the fifteen suite tokens" % (reason,))
    if finding is not None:
        prefix = finding.split(":", 1)[0] if isinstance(finding, str) and finding else None
        if prefix is None:
            out.append("finding must be a non-empty string")
        elif prefix not in CHAIN_FINDING_REASONS:
            out.append("finding %r names no prefix this reader writes" % (prefix,))
        elif reason is not None and CHAIN_FINDING_REASONS[prefix] != reason:
            out.append("finding %r belongs to %r, not to reason %r"
                       % (prefix, CHAIN_FINDING_REASONS[prefix], reason))
    if refused_at is not None and (isinstance(refused_at, bool) or not isinstance(refused_at, int)
                                   or refused_at < 0):
        out.append("refused_at must be a non-negative integer or null")
        refused_at = None
    if digests is not None:
        if not isinstance(digests, list):
            out.append("digests must be a list of 64-hex strings or null")
        else:
            for entry in digests:
                if not isinstance(entry, str) or not DIGEST64.match(entry):
                    out.append("a digests entry %r is not 64 lowercase hex" % (entry,))
                    break
    if at is not None and not isinstance(at, str):
        out.append("at must be the instant as given, or null")
    if line["result"] == "PASS":
        if dec != "allow" or reason != CHAIN_REASON_ACCEPT or finding != CHAIN_REASON_ACCEPT:
            out.append("a PASS line carries allow/chain_valid/chain_valid, not %r/%r/%r"
                       % (dec, reason, finding))
        if refused_at is not None:
            out.append("an accepted chain refuses at no grant")
        if not isinstance(digests, list) or not digests:
            out.append("a PASS line must carry the digests it recomputed")
        elif digests and (not isinstance(at, str) or not at):
            out.append("a PASS line must carry the instant it judged at")
    elif line["result"] == "FAIL":
        if dec != "deny":
            out.append("a FAIL line carries decision 'deny', not %r" % (dec,))
        if reason not in CHAIN_REASONS:
            out.append("a denial must name one of the fifteen suite tokens, not %r" % (reason,))
        if isinstance(digests, list) and len(digests) and refused_at is not None:
            if refused_at > len(digests):
                out.append("refused_at %r is past the digests this line carries" % (refused_at,))
    elif line["result"] == "ERROR":
        if (dec is not None or reason is not None or finding is not None
                or refused_at is not None or digests is not None or at is not None):
            out.append("an ERROR line carries null decision, reason, finding, refused_at, "
                       "digests and at")
        if line["exit"] != 3:
            out.append("an ERROR line exits 3, not %r" % (line["exit"],))
    expected_exit = {"PASS": 0, "FAIL": 1}.get(line["result"])
    if expected_exit is not None and line["exit"] != expected_exit:
        out.append("result %r exits %d, not %r" % (line["result"], expected_exit, line["exit"]))
    _error_block(line, out)
    return out


DELEGATOR_REQUIRED = ("format", "vector", "result", "decision", "reason", "finding",
                      "record_digest", "at", "propagation_limit_seconds",
                      "verifier_id", "verifier_version", "when_utc", "exit")
DELEGATOR_OPTIONAL = ("error",)
DELEGATOR_ACCEPT = ("entitled", "within_propagation_limit")
DELEGATOR_REASONS = (
    "contract_id_missing",
    "contract_id_unknown",
    "malformed_record",
    "delegate_exceeds_delegator",
    "delegator_not_entitled",
    "delegation_right_removed",
    "ancestor_scope_removed",
)

#: Every finding this reader can write, against the one coarse token it belongs to. Two
#: vocabularies in one line means a line where they disagree says two things about one
#: delegation; this table is what stops that from shipping. A finding may carry detail after
#: its prefix (`no_entitlement:1:agent:planner`), and only the prefix decides the token.
DELEGATOR_FINDING_REASONS = {
    # the record could not be read as this contract
    "record_not_an_object": "malformed_record",
    "record_member": "malformed_record",
    "propagation_limit_not_a_count": "malformed_record",
    "decision_time_not_an_instant": "malformed_record",
    "request_not_an_object": "malformed_record",
    "operation_not_text": "malformed_record",
    "chain_empty_or_not_a_list": "malformed_record",
    "rights_not_a_list": "malformed_record",
    "roots_not_a_text_list": "malformed_record",
    "hop_not_an_object": "malformed_record",
    "hop_member": "malformed_record",
    "hop_instant": "malformed_record",
    "scope_not_a_text_list": "malformed_record",
    "narrowings_not_a_list": "malformed_record",
    "narrowing_not_an_object": "malformed_record",
    "narrowing_member": "malformed_record",
    "narrowing_operation_not_text": "malformed_record",
    "narrowing_effective_at": "malformed_record",
    "right_not_an_object": "malformed_record",
    "right_member": "malformed_record",
    "right_from": "malformed_record",
    "right_until": "malformed_record",
    "malformed_record": "malformed_record",
    # the delegation itself
    "request_not_in_leaf_scope": "delegate_exceeds_delegator",
    "child_scope_not_inside_parent": "delegate_exceeds_delegator",
    "no_entitlement": "delegator_not_entitled",
    "entitlement_ended": "delegation_right_removed",
    "scope_removed": "ancestor_scope_removed",
    # the contract id, where the finding is the token itself
    "contract_id_missing": "contract_id_missing",
    "contract_id_not_this_contract": "contract_id_unknown",
}


def delegator_problems(line):
    """What a reader of a delegator-right record says about one case.

    Four things are pinned: a PASS line carries `allow` with one of the two allowing reasons,
    a null finding, the digest of the bytes it judged and the propagation limit it answered
    under, because 300 seconds and 300 hours turn one record into two verdicts; a FAIL line's
    refusal is one of the seven suite tokens and its `finding` belongs to that token in the
    table above; an ERROR line is the only line that may carry `error`, and it carries null
    everything else; and the exit code follows the suite (0/1/3), so a denial never exits 0.
    """
    out = _scaffold(line, DELEGATOR_REQUIRED, DELEGATOR_OPTIONAL, DELEGATOR_FORMAT)
    if out:
        return out
    if line["result"] not in ("PASS", "FAIL", "ERROR"):
        out.append("result %r is not one of PASS, FAIL, ERROR" % (line["result"],))
    dec, reason, finding = line["decision"], line["reason"], line["finding"]
    digest, at, limit = line["record_digest"], line["at"], line["propagation_limit_seconds"]
    if dec not in ("allow", "deny", None):
        out.append("decision %r is neither 'allow' nor 'deny'" % (dec,))
        dec = None
    if reason is not None and reason not in DELEGATOR_ACCEPT + DELEGATOR_REASONS:
        out.append("reason %r is neither an allowing nor a refusing suite token" % (reason,))
    if finding is not None:
        prefix = finding.split(":", 1)[0] if isinstance(finding, str) and finding else None
        if prefix is None:
            out.append("finding must be a non-empty string")
        elif prefix not in DELEGATOR_FINDING_REASONS:
            out.append("finding %r names no prefix this reader writes" % (prefix,))
        elif reason is not None and DELEGATOR_FINDING_REASONS[prefix] != reason:
            out.append("finding %r belongs to %r, not to reason %r"
                       % (prefix, DELEGATOR_FINDING_REASONS[prefix], reason))
    if digest is not None and not (isinstance(digest, str) and DIGEST64.match(digest)):
        out.append("record_digest must be 64 lowercase hex characters or null")
    if at is not None and (not isinstance(at, str) or not at):
        out.append("at must be the instant as given, or null")
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int)):
        out.append("propagation_limit_seconds must be an integer or null, echoed from the record")
        limit = None
    if line["result"] == "PASS":
        if dec != "allow" or reason not in DELEGATOR_ACCEPT:
            out.append("a PASS line carries allow with an allowing reason, not %r/%r"
                       % (dec, reason))
        if finding is not None:
            out.append("an allowance has no finding, only a reason")
        if digest is None or at is None or limit is None:
            out.append("a PASS line must carry the digest, the instant and the limit it judged")
        elif limit < 0:
            out.append("an allowance cannot have been decided under a negative limit")
    elif line["result"] == "FAIL":
        if dec != "deny":
            out.append("a FAIL line carries decision 'deny', not %r" % (dec,))
        if reason not in DELEGATOR_REASONS:
            out.append("a denial must name one of the seven suite tokens, not %r" % (reason,))
        if digest is None:
            out.append("a denial judged a file and must print its digest")
        if at is None:
            out.append("a denial judged a record and must print its instant")
    elif line["result"] == "ERROR":
        if (dec is not None or reason is not None or finding is not None
                or digest is not None or at is not None or limit is not None):
            out.append("an ERROR line carries null decision, reason, finding, record_digest, "
                       "at and propagation_limit_seconds")
        if line["exit"] != 3:
            out.append("an ERROR line exits 3, not %r" % (line["exit"],))
    expected_exit = {"PASS": 0, "FAIL": 1}.get(line["result"])
    if expected_exit is not None and line["exit"] != expected_exit:
        out.append("result %r exits %d, not %r" % (line["result"], expected_exit, line["exit"]))
    _error_block(line, out)
    return out


REFUSAL_REQUIRED = ("format", "vector", "result", "decision", "reason", "finding",
                    "retained", "record_digest", "verifier_id", "verifier_version",
                    "when_utc", "exit")
REFUSAL_OPTIONAL = ("error",)
REFUSAL_CHECKS = (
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
REFUSAL_OPEN = ("boundary_undeclared", "declaration_contradicts_use")
REFUSAL_REASONS = REFUSAL_CHECKS + REFUSAL_OPEN + ("response_follows_source",
                                                   "malformed_record")
#: The one code the draft licenses as a pass.
REFUSAL_PASS = "response_follows_source"
#: What each result must carry: the decision, the exit code, and the reasons allowed.
REFUSAL_RESULT_FOR = {"PASS": ("conformant", 0), "FAIL": ("nonconformant", 1),
                      "OPEN": ("ambiguous", 2)}

#: Every finding prefix this reader can write, against the one reason it belongs to. The
#: vocabulary here is the draft's and the finding is ours; a line where the two disagree
#: would say two things about one answer, and this table is what stops that from shipping.
REFUSAL_FINDING_REASONS = {
    "response_follows_source": "response_follows_source",
    "contract_id_missing": "contract_id_missing",
    "contract_id_unknown": "contract_id_unknown",
    "reason_member_absent": "reason_member_absent",
    "reason_outside_closed_set": "reason_outside_closed_set",
    "answer_outside_both_boundary_readings": "answer_outside_both_boundary_readings",
    "refusal_without_condition": "refusal_without_condition",
    "condition_ignored": "condition_ignored",
    "later_value_emitted": "later_value_emitted",
    "observation_backfilled": "observation_backfilled",
    "evidence_renewed_by_diagnostic_read": "evidence_renewed_by_diagnostic_read",
    "boundary_undeclared": "boundary_undeclared",
    "declaration_contradicts_use": "declaration_contradicts_use",
    "record_not_an_object": "malformed_record",
    "record_member": "malformed_record",
    "facts_not_an_object": "malformed_record",
    "fact_member": "malformed_record",
    "fact_not_a_boolean": "malformed_record",
    "fact_not_a_text": "malformed_record",
    "fact_not_a_count": "malformed_record",
    "lease_not_an_object": "malformed_record",
    "lease_member": "malformed_record",
    "lease_member_absent": "malformed_record",
    "lease_not_a_boolean": "malformed_record",
    "lease_boundary_not_a_convention": "malformed_record",
    "relied_not_an_object": "malformed_record",
    "relied_member": "malformed_record",
    "relied_member_absent": "malformed_record",
    "relied_not_a_boolean": "malformed_record",
    "relied_instant": "malformed_record",
    "diagnostic_read_not_an_object": "malformed_record",
    "diagnostic_member": "malformed_record",
    "diagnostic_not_a_boolean": "malformed_record",
    "diagnostic_instant": "malformed_record",
    "response_not_an_object": "malformed_record",
    "response_member": "malformed_record",
    "grant_ref_not_an_object": "malformed_record",
    "grant_ref_member": "malformed_record",
    "grant_ref_instant": "malformed_record",
    "grant_ref_not_a_text": "malformed_record",
    "malformed_record": "malformed_record",
}


def _refusal_retained_problems(retained):
    """The emitted/owed pair: three ways to say "no code", and all three are different."""
    if not isinstance(retained, dict):
        return ["retained must be an object carrying the emitted and licensed codes"]
    out = []
    if sorted(retained) != ["emitted", "owed"]:
        out.append("retained carries exactly 'emitted' and 'owed', not %r" % (sorted(retained),))
        return out
    for key in ("emitted", "owed"):
        if not isinstance(retained[key], str) or not retained[key]:
            out.append("retained[%r] must be a non-empty string" % key)
    if isinstance(retained.get("emitted"), str) and retained["emitted"] not in (
            "null", "absent", "evidence_binding_mismatch", "evidence_expired",
            "authority_not_determined", "authority_revoked", "operation_not_permitted",
            "granted", "authority_suspended"):
        out.append("retained['emitted'] is %r, which is neither a code, nor null, nor absent, "
                   "nor a value outside the set that a refusal is reported for"
                   % (retained["emitted"],))
    return out


def refusal_problems(line):
    """What a reader of a refusal-reason record says about one answer.

    Four things are pinned. The decision must be the one the result names, and `OPEN` must
    stay `ambiguous` — a line that folded an open question into a pass or a refusal would
    make a decision the draft does not make. A pass carries `response_follows_source`, a
    refusal one of the ten checks or our `malformed_record`, and an open case one of the two
    open questions, with the finding's prefix belonging to that same token. Every line that
    reached a verdict carries the digest of the bytes and the emitted/owed pair, because a
    consumer reading only `later_value_emitted` cannot tell which two codes were in play.
    And the exit code follows the draft: 0, 1 or 2 by result, never 0 for a refusal, and 3
    only on an error line.
    """
    out = _scaffold(line, REFUSAL_REQUIRED, REFUSAL_OPTIONAL, REFUSAL_REASON_FORMAT)
    if out or line["result"] == "ERROR":
        if not out:
            for key in ("decision", "reason", "finding", "retained", "record_digest"):
                if line[key] is not None:
                    out.append("an ERROR line carries null %s" % key)
            if line["exit"] != 3:
                out.append("an ERROR line exits 3, not %r" % (line["exit"],))
        _error_block(line, out)
        return out
    if line["result"] not in REFUSAL_RESULT_FOR:
        out.append("result %r is not one of PASS, FAIL, OPEN, ERROR" % (line["result"],))
        return out
    decision, code = REFUSAL_RESULT_FOR[line["result"]]
    if line["decision"] != decision:
        out.append("result %r carries decision %r, not %r"
                   % (line["result"], line["decision"], decision))
    if line["exit"] != code:
        out.append("result %r exits %d, not %r" % (line["result"], code, line["exit"]))
    reason = line["reason"]
    if line["result"] == "PASS":
        if reason != REFUSAL_PASS:
            out.append("a PASS line carries reason %r, not %r" % (reason, REFUSAL_PASS))
    elif line["result"] == "FAIL":
        if reason not in REFUSAL_CHECKS + ("malformed_record",):
            out.append("a refusal names one of the ten draft checks or malformed_record, "
                       "not %r" % (reason,))
    else:
        if reason not in REFUSAL_OPEN:
            out.append("an open case names one of %r, not %r" % (list(REFUSAL_OPEN), reason))
    finding = line["finding"]
    if not isinstance(finding, str) or not finding:
        out.append("finding must be a non-empty string")
    else:
        prefix = finding.split(":", 1)[0]
        if prefix not in REFUSAL_FINDING_REASONS:
            out.append("finding %r names no prefix this reader writes" % (prefix,))
        elif REFUSAL_FINDING_REASONS[prefix] != reason:
            out.append("finding %r belongs to %r, not to reason %r"
                       % (prefix, REFUSAL_FINDING_REASONS[prefix], reason))
    out += _refusal_retained_problems(line["retained"])
    if not (isinstance(line["record_digest"], str) and DIGEST64.match(line["record_digest"])):
        out.append("record_digest must be 64 lowercase hex characters")
    _error_block(line, out)
    return out


def problems_any(line):
    """Validate one line against the shape its `format` field names."""
    if isinstance(line, dict):
        fmt = line.get("format")
        if fmt == COSE_FORMAT:
            return cose_problems(line)
        if fmt == MCP_FORMAT:
            return mcp_problems(line)
        if fmt == REVOKE_FORMAT:
            return revoke_problems(line)
        if fmt == KEY_REVOKE_FORMAT:
            return key_revoke_problems(line)
        if fmt == RECEIPT_FORMAT:
            return receipt_problems(line)
        if fmt == DELTA_FORMAT:
            return delta_problems(line)
        if fmt == CHAIN_FORMAT:
            return chain_problems(line)
        if fmt == DELEGATOR_FORMAT:
            return delegator_problems(line)
        if fmt == REFUSAL_REASON_FORMAT:
            return refusal_problems(line)
    return problems(line)


def lint(path):
    bad, total = [], 0
    with open(path, encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            if not raw.strip():
                continue
            total += 1
            try:
                line = json.loads(raw)
            except ValueError as exc:
                bad.append((n, ["not JSON: %s" % exc]))
                continue
            why = problems_any(line)
            if why:
                bad.append((n, why))
    return total, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report")
    ap.add_argument("--schema", default=SCHEMA, help="informational: the rules checked here")
    args = ap.parse_args(argv)
    if not os.path.exists(args.report):
        print("FAIL no such file: %s" % args.report)
        return 3
    total, bad = lint(args.report)
    for n, why in bad[:20]:
        print("line %d: %s" % (n, "; ".join(why)))
    if len(bad) > 20:
        print("... and %d more" % (len(bad) - 20))
    if not total:
        print("FAIL the file holds no report line")
        return 1
    if bad:
        print("\nREPORT LINT FAIL (%d of %d line(s))" % (len(bad), total))
        return 1
    print("REPORT LINT OK: %d line(s), schemas %s"
          % (total, ", ".join(os.path.basename(p) for p in SCHEMAS.values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
