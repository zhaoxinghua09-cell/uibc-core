"""The branch-policy judge, without a network.

A gate that can only be checked by looking at the GitHub settings page is a
gate nobody checks. These cases pin the judge: it must refuse an off
up-to-date requirement, refuse a missing required context, and accept the
payload the repository actually serves - including the newer `checks[]` shape
where contexts arrive as objects rather than strings.
"""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool():
    spec = importlib.util.spec_from_file_location(
        "check_branch_policy", os.path.join(ROOT, "tools", "check_branch_policy.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GOOD = {
    "required_status_checks": {
        "strict": True,
        "contexts": ["test (3.13)", "second-implementation"],
    },
    "enforce_admins": {"enabled": False},
}


def test_the_live_setting_passes():
    problems = _tool().judge(GOOD)
    assert problems == []


def test_strict_off_is_named_not_summarised():
    payload = {"required_status_checks": {"strict": False,
                                          "contexts": ["test (3.13)", "second-implementation"]}}
    problems = _tool().judge(payload)
    assert len(problems) == 1
    assert "up-to-date" in problems[0]
    assert "resealed" in problems[0]


def test_a_missing_context_is_named():
    payload = {"required_status_checks": {"strict": True, "contexts": ["test (3.13)"]}}
    problems = _tool().judge(payload)
    assert problems and "second-implementation" in problems[0]


def test_the_checks_object_shape_counts_as_a_context():
    payload = {"required_status_checks": {"strict": True, "checks": [
        {"context": "test (3.13)"}, {"context": "second-implementation"}]}}
    assert _tool().judge(payload) == []


def test_no_required_checks_at_all_is_its_own_sentence():
    problems = _tool().judge({})
    assert problems == ["main has no required status checks at all"]


def test_both_problems_are_reported_together():
    payload = {"required_status_checks": {"strict": False, "contexts": []}}
    problems = _tool().judge(payload)
    assert len(problems) == 3          # strict off, plus one per missing context
