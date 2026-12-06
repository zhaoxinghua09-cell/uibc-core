"""A reading must name the ruler that produced it.

The gate added in round 58 checks consistency: no number next to an unmeasured
row. It cannot tell a number that this tool produced from a number somebody
typed into the JSON, and it cannot tell whether the ruler changed after the
reading. Both are the same disease in a quieter form: a table that looks
measured and is not.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "docs" / "repro-axis-snapshot.json"
CI = ROOT / ".github" / "workflows" / "ci.yml"

sys.path.insert(0, str(ROOT / "tools"))
import repro_axis  # noqa: E402

TOOL = ROOT / "tools" / "repro_axis.py"


def _doc():
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_the_committed_snapshot_names_its_ruler_and_its_rows():
    doc = _doc()
    prov = doc.get("provenance")
    assert isinstance(prov, dict), "no provenance block"
    assert prov["rows_sha256"] == repro_axis.rows_digest(doc["rows"])
    assert prov["tool_sha256"] == repro_axis.tool_digest(TOOL)
    assert prov["rows"] == len(doc["rows"])


def test_a_hand_edited_score_breaks_the_rows_digest():
    doc = _doc()
    rows = json.loads(json.dumps(doc["rows"]))
    for r in rows:
        if r.get("name") == "sigstore":
            r["score"] = 0
    doc["rows"] = rows
    bad = repro_axis.verify_provenance(doc)
    assert any("rows_sha256" in b for b in bad), bad


def test_a_ruler_changed_after_the_reading_breaks_the_tool_digest(tmp_path):
    fake_tool = tmp_path / "repro_axis.py"
    fake_tool.write_text("# a different ruler\n", encoding="utf-8")
    bad = repro_axis.verify_provenance(_doc(), tool_path=str(fake_tool))
    assert any("tool_sha256" in b for b in bad), bad


def test_crlf_and_lf_produce_the_same_tool_digest(tmp_path):
    # The repo is CRLF on Windows and LF on the runners; a raw hash would red
    # CI on checkout style rather than on content.
    src = TOOL.read_bytes()
    lf = tmp_path / "lf.py"
    lf.write_bytes(src.replace(b"\r\n", b"\n"))
    crlf = tmp_path / "crlf.py"
    crlf.write_bytes(src.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert repro_axis.tool_digest(str(lf)) == repro_axis.tool_digest(str(crlf))


def test_a_snapshot_without_provenance_fails_loudly():
    doc = _doc()
    doc.pop("provenance", None)
    bad = repro_axis.verify_provenance(doc)
    assert bad and "no provenance block" in bad[0], bad


def test_the_row_count_claim_is_checked():
    doc = _doc()
    doc["provenance"] = dict(doc["provenance"])
    doc["provenance"]["rows"] = 99
    bad = repro_axis.verify_provenance(doc)
    assert any("row count" in b for b in bad), bad


@pytest.mark.skipif(not CI.is_file(), reason="sdist does not ship .github/workflows; repo-only guard")
def test_ci_actually_calls_the_provenance_check():
    # Same trap as the hooks (2026-12-01) and the gate (2026-12-02): sdist ships
    # docs/ but not .github/, so this reads the workflow only when it is there.
    text = CI.read_text(encoding="utf-8")
    assert "tools/repro_axis.py --verify-provenance docs/repro-axis-snapshot.json" in text, \
        "the provenance step was dropped from ci.yml - the snapshot is back to a hand-editable table"


def test_the_doc_says_how_to_regenerate_instead_of_patching():
    # A hash that only the author knows how to refresh invites hand-editing.
    text = (ROOT / "docs" / "REPRODUCTION.md").read_text(encoding="utf-8")
    assert "python tools/repro_axis.py --out docs/repro-axis-snapshot.json" in text
    assert "self-hash, not a signature" in text
