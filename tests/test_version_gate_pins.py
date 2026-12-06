"""The pin checker has to read YAML, not prose.

Measured 2026-12-07: a comment in `ci.yml` reading

    # The same extra the `test` job uses: without `asn1crypto` ...

was parsed as `uses: without`, and the version gate failed on a file where every
action was correctly pinned to a 40-character SHA. A checker that can be fooled by
a sentence is a checker that will one day sign off on an unpinned action, so the
fix is in the parser and these tests hold it there.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))

import version_gate  # noqa: E402


def _scan(tmp_path, text):
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "demo.yml").write_text(text, encoding="utf-8")
    return version_gate.pin_problems(str(tmp_path), str(wf))


def test_a_comment_that_contains_the_word_uses_is_not_a_pin(tmp_path):
    text = (
        "jobs:\n"
        "  a:\n"
        "    steps:\n"
        "      # this step uses: without any pin problem at all\n"
        "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
    )
    assert _scan(tmp_path, text) == []


def test_an_unpinned_action_is_still_caught(tmp_path):
    text = (
        "jobs:\n"
        "  a:\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
    )
    problems = _scan(tmp_path, text)
    assert problems, "an unpinned action must be named"


def test_a_pinned_action_is_not_a_problem(tmp_path):
    text = (
        "jobs:\n"
        "  a:\n"
        "    steps:\n"
        "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1\n"
    )
    assert _scan(tmp_path, text) == []
