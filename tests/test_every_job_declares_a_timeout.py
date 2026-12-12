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


def test_no_workflow_lists_the_same_key_twice():
    """GitHub refuses a workflow with a duplicate key; PyYAML silently keeps the last.

    Round 98 found this the hard way: the insert put `timeout-minutes: 60` above a
    job that already had `timeout-minutes: 10`. `yaml.safe_load` read the file
    happily (keeping 10), the three tests above passed, and four workflows -
    ci.yml, one-click.yml, publish-mcp.yml, repro-build.yml - came back as runs
    with zero jobs, i.e. rejected before anything ran. `yaml.compose` sees the
    duplicate, so the check is structural rather than a regex.
    """
    def walk(node, where):
        if isinstance(node, yaml.MappingNode):
            keys = [k.value for k, _ in node.value]
            dup = sorted({k for k in keys if keys.count(k) > 1})
            assert not dup, "%s: duplicate key(s) %s" % (where, dup)
            for k, v in node.value:
                walk(v, "%s.%s" % (where, k.value))
        elif isinstance(node, yaml.SequenceNode):
            for n in node.value:
                walk(n, where)

    for path in WORKFLOWS:
        walk(yaml.compose(open(path, encoding="utf-8")), os.path.basename(path))


def test_the_reusable_call_is_exempt_and_named():
    """`lgd-ci.yml` calls a workflow; its budget is the callee's, so it is exempt on purpose."""
    exempt = [(f, j) for f, j, b in jobs() if "uses" in b]
    assert exempt == [("lgd-ci.yml", "ci")], exempt
