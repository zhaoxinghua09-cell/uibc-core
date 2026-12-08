"""The measurement that turned "commit again until it stops" into a number.

`tools/chase_report.py` runs `rebuild.py --all` once more on a clean tree and names every
JSON field and every page byte that moved. Two of the three fields that used to move are
gone (the clock stamp and the exact seconds); the third is declared, because a receipt
cannot name the commit that will carry it. These tests hold the instrument, not the tree
- the tree is held by `make chase`, which is fast only when nothing is to be rebuilt.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import chase_report  # noqa: E402


def _snap(**values):
    return {rel: json.dumps(values, ensure_ascii=False, indent=1).encode("utf-8")
            for rel in chase_report.ARTEFACTS}


def test_identical_bytes_move_nothing():
    a = _snap(tree_sha256="0" * 64, generated_at="2026-12-08T00:00:00Z")
    assert chase_report.moved_fields(a, a) == []


def test_a_clock_that_moves_is_named_by_field():
    a = _snap(generated_at="2026-12-08T00:00:00Z")
    b = _snap(generated_at="2026-12-08T00:00:05Z")
    moved = chase_report.moved_fields(a, b)
    assert any("generated_at" in m for m in moved), moved


def test_nested_step_fields_are_named_by_index():
    a = _snap(steps=[{"step": "x", "seconds_bucket": "lt1"}])
    b = _snap(steps=[{"step": "x", "seconds_bucket": "1-5"}])
    moved = chase_report.moved_fields(a, b)
    assert any("steps[0].seconds_bucket" in m for m in moved), moved


def test_a_page_that_is_not_json_is_reported_as_bytes():
    a = {chase_report.ARTEFACTS[0]: b"{}", chase_report.ARTEFACTS[1]: b"one\n"}
    b = {chase_report.ARTEFACTS[0]: b"{}", chase_report.ARTEFACTS[1]: b"two\n"}
    moved = chase_report.moved_fields(a, b)
    assert moved == [chase_report.ARTEFACTS[1] + ":bytes"], moved


def test_the_declared_list_covers_the_commit_a_receipt_cannot_name():
    moved = ["docs/outsider-rerun-receipt.json:commit.sha",
             "docs/outsider-rerun-receipt.json:commit.tree"]
    assert chase_report.unexplained(moved) == []


def test_anything_else_moving_is_unexplained():
    moved = ["docs/outsider-rerun-receipt.json:tree_sha256",
             "docs/OUTSIDER-RERUN.md:bytes"]
    bad = chase_report.unexplained(moved)
    assert len(bad) == 2, bad


def test_restore_puts_the_measured_over_bytes_back(tmp_path, monkeypatch):
    """A measuring tool that leaves a diff behind becomes the next thing to commit."""
    doc = tmp_path / "docs"
    doc.mkdir()
    (doc / "a.json").write_text('{"n": 2}\n', encoding="utf-8")
    monkeypatch.setattr(chase_report, "ROOT", str(tmp_path))
    before = {"docs/a.json": b'{"n": 1}\n'}
    chase_report.restore(before)
    assert (doc / "a.json").read_text(encoding="utf-8") == '{"n": 1}\n'


def test_fast_judges_the_cheap_writers_and_says_nothing_about_the_receipt():
    """The honest claim is smaller: writers that depend on the tree alone.

    Measured 2026-12-09 in CI: the matrix writer reported 3 of 4 versions green where
    this machine reported 4, and the ledger records that matrix's digest - so both
    describe the runner, not the tree, and both are out of the fast mode.
    """
    judged = chase_report.FAST_ARTEFACTS
    assert "docs/outsider-rerun-receipt.json" not in judged
    assert "docs/OUTSIDER-RERUN.md" not in judged
    assert "docs/EVIDENCE-INDEX.md" in judged
    assert set(chase_report.FAST_SKIP) == {"rerun", "stamp", "board", "matrix", "ledger"}
    assert len(judged) >= 7


def test_the_fast_run_reruns_only_the_writers_it_did_not_skip(monkeypatch):
    seen = []

    class _Proc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(argv, cwd=None, capture=False, **kw):
        seen.append(argv)
        return _Proc()

    monkeypatch.setattr(chase_report.subprocess, "run", fake_run)
    chase_report.run_rebuild(1, chase_report.FAST_SKIP)
    assert seen and "--skip" in seen[0]
    assert seen[0][seen[0].index("--skip") + 1] == "rerun,stamp,board,matrix,ledger"


def test_snapshot_reads_what_it_judges(tmp_path, monkeypatch):
    """Measured defect 2026-12-09: a view narrower than the question reported zero moves.

    `--fast` judges nine writers; the snapshot only read the five the receipt pipeline
    writes, so a hand-edited index never appeared in `before` and the check passed.
    """
    for rel in chase_report.FAST_ARTEFACTS:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(chase_report, "ROOT", str(tmp_path))
    snap = chase_report.snapshot(chase_report.FAST_ARTEFACTS)
    assert "docs/EVIDENCE-INDEX.md" in snap
    assert set(snap) >= set(chase_report.FAST_ARTEFACTS)
