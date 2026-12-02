"""The board is a view of two files, and the errata ledger is checked, not read aloud.

Round 70 rendered one table from the snapshot and the candidate score, and while doing it
found that round 69 had named ccf as the 4/4 when the 4/4 is ccs-vectors. Both are fixed
here: the board must equal a fresh render, and every erratum must name what it corrects and
point at a file where the correct value can be checked.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD = ROOT / "docs" / "AXIS-BOARD.md"
ERRATA = ROOT / "docs" / "ERRATA.md"
SNAPSHOT = ROOT / "docs" / "repro-axis-snapshot.json"
CANDIDATE = ROOT / "docs" / "archive" / "candidate-score-useorgx-20261202.json"

sys.path.insert(0, str(ROOT / "tools"))
import render_axis_board as rab  # noqa: E402


def test_board_equals_a_fresh_render():
    assert BOARD.read_text(encoding="utf-8").replace("\r\n", "\n") == rab.render(), (
        "the board on disk is not what the two source files produce"
    )


def test_board_carries_every_snapshot_row_and_every_candidate():
    text = BOARD.read_text(encoding="utf-8")
    for r in json.loads(SNAPSHOT.read_text(encoding="utf-8"))["rows"]:
        assert f"| {r['name']} |" in text, f"snapshot row missing from the board: {r['name']}"
    for r in json.loads(CANDIDATE.read_text(encoding="utf-8"))["rows"]:
        if f"| {r['name']} |" in text:
            assert "| candidate |" in [ln for ln in text.splitlines() if f"| {r['name']} |" in ln][0], (
                "a row taken outside the snapshot must say so"
            )
        else:
            # Round 72 registered useorgx, so its candidate row is not repeated on the
            # board; the object itself must then still be there, from the snapshot.
            assert "useorgx" in text, "an archived candidate's object disappeared from the board"


def test_board_says_what_the_number_is_not():
    text = BOARD.read_text(encoding="utf-8")
    assert "What the number is not" in text
    assert "not a verdict on any competitor and not evidence of superiority" in text


def test_board_numbers_are_the_source_numbers():
    """Pull each cell back out and compare it with JSON, so a hand-edited board fails."""
    rows = {}
    for src in ("snapshot", "candidate"):
        doc = json.loads((SNAPSHOT if src == "snapshot" else CANDIDATE).read_text(encoding="utf-8"))
        for r in doc["rows"]:
            rows[r["name"]] = r.get("score")
    for line in BOARD.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| \d+ \| (.+?) \| (\d+|—) ", line)
        if not m:
            continue
        name, cell = m.group(1), m.group(2)
        want = rows[name]
        if want is None:
            assert cell == "—", f"{name}: unmeasured row carries a number"
        else:
            assert cell == str(want), f"{name}: board says {cell}, source says {want}"


def test_every_erratum_names_what_it_corrects():
    entries = re.findall(r"^## (E\d+) — (.+)$", ERRATA.read_text(encoding="utf-8"), re.M)
    assert entries, "the errata ledger is empty"
    body = ERRATA.read_text(encoding="utf-8")
    for eid, _ in entries:
        block = body.split(f"## {eid}")[1].split("## ")[0]
        for field in ("found in", "wrong", "right", "check against"):
            assert f"**{field}**" in block, f"{eid}: missing '{field}'"


def test_the_ccf_erratum_matches_the_snapshot():
    """E1's corrected value must equal what the snapshot actually holds."""
    rows = {r["name"]: r["score"] for r in json.loads(SNAPSHOT.read_text(encoding="utf-8"))["rows"]}
    assert rows["ccf(Microsoft)"] == 2, "E1 says 2/4; the snapshot no longer agrees"
    assert rows["ccs-vectors(第三方: 守规向量集)"] == 4, "E1 says ccs is the only 4/4"
