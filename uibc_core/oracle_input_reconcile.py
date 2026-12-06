"""Reconcile oracle out-of-band inputs carried by expected records.

S9 (pinned head) and S19 (freshness state) are decided by input a package cannot
carry inside itself. The corpus ships those outside inputs in `expected.json`:
`expect_head` for the S9 rollback-pin case and `state` for the S19 stale-state
case. Existing replay tests pass whatever those fields contain, but they do not
check that the outside input is attached to the right check, that the digest
has the stored shape, or that the remembered state subject matches the package
identity.

This module checks:

* `expect_head` appears only on the S9 case, and the S9 case carries it;
* every `expect_head` value is a `sha256:` 64-character lowercase hex digest;
* `state` appears only on the S19 case, and the S19 case carries it;
* every state record has a `subjects` map with a head digest and an integer
  non-negative sequence;
* the remembered state subject matches the package identity's `agent_id`.

It does not verify that the pinned head or remembered state actually makes the
package fail S9/S19; that remains the replay verifier's responsibility.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.oracle_expected_reconcile import EXPECTED, ORACLE_CASES
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

_HEX = set("0123456789abcdef")


def _load(root: pathlib.Path) -> tuple[list[dict], dict[str, dict]]:
    root = pathlib.Path(root)
    expected = json.loads((root / EXPECTED).read_text(encoding="utf-8"))["cases"]
    identities: dict[str, dict] = {}
    for entry in expected:
        cid = str(entry.get("case", ""))
        ident_path = root / ORACLE_CASES / cid / "identity.json"
        if ident_path.is_file():
            identities[cid] = json.loads(ident_path.read_text(encoding="utf-8"))
    return expected, identities


def _digest_ok(value: object) -> bool:
    if not isinstance(value, str) or not value.startswith("sha256:"):
        return False
    digest = value.split(":", 1)[1]
    return len(digest) == 64 and all(c in _HEX for c in digest)


def audit(root: pathlib.Path, expected: list[dict] | None = None,
          identities: dict[str, dict] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None or identities is None:
            expected, identities = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    head_cases = [str(x.get("case", "")) for x in expected if "expect_head" in x]
    state_cases = [str(x.get("case", "")) for x in expected if "state" in x]
    s9_cases = [str(x.get("case", "")) for x in expected if x.get("expected_first_fail") == "S9"]
    s19_cases = [str(x.get("case", "")) for x in expected if x.get("expected_first_fail") == "S19"]

    head_misplaced = sorted(set(head_cases) - set(s9_cases))
    state_misplaced = sorted(set(state_cases) - set(s19_cases))
    s9_missing_head = sorted(set(s9_cases) - set(head_cases))
    s19_missing_state = sorted(set(s19_cases) - set(state_cases))

    bad_head: list[str] = []
    for x in expected:
        if "expect_head" in x and not _digest_ok(x.get("expect_head")):
            bad_head.append(str(x.get("case", "")))

    bad_state: list[str] = []
    subject_mismatch: list[str] = []
    for x in expected:
        state = x.get("state")
        cid = str(x.get("case", ""))
        if state is None:
            continue
        if not isinstance(state, dict) or not isinstance(state.get("subjects"), dict):
            bad_state.append("%s (subjects map missing)" % cid)
            continue
        subjects = state["subjects"]
        identity = identities.get(cid) or {}
        agent_id = str(identity.get("agent_id", ""))
        if agent_id and set(subjects) != {agent_id}:
            subject_mismatch.append("%s (state %s, identity %s)" % (cid, sorted(subjects), agent_id))
        row = subjects.get(agent_id) if agent_id else next(iter(subjects.values()), None)
        if not isinstance(row, dict) or not _digest_ok(row.get("head")):
            bad_state.append("%s (head digest missing)" % cid)
            continue
        sequence = row.get("sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0:
            bad_state.append("%s (sequence %r)" % (cid, sequence))

    checks = [
        Check("s9:expect-head-present", PASS if not head_misplaced and not s9_missing_head else FAIL,
              "expect_head is attached only to the S9 case%s" % (
                  ("; misplaced: " + ", ".join(head_misplaced) if head_misplaced else "") +
                  ("; S9 missing: " + ", ".join(s9_missing_head) if s9_missing_head else ""))),
        Check("expect-head:digest-shape", PASS if not bad_head else FAIL,
              "expect_head values are sha256 digests%s" % (
                  "; " + ", ".join(bad_head) if bad_head else "")),
        Check("s19:state-present", PASS if not state_misplaced and not s19_missing_state else FAIL,
              "state is attached only to the S19 case%s" % (
                  ("; misplaced: " + ", ".join(state_misplaced) if state_misplaced else "") +
                  ("; S19 missing: " + ", ".join(s19_missing_state) if s19_missing_state else ""))),
        Check("state:shape", PASS if not bad_state else FAIL,
              "state records carry subjects, head digest, and sequence%s" % (
                  "; " + "; ".join(bad_state) if bad_state else "")),
        Check("state:subject-joins-package", PASS if not subject_mismatch else FAIL,
              "state subject matches package agent_id%s" % (
                  "; " + "; ".join(subject_mismatch) if subject_mismatch else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected, identities = _load(root)
    verdict, _ = audit(root, expected, identities)
    return json.dumps({"cases": len(expected), "expect_head": sum("expect_head" in x for x in expected),
                       "state": sum("state" in x for x in expected), "verdict": verdict},
                      sort_keys=True)
