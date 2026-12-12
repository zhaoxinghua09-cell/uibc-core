"""Staying has to need no permission either.

The archive answers "can they leave". This asks the other half of order 22: could
an operator who has no account with us create an agent, give it an owner, record
a lifecycle event, attach evidence, seal it with their own key, verify it, revoke
it, and have the gate refuse it - using nothing but the command line.

The run is ours, and the criterion says so. What is tested here is that the
commands chain from an empty directory and that the revocation is honoured
without the package's own verification being rewritten.
"""

import os

from uibc_core import portability

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_whole_lifecycle_runs_from_the_command_line():
    result = portability.lifecycle_probe(ROOT)
    assert result["problems"] == []
    assert result["no_account"] is True
    assert result["sealed_and_verified"] is True
    assert result["revocation_honoured"] is True
    assert result["package_untouched_by_revocation"] is True
    assert len(result["steps"]) >= 9
    assert all(step["rc"] == 0 for step in result["steps"]
               if step["cmd"] != "gate")


def test_the_gate_is_asked_about_the_revocation_it_was_handed():
    """A revocation sitting next to a package is not a decision; the gate is.

    The step has to appear in the record with a non-zero code - that is the whole
    difference between "we wrote a file" and "the file changed an answer".
    """
    result = portability.lifecycle_probe(ROOT)
    gate = [s for s in result["steps"] if s["cmd"] == "gate"]
    assert gate, "the walk never asked the gate"
    assert gate[-1]["rc"] != 0


def test_the_criterion_appears_in_the_acceptance_matrix():
    acc = portability.acceptance(ROOT, own_lifecycle=portability.lifecycle_probe(ROOT))
    assert "OWN_LIFECYCLE" in acc
    assert acc["OWN_LIFECYCLE"]["state"] in ("MET", "PARTIAL", "NOT_MET")
    assert "stranger" in acc["OWN_LIFECYCLE"]["gap"]


def test_two_runs_produce_the_same_record():
    """The record goes into a report whose --check compares it with a fresh run.

    A temporary directory has a different path every time; recording paths made the
    gate's own --check say STALE in CI while it passed locally, where the fixture
    path happened to be stable. Only the verb and the exit code may be recorded.
    """
    first = portability.lifecycle_probe(ROOT)
    second = portability.lifecycle_probe(ROOT)
    assert first == second
    assert all(set(step) == {"cmd", "rc"} for step in first["steps"])