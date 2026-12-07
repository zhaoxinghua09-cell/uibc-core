"""The gate has to run on the branch, not only on the pull request.

Measured 2026-12-07: two heads in a row (`825c4101`, `d0b41cad`) had **zero** `CI`
runs. `CI` was triggered by `push: [main]` and `pull_request:` only, and a pull
request that conflicts with main gets no `pull_request` run at all - so every push
to the branch produced three unrelated green workflows and no measurement of the
thing the branch is about.

This guard holds the trigger in place. It is deliberately about *existence*, not
about wording: it asks whether some push pattern other than main is enabled, so the
branch list can be edited without breaking it, but deleting the non-main trigger
cannot pass.

What this cannot do: prove that GitHub will actually create a run. That is an
observation on the service, checked by a human (or a script) against the API, not by
a unit test - see the round notes for the reading.
"""
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")

pytestmark = pytest.mark.skipif(
    not os.path.isfile(CI),
    reason=".github/workflows is not shipped in the sdist; this guard runs in a checkout")


def triggers():
    import yaml
    with open(CI, encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    # `on:` is parsed as the boolean True by YAML 1.1 in some loaders; yaml.safe_load
    # gives the string "on" for a mapping key, but handle both rather than assume.
    for key in ("on", True):
        if key in doc:
            return doc[key]
    raise AssertionError("no `on:` key in ci.yml")


def test_main_still_runs():
    on = triggers()
    assert isinstance(on, dict)
    push = on.get("push")
    branches = (push or {}).get("branches") or []
    assert "main" in branches, "main lost its push trigger"


def test_a_non_main_push_pattern_is_enabled():
    on = triggers()
    branches = (on.get("push") or {}).get("branches") or []
    others = [b for b in branches if b != "main"]
    assert others, (
        "no push trigger for any branch but main; a conflicting pull request then gets "
        "no run at all and the branch is never measured")


def test_the_pull_request_trigger_is_not_replaced():
    on = triggers()
    assert "pull_request" in on, "the pull request trigger was dropped instead of supplemented"


def test_the_reason_is_written_down_next_to_the_trigger():
    """A trigger added without its reason gets deleted by the next person tidying up."""
    with open(CI, encoding="utf-8") as f:
        head = "".join(f.readlines()[:20])
    assert "pull_request" in head and ("conflict" in head.lower() or "merg" in head.lower()), (
        "the trigger block no longer says why the extra push pattern exists")


def test_negative_control_main_only_would_fail():
    fake = {"push": {"branches": ["main"]}, "pull_request": None}
    branches = fake.get("push", {}).get("branches") or []
    assert [b for b in branches if b != "main"] == []
