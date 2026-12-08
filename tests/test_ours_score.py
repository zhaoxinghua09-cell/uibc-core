"""This repository's own row has to be produced, not declared.

Five contracts:

1. the row in the snapshot equals what score_ours() computes right now;
2. remove a probe and that dimension drops - the row is falsifiable;
3. remove the gate and D4 drops, because there is no single exit code to read;
4. a row typed into the snapshot that disagrees with the artefacts is caught
   by --check and named;
5. the generated document says where the row comes from.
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


def test_the_row_equals_what_the_artefacts_produce(parity, snap):
    computed = parity.score_ours()
    stored = {k: snap["ours"]["dims"][k] for k in computed}
    assert computed == stored
    assert sum(computed.values()) == 10


def test_removing_a_probe_drops_that_dimension(parity, monkeypatch):
    monkeypatch.setitem(parity.PROBES, "D2", os.path.join("tools", "does-not-exist.py"))
    dims = parity.score_ours()
    assert dims["D2"] == 0, "a dimension must fall when its probe is gone"
    assert dims["D1"] == 2 and dims["D4"] == 2


def test_removing_the_gate_drops_the_cross_layer_dimension(parity, monkeypatch):
    monkeypatch.setattr(parity, "GATE", os.path.join(parity.HERE, "tools", "no-gate.py"))
    dims = parity.score_ours()
    assert dims["D4"] == 0
    assert dims["D1"] == 0 and dims["D2"] == 0 and dims["D3"] == 0, (
        "the three evidence dimensions are gate-read too: without the gate nothing "
        "shows the sweeps are systematic")


def test_a_typed_in_row_is_caught(parity, snap, capsys):
    snap["ours"]["dims"]["D5"] = 1
    assert parity.check(snap) == 1
    out = capsys.readouterr().out
    assert "not what its artefacts produce" in out


def test_a_stale_count_is_caught(parity, snap, capsys):
    """The numbers next to the scores are readings too: 2031 code files was true
    of commit fb727c69, not of this tree (2495). A snapshot still carrying the old
    count must be named, not published."""
    if parity._tracked() is None or parity._git_head() in ("", "unknown"):
        pytest.skip("no .git here: the count gate can only recompute in a clone")
    snap["ours"]["code_files"] = snap["ours"]["code_files"] + 100
    assert parity.check(snap) == 1
    out = capsys.readouterr().out
    assert "counts are stale" in out and "code_files" in out

def test_the_document_says_the_row_is_computed(parity):
    doc = open(parity.DOC, encoding="utf-8").read()
    assert "computed" in doc or "同一套证据" in doc


def test_the_row_does_not_count_its_own_publication(parity):
    """A reading taken over its own published copy eats the last reading.

    The snapshot quotes the counters it was computed from, so counting it again
    changed the row from 14 to 13 property-based hits on one tree, six commits
    apart, with nothing in between but a re-render. The four files that publish
    the table are therefore outside the set the row is measured over -- and the
    exclusion has to actually bite, or it is decoration.
    """
    tracked = parity._tracked()
    if tracked is None:
        pytest.skip("no .git here: the measured set needs a clone")
    assert parity.SELF_OUTPUTS <= tracked
    assert not (parity.measured_paths() & parity.SELF_OUTPUTS)
    with_publication = parity.survey_tree(parity.HERE, tracked)
    without = parity.survey_tree(parity.HERE, parity.measured_paths(), parity.SELF_OUTPUTS)
    excluded = {p for p in (tracked & parity.SELF_OUTPUTS) if p.lower().endswith(parity.CODELIKE)}
    assert without["code_files"] == with_publication["code_files"] - len(excluded), (
        f"{len(excluded)} counted files publish or re-publish measurements; all of "
        f"them have to be outside the set the row is measured over")
    assert len(excluded) >= 2, "the table itself (.md and .json) is the minimum"
    assert without["nontest_hits"] != with_publication["nontest_hits"], (
        "excluding the publication changed nothing: the row would still be "
        "computed over its own last reading"
    )
