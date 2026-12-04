"""The ruler counts names; this audit asks whether the names carry anything.

`docs/axis-thin-audit.json` is the answer for the 15-object reading: zero objects
earn a point from zero-byte files only. That is a negative result and it is
recorded as one - the audit does not upgrade anybody's score, and its own limit
( a two-byte file passes ) is written into the file.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "docs" / "axis-thin-audit.json"
SNAPSHOT = ROOT / "docs" / "repro-axis-snapshot.json"

sys.path.insert(0, str(ROOT / "tools"))
import axis_thin_audit as ata  # noqa: E402

EMPTY = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


def test_an_axis_of_only_empty_files_is_flagged():
    assert ata.thin_axes({"ci": [True, True], "corpus": [False], "entry": [], "sums": [True]}) == ["ci", "sums"]


def test_an_axis_with_no_match_is_not_flagged():
    assert ata.thin_axes({"ci": [], "corpus": [], "entry": [], "sums": []}) == []


def test_one_non_empty_file_clears_the_axis():
    assert ata.thin_axes({"ci": [True, True, False]}) == []


def test_the_empty_blob_is_recognised_by_object_id(tmp_path):
    # Emptiness is read from the object id because the ruler's clones are
    # --filter=blob:none: there the size column is blank but the id is present.
    repo = tmp_path / "r"
    (repo / ".git").mkdir(parents=True)
    import subprocess
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "empty.json").write_text("", encoding="utf-8")
    (repo / "full.json").write_text('{"a":1}', encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "x"], check=True)
    names, empty = ata.read_tree(repo)
    assert empty["empty.json"] is True
    assert empty["full.json"] is False


def test_the_committed_audit_covers_every_measured_row():
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    ok_rows = [r["name"] for r in snap["rows"] if r.get("status") == "OK"]
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    assert [r["name"] for r in audit["rows"]] == ok_rows
    assert audit["totals"]["rows"] == len(ok_rows)


def test_the_audit_was_taken_on_the_heads_it_claims():
    # If a clone moved on, the audit says so; a silent mismatch would let a stale
    # clone answer for a fresh reading.
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    for r in audit["rows"]:
        assert r["head_matches"] is True, f"{r['name']}: {r['head_now']} != {r['head_in_snapshot']}"


def test_the_audit_does_not_move_any_score():
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    by_name = {r["name"]: r["score"] for r in snap["rows"] if r.get("status") == "OK"}
    for r in audit["rows"]:
        assert r["score"] == by_name[r["name"]], f"{r['name']}: audit changed a score"


def test_the_limit_is_written_down():
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    assert "two bytes" in audit["limit"], "an audit without its own limit is an advertisement"
    assert "unchanged" in audit["limit"]


def test_a_missing_clone_stops_the_audit_instead_of_sampling_it():
    # 2026-12-03: pointed at an empty --work, this tool skipped two of eighteen
    # objects and wrote the file anyway. A partial audit that keeps the audit's
    # name is worse than no audit, so it must refuse and write nothing.
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as empty:
        out = Path(empty) / "audit.json"
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "axis_thin_audit.py"),
                            "--snapshot", str(SNAPSHOT), "--work", empty,
                            "--out", str(out)], capture_output=True, text=True)
        assert r.returncode == 3, (r.returncode, r.stdout[-400:])
        assert "refusing to write" in r.stdout
        assert not out.exists(), "a refused audit must not leave a file behind"
