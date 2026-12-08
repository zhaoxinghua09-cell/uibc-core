"""Identity fields must agree across manifest, identity record, and lifecycle."""

from __future__ import annotations

import json
import pathlib

import pytest

from uibc_core import decision_pkg_identity_reconcile as di

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _write(pkg_dir: pathlib.Path, name: str, obj: dict) -> None:
    f = pkg_dir / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(obj), encoding="utf-8")


def _make_pkg(pkg_dir: pathlib.Path, agent: str, version: str) -> None:
    _write(pkg_dir, "manifest.json",
           {"agent_id": agent, "agent_version": version})
    _write(pkg_dir, "identity.json",
           {"agent_id": agent, "version": version})
    _write(pkg_dir, "lifecycle.json",
           {"events": [{"agent_id": agent}]})


@pytest.fixture(scope="module")
def real_verdict_and_checks():
    return di.audit(ROOT)


def test_real_audit_is_ready(real_verdict_and_checks):
    verdict, checks = real_verdict_and_checks
    failed = [c.name for c in checks if c.verdict == "fail"]
    assert verdict == "ready", failed


def test_consistent_synthetic_set_is_ready(tmp_path):
    cases = [{"id": "01", "pkg": "cases/01/pkg"},
             {"id": "02", "pkg": "cases/02/pkg"}]
    for c in cases:
        _make_pkg(tmp_path / c["pkg"], "clean-a", "0.1.0")
    verdict, _ = di.compare(cases, tmp_path)
    assert verdict == "ready"


def test_agent_id_mismatch_is_named(tmp_path):
    cases = [{"id": "01", "pkg": "cases/01/pkg"}]
    pkg_dir = tmp_path / "cases/01/pkg"
    _write(pkg_dir, "manifest.json", {"agent_id": "clean-a", "agent_version": "0.1.0"})
    _write(pkg_dir, "identity.json", {"agent_id": "clean-b", "version": "0.1.0"})
    _write(pkg_dir, "lifecycle.json", {"events": [{"agent_id": "clean-b"}]})
    verdict, checks = di.compare(cases, tmp_path)
    assert verdict == "blocked"
    assert checks[0].verdict == "fail"
    assert "01" in checks[0].reason


def test_lifecycle_agent_mismatch_is_named(tmp_path):
    cases = [{"id": "02", "pkg": "cases/02/pkg"}]
    pkg_dir = tmp_path / "cases/02/pkg"
    _write(pkg_dir, "manifest.json", {"agent_id": "clean-a", "agent_version": "0.1.0"})
    _write(pkg_dir, "identity.json", {"agent_id": "clean-a", "version": "0.1.0"})
    _write(pkg_dir, "lifecycle.json", {"events": [{"agent_id": "stranger"}]})
    verdict, checks = di.compare(cases, tmp_path)
    assert verdict == "blocked"
    assert checks[0].verdict == "fail"
    assert "lifecycle" in checks[0].reason


def test_version_mismatch_is_named(tmp_path):
    cases = [{"id": "03", "pkg": "cases/03/pkg"}]
    pkg_dir = tmp_path / "cases/03/pkg"
    _write(pkg_dir, "manifest.json", {"agent_id": "clean-a", "agent_version": "0.2.0"})
    _write(pkg_dir, "identity.json", {"agent_id": "clean-a", "version": "0.1.0"})
    _write(pkg_dir, "lifecycle.json", {"events": [{"agent_id": "clean-a"}]})
    verdict, checks = di.compare(cases, tmp_path)
    assert verdict == "blocked"
    assert checks[1].verdict == "fail"
    assert "03" in checks[1].reason


def test_summary_reports_real_count():
    parsed = json.loads(di.summary(ROOT))
    assert parsed == {"cases": 7, "verdict": "ready"}
