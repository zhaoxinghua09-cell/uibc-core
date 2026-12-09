"""An archived reading is only checkable if the ruler that made it is archived too.

Round 72 changed tools/repro_axis.py (one more object, one more flag). That changes its digest,
and a digest is exactly how a snapshot says which ruler produced it - so the readings taken
before the change would fail verification against the new tool and could only be trusted on
memory. docs/rulers/ keeps the byte-for-byte copy, and repro_axis --tool verifies against it.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_READING = ROOT / "docs" / "repro-axis-snapshot-20261202T0743Z.json"
OLD_RULER = ROOT / "docs" / "rulers" / "repro_axis-aac8881bf120.py"
CUR_READING = ROOT / "docs" / "repro-axis-snapshot.json"

sys.path.insert(0, str(ROOT / "tools"))
import repro_axis as ra  # noqa: E402


def test_the_archived_ruler_is_kept_and_named_by_its_digest():
    assert OLD_RULER.exists(), "the ruler that produced the archived snapshot is gone"
    digest = ra.tool_digest(str(OLD_RULER))
    assert digest[:12] == "aac8881bf120", digest
    assert OLD_RULER.stem.endswith(digest[:12]), "the archived ruler's name must carry its digest"


def test_every_archived_ruler_names_its_own_digest():
    """Round 73 moved the ruler again. The archive now holds two of them, and a file whose
    name does not match its own bytes would be a ruler that cannot be found by its reading."""
    rulers = sorted((ROOT / "docs" / "rulers").glob("repro_axis-*.py"))
    assert len(rulers) >= 2, rulers
    for p in rulers:
        digest = ra.tool_digest(str(p))
        assert p.stem.endswith(digest[:12]), (p.name, digest)


def test_the_archived_snapshot_verifies_against_the_archived_ruler():
    doc = json.loads(OLD_READING.read_text(encoding="utf-8"))
    assert ra.verify_provenance(doc, str(OLD_RULER)) == []


def test_the_archived_snapshot_does_not_verify_against_the_current_ruler():
    """This is the reason the archive exists: the ruler moved, so the old reading cannot be
    checked with the new tool - and pretending otherwise would be a silent re-write."""
    doc = json.loads(OLD_READING.read_text(encoding="utf-8"))
    bad = ra.verify_provenance(doc)
    assert bad, "the current ruler still matches yesterday's reading; check the digest logic"


def test_the_current_snapshot_verifies_against_the_current_ruler():
    doc = json.loads(CUR_READING.read_text(encoding="utf-8"))
    assert ra.verify_provenance(doc) == []


def test_the_second_generation_archived_ruler_verifies_the_reading_it_made():
    """Round 73 added two objects, so the ruler moved a second time. The 08:08 reading (16 rows)
    is checkable only with the ruler archived at that moment - and not with today's."""
    reading = ROOT / "docs" / "repro-axis-snapshot-20261202T0808Z.json"
    ruler = ROOT / "docs" / "rulers" / "repro_axis-c7bb17e3c4dd.py"
    doc = json.loads(reading.read_text(encoding="utf-8"))
    assert ra.verify_provenance(doc, str(ruler)) == []
    assert ra.verify_provenance(doc), "the current ruler still matches the 08:08 reading"
