"""Tests for the repository's own version identity.

The repo-level test is the one that matters: it fails today if the three
version strings diverge, and it runs in the ordinary suite.
"""

from __future__ import annotations

import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, READY, UNKNOWN
from uibc_core.release_identity import (
    check_identity,
    read_bib_version,
    read_cff_version,
    read_project_version,
    versions_in,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_this_repository_is_one_version():
    """pyproject, CITATION.cff and CITATION.bib must agree, today."""
    verdict, checks = check_identity(versions_in(ROOT))
    details = "; ".join("%s=%s" % (c.name, c.reason) for c in checks if c.verdict != "pass")
    assert verdict == READY, details


def test_the_readers_read_the_real_files():
    assert read_project_version(ROOT / "pyproject.toml") == "0.5.8"
    assert read_cff_version(ROOT / "CITATION.cff") == "0.5.8"
    assert read_bib_version(ROOT / "CITATION.bib") == "0.5.8"


def test_the_tag_can_be_folded_in():
    v, _ = check_identity({"project": "0.5.8", "cff": "0.5.8", "bib": "0.5.8"}, tag="v0.5.8")
    assert v == READY
    v, _ = check_identity({"project": "0.5.8", "cff": "0.5.8", "bib": "0.5.8"}, tag="v0.5.9")
    assert v == BLOCKED


def test_a_drift_is_a_failure_not_a_guess():
    v, checks = check_identity({"project": "0.5.8", "cff": "0.5.5", "bib": "0.5.8"})
    assert v == BLOCKED
    assert any(c.name == "version:agreement" and c.verdict == FAIL for c in checks)


def test_an_unreadable_file_is_unknown_not_pass():
    v, checks = check_identity({"project": "0.5.8", "cff": None, "bib": "0.5.8"})
    assert v == BLOCKED
    assert any(c.verdict == UNKNOWN for c in checks)


def test_short_versions_are_not_coerced():
    v, _ = check_identity({"project": "0.5.8", "cff": "0.5", "bib": "0.5.8"})
    assert v == BLOCKED
