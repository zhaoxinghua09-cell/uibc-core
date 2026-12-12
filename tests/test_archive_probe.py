"""The exit rehearsal has to go where the customer goes.

#900 fixed the archive command; the criterion stayed MET throughout because this
probe called the library. A criterion that answers "can a customer do this"
cannot be proved by calling the internals. The first test pins the route; the
second pins the property that makes the route worth having.
"""

import os

from uibc_core import portability


def test_the_rehearsal_runs_through_the_command():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    result = portability.archive_probe(root)
    assert result["problems"] == []
    assert result["through_the_cli"] is True
    assert result["deterministic"] is True
    assert result["self_describing"] is True
    assert result["verifies_outside_the_repository"] is True
    assert result["tamper_detected"] is True
    assert result["files"] > 0


def test_a_bad_default_is_reported_as_a_problem_not_a_warning():
    """The shape of the message matters: it has to name what the customer saw."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    result = portability.archive_probe(root)
    joined = " ".join(result["problems"])
    # Nothing wrong right now - but if the default ever escapes the package's
    # folder again, the problem string is the one that says so, and it must not
    # be swallowed into a bare False.
    assert joined == "" or "did not land beside the package" in joined