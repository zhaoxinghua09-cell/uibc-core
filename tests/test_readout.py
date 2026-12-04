"""A short read is not a mismatch, and the audit must be able to say both."""

from __future__ import annotations

import pathlib
import tempfile

from uibc_core.readout import (COMPLETE, SHORT, UNREAD, _Boom, _Stream, audit,
                               read, read_stream, same, summary)

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_this_repository_reads_complete_today():
    verdict, checks = audit(ROOT)
    assert verdict == "ready", [c.reason for c in checks if c.verdict != "pass"]
    assert all(c.verdict == "pass" for c in checks)


def test_a_short_stream_is_short_and_says_how_many_bytes():
    out = read_stream(_Stream(b"x" * 40), 100, "s")
    assert out.status == SHORT
    assert "read 40 of 100" in out.reason


def test_a_short_read_is_never_a_difference():
    short = read_stream(_Stream(b"x" * 40), 100, "s")
    whole = read_stream(_Stream(b"x" * 100), 100, "w")
    verdict, why = same(short, whole)
    assert verdict == "unknown"
    assert "short" in why


def test_a_raising_stream_is_unread_and_not_a_difference():
    boom = read_stream(_Boom(), 100, "b")
    assert boom.status == UNREAD
    assert "connection reset" in boom.reason
    whole = read_stream(_Stream(b"x" * 100), 100, "w")
    assert same(boom, whole)[0] == "unknown"


def test_a_missing_file_is_unread_not_empty():
    out = read(pathlib.Path(tempfile.mkdtemp()) / "nope.bin")
    assert out.status == UNREAD
    assert "FileNotFoundError" in out.reason


def test_byte_identical_files_are_same():
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "a").write_bytes(b"hello")
    (tmp / "b").write_bytes(b"hello")
    assert same(read(tmp / "a"), read(tmp / "b"))[0] == "same"


def test_one_byte_apart_is_differ_and_the_reason_counts():
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "a").write_bytes(b"hello")
    (tmp / "b").write_bytes(b"hellp")
    verdict, why = same(read(tmp / "a"), read(tmp / "b"))
    assert verdict == "differ"
    assert "5 and 5 bytes" in why


def test_a_truncated_file_is_short_against_its_declared_length():
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "a").write_bytes(b"abc")
    out = read(tmp / "a", declared_length=10)
    assert out.status == SHORT


def test_the_three_controls_fire_in_the_audit():
    _, checks = audit(ROOT)
    by_name = {c.name: c for c in checks}
    assert by_name["short:not-differ"].verdict == "pass"
    assert by_name["control:differ"].verdict == "pass"
    assert by_name["unread:not-differ"].verdict == "pass"


def test_a_tree_without_the_listing_is_unknown_not_ready():
    verdict, checks = audit(pathlib.Path(tempfile.mkdtemp()))
    assert verdict == "blocked"
    assert checks[0].name == "tracked:readable"
    assert checks[0].verdict == "unknown"


def test_a_tracked_path_absent_here_is_named_not_a_mismatch():
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "docs").mkdir()
    (tmp / "docs" / "TRACKED-FILES.txt").write_text("gone.txt\n", encoding="utf-8")
    verdict, checks = audit(tmp)
    by_name = {c.name: c for c in checks}
    assert verdict == "ready"
    assert by_name["absent:noted"].verdict == "pass"
    assert "1 tracked path(s) not in this tree" in by_name["absent:noted"].reason


def test_summary_counts_what_actually_read_complete():
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "docs").mkdir()
    (tmp / "docs" / "TRACKED-FILES.txt").write_text("one.txt\n", encoding="utf-8")
    (tmp / "one.txt").write_bytes(b"abc")
    assert summary(tmp) == '{"tracked": 1, "complete": 1}'
    assert COMPLETE == "complete"
