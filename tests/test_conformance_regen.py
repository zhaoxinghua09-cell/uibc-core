"""Pin how far the committed conformance fixtures are from what the generator writes.

Round 64 measured that `export_conformance.py` is the only CI command that writes; CI
runs it and nothing compares the result to what is committed. This file holds the
number still, so it can only change by a decision.

Measured 2026-12-2 on Windows, commit 68ed61c, same tool: 6 files differ - three
manifests gain `format_version: 2` and move `min_verifier_version` 0.5.0 -> 0.5.8, two
signatures and one root move with them. Two runs in two copies are byte-identical, so
this is staleness, not noise.

On Linux the same tool read 170. Nearly all of those are the CRLF endings the fixtures
were cut with on Windows plus the evidence roots that hash those bytes - Python's text
mode picks the newline per platform. The report splits `newline_only_files` from
`content_files` for exactly this reason, and `docs/EVIDENCE-INDEX.md` is excluded from
both counts because `build_evidence_index.py --check` already owns it.

The pin below is Windows-only on purpose: the numbers were re-taken after the index
exclusion only here, so asserting a Linux figure would be quoting a reading from a
different version of the ruler - the thing round 63 is about.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "docs" / "conformance-regen-report.json"
READINGS = ROOT / "docs" / "conformance-regen-readings.json"

sys.path.insert(0, str(ROOT / "tools"))
import conformance_regen_report as crr  # noqa: E402

# Both platforms, one head, one ruler. sys.platform keys: platform.system().lower()
# says "windows", which is no key at all - that cost one failed run to find out.
# 6 -> 11 and 170 -> 175 when the sealer learned to write the v1.2 index digest;
# then 11/175 -> 0/0 on 2026-12-08, because the merge with main re-emitted the corpus
# from the tool: a stale set is now a fresh one, and the number the tool reports for a
# tree in sync is zero. Both rows were re-taken (linux on the build host, win32 on the
# credential host) at head 13453bba rather than inferred from the old pair. The pin
# going to zero is not the pin being softened: a nonzero number here now means the
# committed suite disagrees with the generator, which is the failure this file exists
# to make loud - it just used to be the normal state, and no longer is.
EXPECTED = {"win32": 0, "linux": 0}


def test_the_committed_report_adds_up():
    d = json.loads(REPORT.read_text(encoding="utf-8"))
    assert d["changed_files"] == len(d["changed_paths"])
    assert d["changed_files"] == d["newline_only_files"] + d["content_files"]
    assert d["generator"] == "tools/export_conformance.py"
    # Taken with --twice: two copies run, the second agreeing with the first. It is True
    # even when nothing changed, because "both copies changed nothing identically" is a
    # measurement, not a default - the tool leaves it None only when --twice is absent.
    assert d["deterministic_two_runs"] is True


def test_the_report_names_its_ruler():
    """A reading without its ruler hash is the thing rounds 61 and 63 were built to stop.

    The committed report is whichever platform last took it, so the platform is only
    checked to be one this file pins - requiring it to be the current one made the
    suite red on Linux with a Windows-taken report, which is the round 55/57 mistake
    (a platform-specific artefact asserted as portable) in a new place.
    """
    d = json.loads(REPORT.read_text(encoding="utf-8"))
    assert d["ruler"]["tool"] == "tools/conformance_regen_report.py"
    assert d["ruler"]["sha256"] == crr._ruler_sha(), "the report was taken with another version of the tool - re-run it"
    assert d["platform"] in EXPECTED


def test_the_report_names_what_moved_or_says_nothing_moved():
    """The report's field table has to describe the run that produced it.

    Until 2026-12-08 this asserted that `format_version` and `min_verifier_version`
    were in it - the 0.5.0 manifests gaining format v2 was the gap. The gap is closed
    by re-emitting, so the same test now holds the other direction: when the tool
    reports nothing rewritten, it must report no fields either. A table that lists
    fields while claiming zero changed files would be the two halves disagreeing.
    """
    d = json.loads(REPORT.read_text(encoding="utf-8"))
    if d["changed_files"] == 0:
        assert not d["changed_fields"], d["changed_fields"]
    else:
        assert "format_version" in d["changed_fields"]
        assert "min_verifier_version" in d["changed_fields"]


def test_the_index_output_is_not_counted_as_generator_drift():
    assert crr.BUILD_INDEX_OUTPUTS == ("docs/EVIDENCE-INDEX.md",)


def test_both_platforms_share_one_head_and_one_ruler():
    """The point of the readings file: two numbers that a reader can put side by side.

    Round 65 published a Linux figure taken before the tool learned to exclude
    docs/EVIDENCE-INDEX.md and before it carried a ruler hash - comparable to nothing.
    """
    d = json.loads(READINGS.read_text(encoding="utf-8"))
    assert d["ruler"]["sha256"] == crr._ruler_sha(), "readings were taken with another version of the tool"
    assert set(d["readings"]) == set(EXPECTED), "a platform without a pinned number is a number nobody checked"
    for platform, row in d["readings"].items():
        assert row["changed_files"] == EXPECTED[platform], f"{platform}: {row['changed_files']} vs pinned {EXPECTED[platform]}"
        assert row["changed_files"] == row["content_files"] + row["newline_only_files"]
        assert row["deterministic_two_runs"] is True
    assert d["repo_head"] == json.loads(REPORT.read_text(encoding="utf-8"))["repo_head"]


@pytest.mark.skipif(not (ROOT / ".git").exists() or sys.platform not in EXPECTED,
                    reason="needs .git (the generator walks tracked files) and a reading taken on this platform")
def test_the_gap_is_this_platforms_number():
    """The committed report must agree with the pinned row for this platform.

    If this fails after a regeneration was committed, raise the number in the same
    commit as the fixtures. If it fails with nothing regenerated, the generator moved
    on its own - which is what this test exists to make loud.

    Skipped in the sdist, where there is no .git: git status there returns empty text
    and the measurement reads 0 against a pinned 170 - the trap round 65 hit once
    already. The sdist job caught it; the guard is the round 56/59/64 pattern.
    """
    d = crr.measure(ROOT)
    assert not [p for p in d["changed_paths"] if p in crr.BUILD_INDEX_OUTPUTS]
    assert d["changed_files"] == EXPECTED[sys.platform], (
        f"{d['changed_files']} file(s) differ on this platform; expected {EXPECTED[sys.platform]}. "
        f"Fields: {sorted(d['changed_fields'])}"
    )
