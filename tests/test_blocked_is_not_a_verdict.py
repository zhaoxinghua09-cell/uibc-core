"""A column that could not be read must say why, and must not be called red.

Measured 2026-12-08: Python 3.13 on a host without `cryptography` produced

  BUNDLE BLOCKED: ... could not be checked here (missing library)
  LOOP FAIL (closed=False)
  MATRIX FAIL (could not judge on 3.13 (a step said it could not read the bytes here), ...)

Three sentences, three different levels of information, and one of them was wrong in kind:
`loop` folded a blocked run into `closed=False`, so an interpreter that could not read a
signature was printed as a loop that failed. `bundle` explicitly refuses to make that
accusation ("a missing library is not a verdict") and `loop` is the same question, so it
answers the same way now.

These checks hold the two halves of that: blocked is not red, and blocked is not silent.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import trust_matrix  # noqa: E402


def test_a_blocked_run_keeps_its_reason_text():
    """`run_one` must pass the step's own sentence through, not replace it with a category."""
    env = {"version": "3.13", "ran": True, "ok": False, "blocked": True,
           "reasons": [{"step": "bundle",
                        "line": "BUNDLE BLOCKED: missing library: cryptography is not installed"}]}
    page = trust_matrix.render_md({
        "environments": [env], "verdict": "could not judge on 3.13 (bundle ...)",
        "what_this_is": "x", "limit": "y", "ci_matrix": {"observed": False, "why": "z"},
        "ran_count": 1, "all_green": False, "blocked_on": ["3.13"],
    })
    assert "Why a column is not green" in page
    assert "cryptography is not installed" in page
    assert "`bundle`" in page, "the step that was blind is not named"


def test_a_blocked_column_is_not_rendered_as_red():
    env = {"version": "3.13", "ran": True, "ok": False, "blocked": True,
           "steps": [{"step": "bundle", "ok": False}],
           "reasons": [{"step": "bundle", "line": "BUNDLE BLOCKED: x"}]}
    page = trust_matrix.render_md({
        "environments": [env], "verdict": "could not judge on 3.13 (bundle ...)",
        "what_this_is": "x", "limit": "y", "ci_matrix": {"observed": False, "why": "z"},
        "ran_count": 1, "all_green": False, "blocked_on": ["3.13"],
    })
    assert "| blocked |" in page
    assert "RED" not in page.split("|")[0], "a blocked column said RED somewhere"


def test_the_two_entry_points_agree_on_the_same_grid():
    """`--all` and `--check` used to answer FAIL and BLOCKED for one state.

    The check is on the code path rather than on this host's interpreters: a doc that is
    blocked and not red must come back as exit 3 from `_rc`, and the same doc must not
    produce exit 1.
    """
    blocked_doc = {
        "all_green": False, "ran_count": 3, "blocked_on": ["3.13"],
        "environments": [{"version": "3.10", "ran": True, "ok": True},
                         {"version": "3.13", "ran": True, "ok": False, "blocked": True}],
    }
    assert trust_matrix._rc(blocked_doc) == 3
    red_doc = {
        "all_green": False, "ran_count": 3, "blocked_on": [],
        "environments": [{"version": "3.10", "ran": True, "ok": False}],
    }
    assert trust_matrix._rc(red_doc) == 1


def test_the_committed_grid_names_its_blind_column():
    """If the shipped page has a blocked version, the reason has to be on the page."""
    path = os.path.join(ROOT, "docs", "trust-matrix.json")
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    blind = [e for e in doc["environments"] if e.get("ran") and e.get("blocked")]
    if not blind:
        return  # every interpreter on the host that wrote it could read; nothing to hold
    for env in blind:
        assert env.get("reasons"), "version %s is blocked with no reason recorded" % env["version"]
        for reason in env["reasons"]:
            assert reason.get("line"), "reason for version %s is empty" % env["version"]
