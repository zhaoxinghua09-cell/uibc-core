"""The boundary vectors, run as a test so CI cannot skip them.

One assertion per case: either the expected state, or a named refusal. A case
that was supposed to be refused but produced a verdict fails, which is the
point of carrying the negative controls.
"""
import json
from pathlib import Path

import pytest

from uibc_core.authority_age import (
    commit_recheck,
    commit_recheck_from_history,
    decision_record,
)

CASES = json.loads((Path(__file__).resolve().parent.parent / "vectors"
                    / "authority-age-boundary" / "cases.json").read_text(encoding="utf-8"))


def run(case):
    if case.get("kind") == "history":
        return commit_recheck_from_history(case["histories"], case["commit_at"], case["bounds"])
    if case.get("kind") == "commit":
        return commit_recheck(case["answers"], case["commit_at"], case["bounds"])
    return decision_record(case["validation_at"], case["decision_at"],
                           case["answers"], case["bounds"])


@pytest.mark.parametrize("case", CASES["cases"], ids=[c["id"] for c in CASES["cases"]])
def test_boundary_case(case):
    want_err = case.get("expect_error")
    if want_err:
        with pytest.raises(ValueError) as exc:
            run(case)
        assert want_err in str(exc.value), (case["id"], str(exc.value))
        return
    result = run(case)
    assert result["state"] == case["expect_state"], (case["id"], case["why"], result)
    if case.get("expect_outcome"):
        assert result["outcome"] == case["expect_outcome"], (case["id"], result["outcome"])
    if case.get("expect_reason"):
        assert case["expect_reason"] in result["reason_codes"], (case["id"], result["reason_codes"])
