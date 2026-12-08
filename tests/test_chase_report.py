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
