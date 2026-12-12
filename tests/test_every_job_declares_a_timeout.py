"""Every job says how long it may run, or this file fails by name.

Round 96 counted 39 jobs with no `timeout-minutes`; a job without one can hold a
runner until the platform's six-hour ceiling, and a run that never ends produces
no reading at all - the same failure round 97 fixed one level down. Round 98 gave
every job a bound. The values are generous (60 for the test and build jobs), on
purpose: this is a ceiling that catches a hang, not a target that rushes a suite.
"""
import glob
import os

import pytest

yaml = pytest.importorskip("yaml")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))

if not WORKFLOWS:
    pytest.skip("sdist does not ship .github/workflows", allow_module_level=True)


def jobs():
    for path in WORKFLOWS:
        doc = yaml.safe_load(open(path, encoding="utf-8")) or {}
        for name, body in (doc.get("jobs") or {}).items():
            yield os.path.basename(path), name, body or {}


def test_no_job_is_left_without_a_ceiling():
    missing = [(f, j) for f, j, b in jobs() if "uses" not in b and "timeout-minutes" not in b]
    assert not missing, "jobs with no timeout-minutes: %s" % missing


def test_the_ceilings_are_a_bound_and_not_a_target():
    for f, j, b in jobs():
        if "timeout-minutes" not in b:
            continue
        v = b["timeout-minutes"]
        assert isinstance(v, int), (f, j, v)
        assert 5 <= v <= 120, (f, j, v)


def test_the_reusable_call_is_exempt_and_named():
    """`lgd-ci.yml` calls a workflow; its budget is the callee's, so it is exempt on purpose."""
    exempt = [(f, j) for f, j, b in jobs() if "uses" in b]
    assert exempt == [("lgd-ci.yml", "ci")], exempt
