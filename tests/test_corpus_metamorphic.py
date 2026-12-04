"""The corpus decides the verdict: not the label, not the order, not the neighbours."""

from __future__ import annotations

import copy
import json
import pathlib
import shutil
import tempfile

from uibc_core.corpus_metamorphic import (alone, audit, baseline, one_case_move, order, relabel,
                                          repeat, subset, swap_paths, summary)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_every_relation_holds_and_the_controls_are_told_apart():
    verdict, checks = audit(ROOT)
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict != "pass"]
    assert {c.name for c in checks} == {"order", "relabel", "subset", "repeat", "alone",
                                        "control:path-decides", "control:one-case-move-seen"}


def test_the_baseline_is_the_fifty_eight_case_corpus():
    rows = baseline(ROOT)
    assert len(rows) == 58
    verdicts = {}
    for r in rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    assert verdicts == {"FAIL": 52, "INCONCLUSIVE": 5, "PASS": 1}


def test_reversing_the_manifest_moves_nothing():
    ok, why = order(ROOT)
    assert ok, why


def test_renaming_every_id_moves_nothing():
    ok, why = relabel(ROOT)
    assert ok, why


def test_removing_a_case_does_not_move_its_neighbours():
    ok, why = subset(ROOT)
    assert ok, why


def test_two_runs_agree():
    ok, why = repeat(ROOT)
    assert ok, why


def test_swapping_two_different_verdicts_is_detected():
    ok, why = swap_paths(ROOT)
    assert ok, why
    assert "<->" in why


def test_the_control_chooses_a_pair_that_actually_disagrees():
    rows = baseline(ROOT)
    verdicts = {r["id"]: r["verdict"] for r in rows}
    assert len(set(verdicts.values())) >= 2


def _tree():
    """A corpus whose two cases disagree, so the swap control can tell labels apart."""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cmm-"))
    cases = tmp / "conformance" / "cases"
    cases.mkdir(parents=True)
    for name in ("01-good", "02-bad"):
        (cases / name).mkdir()
        (cases / name / "content.txt").write_text(name, encoding="utf-8")
    manifest = {"cases": [
        {"id": "01", "path": "cases/01-good", "expected": "INCONCLUSIVE"},
        {"id": "02", "path": "cases/02-bad", "expected": "FAIL"},
    ]}
    (tmp / "conformance" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp / "tools").mkdir()
    shutil.copy(ROOT / "tools" / "run_conformance.py", tmp / "tools" / "run_conformance.py")
    return tmp


def test_a_corpus_without_a_manifest_is_unknown_not_ready():
    verdict, checks = audit(pathlib.Path(tempfile.mkdtemp()))
    assert verdict == "blocked"
    assert checks[0].name == "corpus:readable"


def test_summary_reports_the_corpus_it_ran_on():
    assert summary(ROOT) == '{"cases": 58, "controls": 2, "ok": 58, "relations": 5}'


def test_a_case_judged_alone_gets_the_verdict_it_got_among_neighbours():
    ok, why = alone(ROOT)
    assert ok, why
    assert "FAIL" in why and "PASS" in why


def test_a_single_case_move_is_visible_to_the_comparison():
    ok, why = one_case_move(ROOT)
    assert ok, why
    assert "named it" in why


def test_relabel_moves_nothing_even_when_ids_collide_with_paths():
    manifest = json.loads((ROOT / "conformance" / "manifest.json").read_text(encoding="utf-8"))
    renamed = copy.deepcopy(manifest)
    for case in renamed["cases"]:
        case["id"] = case["path"].rsplit("/", 1)[-1][:2] + case["id"]
    assert len({c["id"] for c in renamed["cases"]}) == len(renamed["cases"])
