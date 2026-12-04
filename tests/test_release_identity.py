"""Tests for the citation/version split: two facts, one honest file."""

from __future__ import annotations

import pathlib
import shutil
import tempfile

from uibc_core.release_gate import BLOCKED, FAIL, READY, UNKNOWN
from uibc_core.release_identity import (
    check_identity,
    read_cff_archive_mention,
    read_cff_version,
    read_project_version,
    versions_in,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_this_repository_is_honest_today():
    verdict, checks = check_identity(ROOT)
    details = "; ".join("%s=%s" % (c.name, c.reason) for c in checks if c.verdict != "pass")
    assert verdict == READY, details


def test_the_package_and_the_archive_are_two_different_numbers():
    v = versions_in(ROOT)
    assert v["package"] == "0.5.8"
    assert v["cff"] == "0.5.5"
    assert v["package"] != v["cff"], "the split is the fact this module exists to keep honest"


def test_the_readers_read_the_real_files():
    assert read_project_version(ROOT / "pyproject.toml") == "0.5.8"
    assert read_cff_version(ROOT / "CITATION.cff") == "0.5.5"
    assert read_cff_archive_mention(ROOT / "CITATION.cff") == "0.5.5"


def _copy_tree(**replacements):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="identity-"))
    for name in ("pyproject.toml", "CITATION.cff"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for old, new in replacements.items():
            text = text.replace(old, new)
        (tmp / name).write_text(text, encoding="utf-8")
    (tmp / "docs").mkdir()
    shutil.copy(ROOT / "docs" / "ARCHIVE-GAP.md", tmp / "docs" / "ARCHIVE-GAP.md")
    return tmp


def test_a_cff_that_contradicts_itself_is_a_failure():
    """This is the edit CI caught: version: 0.5.8 while the message pins 0.5.5."""
    tmp = _copy_tree(**{'version: "0.5.5"': 'version: "0.5.8"'})
    verdict, checks = check_identity(tmp)
    assert verdict == BLOCKED
    assert any(c.name == "cff:self-consistent" and c.verdict == FAIL for c in checks)
    shutil.rmtree(tmp)


def test_a_missing_archive_declaration_is_unknown():
    tmp = _copy_tree()
    (tmp / "docs" / "ARCHIVE-GAP.md").unlink()
    verdict, checks = check_identity(tmp)
    assert verdict == BLOCKED
    assert any(c.name == "declaration:archive" and c.verdict == UNKNOWN for c in checks)
    shutil.rmtree(tmp)
