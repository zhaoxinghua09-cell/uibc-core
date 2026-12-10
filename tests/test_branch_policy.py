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


# The six the repository requires as of 2026-12-11 (#864 added the last two).
ALL_FOUR = ["test (3.13)", "second-implementation", "container-check", "sdist-self-check"]
ALL_SIX = ALL_FOUR + ["sign-off", "lint"]
GOOD = {
    "required_status_checks": {"strict": True, "contexts": ALL_SIX},
    "enforce_admins": {"enabled": True},
}


def test_the_live_setting_passes():
    problems = _tool().judge(GOOD)
    assert problems == []


def test_the_four_context_set_is_no_longer_the_policy():
    """The reading that was true on 2026-12-08 must be refused now.

    Measured 2026-12-11: this tool still carried the four-context list after
    #864 added sign-off and lint, so it would have called a branch that lost
    both of them "as expected".
    """
    payload = {"required_status_checks": {"strict": True, "contexts": ALL_FOUR},
               "enforce_admins": {"enabled": True}}
    problems = _tool().judge(payload)
    assert len(problems) == 2, problems
    assert any("sign-off" in p for p in problems), problems
    assert any("lint" in p for p in problems), problems


def test_admins_bypassing_the_checks_is_named():
    """#861 merged with sign-off red because admins were exempt."""
    payload = {"required_status_checks": {"strict": True, "contexts": ALL_SIX},
               "enforce_admins": {"enabled": False}}
    problems = _tool().judge(payload)
    assert len(problems) == 1, problems
    assert "admins are exempt" in problems[0], problems


def test_strict_off_is_named_not_summarised():
    payload = {"required_status_checks": {"strict": False, "contexts": ALL_SIX},
               "enforce_admins": {"enabled": True}}
    problems = _tool().judge(payload)
    assert len(problems) == 1
    assert "up-to-date" in problems[0]
    assert "resealed" in problems[0]


def test_an_advisory_job_is_named_with_the_promise_it_leaks():
    """A check that runs but is not required is advisory, and advisory can go red."""
    payload = {"required_status_checks": {"strict": True,
                                          "contexts": ["test (3.13)", "second-implementation",
                                                       "container-check", "lint"]},
               "enforce_admins": {"enabled": True}}
    problems = _tool().judge(payload)
    assert len(problems) == 2, problems
    assert any("sdist-self-check" in p for p in problems), problems
    assert any("sign-off" in p for p in problems), problems


def test_a_required_context_with_no_named_promise_is_drift():
    """Requiring something nobody can explain blocks merges for no stated reason."""
    payload = {"required_status_checks": {"strict": True, "contexts": ALL_SIX + ["mystery"]},
               "enforce_admins": {"enabled": True}}
    problems = _tool().judge(payload)
    assert len(problems) == 1, problems
    assert "PROMISED_CONTEXTS" in problems[0]


def test_the_checks_object_shape_counts_as_a_context():
    payload = {"required_status_checks": {"strict": True,
                                          "checks": [{"context": c} for c in ALL_SIX]},
               "enforce_admins": {"enabled": True}}
    assert _tool().judge(payload) == []


def test_no_required_checks_at_all_is_its_own_sentence():
    problems = _tool().judge({})
    assert problems == ["main has no required status checks at all"]


def test_both_problems_are_reported_together():
    payload = {"required_status_checks": {"strict": False, "contexts": []},
               "enforce_admins": {"enabled": True}}
    problems = _tool().judge(payload)
    # strict off, plus one per promised context (six, since #864)
    assert len(problems) == 7, problems
