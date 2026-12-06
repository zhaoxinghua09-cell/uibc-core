"""The CLI exit code and the JSON envelope must agree."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

from uibc_core import cli_exit as cli

ROOT = pathlib.Path(__file__).resolve().parents[1]


def by_name(checks):
    return {c.name: c for c in checks}


@pytest.fixture(scope="module")
def real():
    return cli.run_cli(ROOT)


@pytest.fixture(scope="module")
def verdict_and_checks(real):
    return cli.audit(ROOT, real["env"], real["rc"])


def test_audit_is_ready(verdict_and_checks):
    verdict, checks = verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_all_named_checks_present(verdict_and_checks):
    _, checks = verdict_and_checks
    for name in ("ok:boolean", "ok:matches-rows", "counts:passed-matches",
                 "counts:refused-matches", "exit:agrees-ok"):
        assert name in by_name(checks)


def test_summary_ok_disagrees_with_rows_is_named(real):
    env = copy.deepcopy(real["env"])
    env["rows"][0]["ok"] = False
    verdict, checks = cli.audit(ROOT, env, real["rc"])
    assert verdict == "blocked"
    assert by_name(checks)["ok:matches-rows"].verdict == "fail"


def test_passed_count_mismatch_is_named(real):
    env = copy.deepcopy(real["env"])
    env["passed"] = 0
    verdict, checks = cli.audit(ROOT, env, real["rc"])
    assert verdict == "blocked"
    assert by_name(checks)["counts:passed-matches"].verdict == "fail"


def test_refused_count_mismatch_is_named(real):
    env = copy.deepcopy(real["env"])
    env["refused"] = 0
    verdict, checks = cli.audit(ROOT, env, real["rc"])
    assert verdict == "blocked"
    assert by_name(checks)["counts:refused-matches"].verdict == "fail"


def test_exit_code_disagrees_with_summary_is_named(real):
    env = copy.deepcopy(real["env"])
    verdict, checks = cli.audit(ROOT, env, rc=1)
    assert verdict == "blocked"
    check = by_name(checks)["exit:agrees-ok"]
    assert check.verdict == "fail"
    assert "1" in check.reason


def test_summary_reports_rows(real):
    text = cli.summary(ROOT)
    parsed = json.loads(text)
    assert parsed["rows"] == 58
    assert parsed["refused"] == 52
    assert parsed["rc"] == 0
