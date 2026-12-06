"""Oracle outside inputs must attach to the right checks and stay shaped."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import oracle_input_reconcile as oir

ROOT = pathlib.Path(__file__).resolve().parents[1]
HEAD_A = "sha256:" + "a" * 64
HEAD_B = "sha256:" + "b" * 64


def by_name(checks):
    return {c.name: c for c in checks}


def _state(head=HEAD_B, sequence=5, subject="oracle"):
    return {"subjects": {subject: {"head": head, "sequence": sequence}}}


def _sources() -> tuple[list[dict], dict[str, dict]]:
    expected = [
        {"case": "s9-case", "expected_verdict": "FAIL", "expected_first_fail": "S9",
         "expect_head": HEAD_A},
        {"case": "s19-case", "expected_verdict": "FAIL", "expected_first_fail": "S19",
         "state": _state()},
    ]
    identities = {"s9-case": {"agent_id": "oracle"}, "s19-case": {"agent_id": "oracle"}}
    return expected, identities


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return oir.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_sources_are_ready():
    verdict, _ = oir.audit(ROOT, *_sources())
    assert verdict == "ready"


def test_head_misplaced_and_missing_are_named():
    expected, identities = _sources()
    expected[0]["expected_first_fail"] = "S1"
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert verdict == "blocked"
    assert by_name(checks)["s9:expect-head-present"].verdict == "fail"

    expected, identities = _sources()
    del expected[0]["expect_head"]
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert by_name(checks)["s9:expect-head-present"].verdict == "fail"


def test_bad_head_digest_is_named():
    expected, identities = _sources()
    expected[0]["expect_head"] = "sha256:" + "zz"
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert verdict == "blocked"
    assert by_name(checks)["expect-head:digest-shape"].verdict == "fail"


def test_state_misplaced_and_missing_are_named():
    expected, identities = _sources()
    expected[1]["expected_first_fail"] = "S2"
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert verdict == "blocked"
    assert by_name(checks)["s19:state-present"].verdict == "fail"

    expected, identities = _sources()
    del expected[1]["state"]
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert by_name(checks)["s19:state-present"].verdict == "fail"


def test_bad_state_shape_is_named():
    expected, identities = _sources()
    expected[1]["state"] = {"subjects": {"oracle": {"head": HEAD_B}}}
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert verdict == "blocked"
    assert by_name(checks)["state:shape"].verdict == "fail"

    expected, identities = _sources()
    expected[1]["state"] = {"subjects": {"oracle": {"head": "not-a-digest", "sequence": 3}}}
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert by_name(checks)["state:shape"].verdict == "fail"


def test_state_subject_mismatch_is_named():
    expected, identities = _sources()
    expected[1]["state"] = _state(subject="other-agent")
    verdict, checks = oir.audit(ROOT, expected, identities)
    assert verdict == "blocked"
    assert by_name(checks)["state:subject-joins-package"].verdict == "fail"


def test_summary_reports_real_counts():
    parsed = json.loads(oir.summary(ROOT))
    assert parsed == {"cases": 30, "expect_head": 1, "state": 1, "verdict": "ready"}
