"""Stability and green are two claims; `--stable` may only make the one it pays for.

Measured 2026-12-08 on this host: `tools/rebuild.py --stable` printed

  REBUILD STABLE: two consecutive checks green

with the pass lines directly above it reading `blocked: matrix (could not judge here)`
(Python 3.13, no `cryptography`). Both passes agreed, so the stability half was true.
The grid was not green, and "green" is the word a reader quotes and a report repeats.

`stable_line` now takes the blocked steps and says so. These checks hold both halves:
no blocked step means the flat green sentence, and any blocked step replaces it rather
than being appended as a footnote.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import rebuild  # noqa: E402


def test_no_blocked_step_still_says_green():
    assert rebuild.stable_line([]) == "REBUILD STABLE: two consecutive checks green"
    assert rebuild.stable_line(None) == "REBUILD STABLE: two consecutive checks green"


def test_one_blocked_step_removes_the_word_green():
    line = rebuild.stable_line(["matrix"])
    assert "REBUILD STABLE" in line, "the stability half is still true and still said"
    assert "agree" in line
    assert "green" in line, "the sentence has to name the word it is refusing"
    assert "this run is not green" in line, line
    assert "stability is not a verdict" in line


def test_the_blocked_steps_are_named():
    line = rebuild.stable_line(["matrix", "loop"])
    assert "matrix, loop" in line
    assert "2 step(s)" in line


def test_a_blanket_green_is_not_printed_when_a_step_was_blind():
    """The failure this file exists for: the flat sentence next to a blocked pass line."""
    assert rebuild.stable_line(["matrix"]) != "REBUILD STABLE: two consecutive checks green"
