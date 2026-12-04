"""The peer's numbers have to come from bytes we kept, not from a page we remember."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import peer_snapshot as ps  # noqa: E402

DOC = ROOT / "docs" / "peer-reading-20261203.json"
MD = ROOT / "docs" / "PEER-READING-20261203.md"


def _doc():
    return json.loads(DOC.read_text(encoding="utf-8"))


def test_the_reading_reproduces_from_the_snapshot_offline():
    assert ps.build() == _doc()
    assert ps.render_md(_doc()) == MD.read_text(encoding="utf-8")


def test_the_snapshot_is_in_the_repository():
    for name in ps.SOURCES:
        assert (ps.SNAP / name).is_file(), name


def test_the_legend_row_is_not_counted_as_an_entry():
    text = (ps.SNAP / "INTEROP.md").read_text(encoding="utf-8")
    rows = ps._interop_rows(text)
    assert all("`ran & verified`" not in row["status"] for row in rows)
    doc = _doc()
    assert doc["interop"]["with_public_record"] == 8
    assert len(doc["interop"]["parties"]) == 8


def test_our_earlier_number_is_corrected_in_the_reading_not_silently_changed():
    corrections = _doc()["corrections_to_our_earlier_reading"]
    assert corrections, "the 9 -> 8 correction must be recorded"
    assert corrections[0]["previous"] == 9 and corrections[0]["now"] == 8


def test_their_four_languages_carry_the_versions_we_read():
    releases = _doc()["implementations"]["own_releases"]
    assert set(_doc()["implementations"]["own_languages"]) == {"Go", "Python", "Rust", "TypeScript"}
    assert "0.26.0" in releases["Go"] and "0.19.0" in releases["Python"]
    assert "0.15.0" in releases["Rust"] and "0.17.1" in releases["TypeScript"]


def test_a_edited_snapshot_changes_the_reading():
    tmp = Path(tempfile.mkdtemp())
    try:
        copy = tmp / "snap"
        shutil.copytree(ps.SNAP, copy)
        original_snap, original_json = ps.SNAP, ps.PREVIOUS
        (copy / "INTEROP.md").write_text(
            (copy / "INTEROP.md").read_text(encoding="utf-8").replace("ran & verified", "ran & verified", 1)
            + "\n| Extra Party | 1/1 | ran & verified | — | [x](https://example.invalid/1) |\n",
            encoding="utf-8")
        ps.SNAP = copy
        moved = ps.build()
        assert moved["interop"]["with_public_record"] == 9
        assert moved["snapshot_sha256"]["INTEROP.md"] != _doc()["snapshot_sha256"]["INTEROP.md"]
    finally:
        ps.SNAP, ps.PREVIOUS = original_snap, original_json
        shutil.rmtree(tmp, ignore_errors=True)
