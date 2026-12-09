"""The parity metric has to say how wrong it can be, in numbers.

Five contracts, one of them rewritten after it was measured:

1. the snapshot carries a calibration block that matches a fresh re-measure;
2. an empty synthetic repository scores zero - a counter that awards points to
   nothing is not a counter;
3. a repository that only stuffs the keywords into comments scores zero: words
   are not evidence, and the assertion floor is what enforces that;
4. a repository with twelve real rejection assertions does score D1, so the
   floor rejects stuffing without rejecting honesty;
5. the published ceiling is the worst stuffer, and when that ceiling reaches the
   best real competitor the page has to say what that means.

Contract 5 used to read "the ceiling is below the best competitor, and if it is
not, the claim has to be cut down". Measured on 2026-12-09: a tree that writes
every vocabulary behind twenty `assert True` lines scores 5/10, above the best
real repository (4/10). The guard was right and the claim was wrong, so the
guard now enforces the cut-down instead of the number it could no longer
support: the page must carry the sentence that the table is a coverage map and
not a scoreboard, and the ceiling must still be below this repository, whose
points come from runnable artefacts.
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


@pytest.fixture()
def snap(parity):
    return json.load(open(parity.SNAPSHOT, encoding="utf-8"))


def test_snapshot_calibration_matches_a_fresh_measure(parity, snap):
    assert snap["calibration"] == parity.calibrate()


def test_an_empty_tree_scores_zero(parity):
    assert parity.calibrate()["empty"] == 0


def test_keywords_without_assertions_score_zero(parity):
    assert parity.calibrate()["stuffed"] == 0, (
        "a tree that writes the words in comments and asserts nothing must not score; "
        "otherwise the table ranks text, not testing")


def test_real_assertions_do_score(parity):
    assert parity.calibrate()["honest"] >= 1, (
        "the assertion floor must not be so high that an honest small repository scores zero")


def test_the_ceiling_is_published_with_the_claim_it_forces(parity, snap):
    cal = snap["calibration"]
    repos = [r for r in snap["repos"] if "error" not in r]
    best = max(sum(r["dims"].values()) for r in repos)
    ours = sum(snap["ours"]["dims"].values())
    doc = open(parity.DOC, encoding="utf-8").read()
    assert f"**{cal['ceiling']}/10**" in doc, "doc must publish the measured ceiling"
    assert cal["ceiling"] == max(cal["stuffed"], cal["adversarial"]), (
        "a ceiling taken from the easy stuffer is not a ceiling")
    if cal["ceiling"] >= best:
        assert "高于表里任何一家真实仓库" in doc, (
            "the ceiling is at or above the best real competitor (%d >= %d): the page "
            "has to say so, not leave it for the reader to compute" % (cal["ceiling"], best))
        assert "覆盖图，不是排行榜" in doc, (
            "when text alone can outscore every real repository, the table cannot be "
            "published as a ranking; the page must say it is a coverage map")
    assert cal["ceiling"] < ours, (
        "the ceiling must stay below this repository: our points come from runnable "
        "artefacts, a dictionary cannot produce them")


def test_a_tampered_ceiling_is_caught(parity, snap, capsys):
    snap["calibration"]["ceiling"] = 9
    assert parity.check(snap) == 1
    assert "calibration moved" in capsys.readouterr().out
