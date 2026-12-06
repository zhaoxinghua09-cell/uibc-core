"""The answer must survive the machine around it: hash seed, console encoding, timezone."""

from __future__ import annotations

import pathlib
import tempfile

from uibc_core.ambient import MATRIX, _took_effect, audit, compare, summary

ROOT = pathlib.Path(__file__).resolve().parents[1]
_CACHE = {}


def _audit():
    if "run" not in _CACHE:
        _CACHE["run"] = audit(ROOT)
    return _CACHE["run"]


def _effect():
    if "effect" not in _CACHE:
        _CACHE["effect"] = _took_effect(ROOT)
    return _CACHE["effect"]


def test_a_real_corpus_survives_every_ambient_variant():
    verdict, checks = _audit()
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict == "fail"]
    assert [c.name for c in checks] == [
        "env:applied", "answers:same-set", "answers:stable-hash-seed",
        "answers:stable-encoding", "answers:stable-tz",
        "control:seed-sensitive-runner-caught", "control:env-not-applied-caught"]


def test_the_child_really_receives_the_settings():
    effect = _effect()
    assert effect["seed"] is True, "the hash seed was not passed through to the child"
    assert effect["io"] is True, "the io encoding was not passed through to the child"


def test_the_timezone_axis_says_unknown_where_localtime_ignores_tz():
    _, checks = _audit()
    tz = next(c for c in checks if c.name == "answers:stable-tz")
    effect = _effect()
    if effect["tz"]:
        assert tz.verdict == "pass"
    else:
        assert tz.verdict == "unknown", "an inert TZ axis must not be reported as a pass"


def test_the_matrix_is_seven_variants_over_three_axes():
    assert len(MATRIX) == 7
    assert sorted({a for a, _ in MATRIX}) == ["encoding", "hash-seed", "tz"]


def test_summary_states_the_matrix_it_ran():
    got = summary(ROOT).replace('"tz_effective": true', '"tz_effective": false')
    assert got == ('{"axes": 3, "cases": 58, "tz_effective": false, "variants": 7, '
                   '"verdicts": ["FAIL", "INCONCLUSIVE", "PASS"]}')


def test_a_moved_verdict_is_named():
    base = {"01": ("FAIL", ("S1",)), "02": ("PASS", ())}
    other = {"01": ("PASS", ("S1",)), "02": ("PASS", ())}
    held, why = compare(base, other, "verdicts")
    assert held is False
    assert "01" in why


def test_a_case_that_disappears_is_not_silently_ignored():
    base = {"01": ("FAIL", ()), "02": ("PASS", ())}
    held, why = compare(base, {"01": ("FAIL", ())}, "verdicts")
    assert held is False
    assert "02" in why


def test_a_tree_without_the_runner_is_unknown_not_ready():
    verdict, checks = audit(pathlib.Path(tempfile.mkdtemp()))
    assert verdict == "blocked"
    assert checks[0].name == "runner:present"
    assert checks[0].verdict == "unknown"
