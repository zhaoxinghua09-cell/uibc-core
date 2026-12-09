"""The false-positive ceiling has to be the worst stuffer, not the easy one.

The calibration block used to record one stuffer: keywords in comments with no
assertion, which the assertion floor blocks at 0/10. That was true and useless --
it said "a keyword writer cannot score" while the page printed 0/10 as the
ceiling of what a keyword writer can reach. A repository that writes twenty
`assert True  # invalid did rejected` lines clears the floor and, measured,
reaches 5/10: above every real repository in the table (best 4/10).

Four contracts:

1. the adversarial tree scores strictly above the easy one, so a ceiling built
   from the easy tree is demonstrably wrong;
2. the recorded ceiling is the maximum of the stuffers, never the minimum;
3. the page prints the adversarial number, not just the easy one;
4. even the worst stuffer cannot reach this repository's score: our points come
   from runnable artefacts, a dictionary cannot produce ten of them.
"""

import importlib.util
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        "competitor_gate_parity", os.path.join(ROOT, "tools", "competitor_gate_parity.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def parity():
    return _load()


def test_the_adversarial_stuffer_outscores_the_easy_one(parity):
    cal = parity.calibrate()
    assert cal["stuffed"] == 0, "the assertion floor must still block comments with no assertion"
    assert cal["adversarial"] > cal["stuffed"], (
        "if twenty fake assertions did not move the score, the floor would be "
        "measured against the wrong adversary")
    assert cal["adversarial"] >= 3, (
        "measured 5/10: a tree that writes every vocabulary behind fake assertions "
        "earns points in every dimension")


def test_the_ceiling_is_the_worst_case(parity):
    cal = parity.calibrate()
    assert cal["ceiling"] == max(cal["stuffed"], cal["adversarial"])
    assert cal["ceiling"] >= cal["adversarial"]


def test_the_page_prints_the_adversarial_number(parity):
    cal = parity.calibrate()
    doc = open(parity.DOC, encoding="utf-8").read()
    assert "堆词+假断言仓" in doc, "the page has to name the adversary it measured"
    assert "**%d/10**" % cal["adversarial"] in doc, (
        "the page must print the adversarial score (%d), not only the easy one" % cal["adversarial"])
    assert "高于表里任何一家真实仓库" in doc, (
        "a ceiling above the best real repo has to be said out loud, not left for "
        "the reader to compute")


def test_a_stuffer_still_cannot_reach_this_repository(parity):
    cal = parity.calibrate()
    ours = sum(parity.score_ours().values())
    assert cal["ceiling"] < ours, (
        "the ceiling is what makes our 10/10 different from a dictionary: every point "
        "of ours comes from a runnable artefact")


def test_the_snapshot_records_the_adversarial_reading(parity):
    snap = json.load(open(parity.SNAPSHOT, encoding="utf-8"))
    cal = snap.get("calibration") or {}
    assert "adversarial" in cal, "the snapshot must carry the reading it was built from"
    assert cal["ceiling"] == max(cal["stuffed"], cal["adversarial"])
