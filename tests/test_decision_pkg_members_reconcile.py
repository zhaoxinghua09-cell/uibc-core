"""Decision package directories must carry their required members."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import decision_pkg_members_reconcile as dm

ROOT = pathlib.Path(__file__).resolve().parents[1]
REQUIRED = dm.REQUIRED_MEMBERS


def _make_pkg(suite: pathlib.Path, cid: str, pkg: str, members: list[str]):
    pkg_dir = suite / pkg
    for m in members:
        f = pkg_dir / m
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("{}", encoding="utf-8")


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return dm.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready(tmp_path):
    cases = [{"id": "01", "pkg": "cases/01/pkg"},
             {"id": "02", "pkg": "cases/02/pkg"}]
    for c in cases:
        _make_pkg(tmp_path, c["id"], c["pkg"], list(REQUIRED))
    verdict, _ = dm.compare(cases, tmp_path)
    assert verdict == "ready"


def test_missing_member_is_named(tmp_path):
    cases = [{"id": "01", "pkg": "cases/01/pkg"},
             {"id": "02", "pkg": "cases/02/pkg"}]
    _make_pkg(tmp_path, "01", "cases/01/pkg", list(REQUIRED))
    _make_pkg(tmp_path, "02", "cases/02/pkg", ["manifest.json"])
    verdict, checks = dm.compare(cases, tmp_path)
    assert verdict == "blocked"
    assert checks[0].verdict == "fail"
    assert "02" in checks[0].reason


def test_empty_directory_is_named(tmp_path):
    cases = [{"id": "03", "pkg": "cases/03/pkg"}]
    (tmp_path / "cases/03/pkg").mkdir(parents=True)
    verdict, checks = dm.compare(cases, tmp_path)
    assert verdict == "blocked"
    assert checks[0].verdict == "fail"


def test_summary_reports_real_count():
    parsed = json.loads(dm.summary(ROOT))
    assert parsed == {"cases": 7, "verdict": "ready"}
