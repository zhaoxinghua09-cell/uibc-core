"""A field called a date must be a date, and an exception must not outlive its evidence."""

from __future__ import annotations

import json
import pathlib
import tempfile

from uibc_core.date_fields import audit, census, classify, is_dated_key, load_exceptions, summary

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_every_dated_field_in_scope_is_a_date_or_explained():
    verdict, checks = audit(ROOT)
    assert verdict == "ready", [(c.name, c.reason) for c in checks if c.verdict != "pass"]


def test_the_census_sees_the_vectors_and_classifies_them():
    rows = census(ROOT)
    assert len(rows) == 200
    counts = {}
    for row in rows:
        counts[row["class"]] = counts.get(row["class"], 0) + 1
    assert counts == {"instant": 199, "naive": 1}


def test_the_one_naive_instant_is_the_declared_negative_control():
    rows = [r for r in census(ROOT) if r["class"] == "naive"]
    assert len(rows) == 1
    exceptions = load_exceptions(ROOT)
    assert any(e["path"] == rows[0]["path"] and e["value"] == rows[0]["value"] for e in exceptions)


def test_a_calendar_date_and_an_instant_are_both_recognised():
    assert classify("2026-11-26") == "calendar"
    assert classify("2026-11-26T15:55:13Z") == "instant"
    assert classify("2026-11-26T15:55:13+08:00") == "instant"
    assert classify("2026-11-26T15:55:13") == "naive"


def test_a_date_that_does_not_exist_is_other_not_calendar():
    assert classify("2026-02-31") == "other"
    assert classify("99999-12-31") == "other"
    assert classify("zzz") == "other"
    assert classify("fixture") == "other"


def test_only_time_words_make_a_key_dated():
    assert is_dated_key("created_at")
    assert is_dated_key("valid_to")
    assert is_dated_key("iat")
    assert is_dated_key("not_after")
    assert not is_dated_key("mandate")
    assert not is_dated_key("signedEntryTimestamp")
    assert not is_dated_key("date_count")


def _tree(values):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="dates-"))
    (tmp / "vectors").mkdir(parents=True)
    (tmp / "vectors" / "v.json").write_text(json.dumps({"cases": [{"at": v} for v in values]}),
                                           encoding="utf-8")
    (tmp / "docs").mkdir()
    return tmp


def test_an_unexplained_bad_date_blocks_the_station():
    tmp = _tree(["2026-11-26T00:00:00Z", "zzz"])
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    bad = [c for c in checks if c.name == "fields:dated"][0]
    assert bad.verdict == "fail"
    assert "zzz" in bad.reason


def test_a_grounded_exception_covers_exactly_that_value():
    tmp = _tree(["2026-12-03T23:58:00"])
    (tmp / "docs" / "DATE-FIELD-EXCEPTIONS.json").write_text(json.dumps({"exceptions": [{
        "path": "vectors/v.json", "key": "at", "value": "2026-12-03T23:58:00",
        "reason": "negative control"}]}), encoding="utf-8")
    verdict, checks = audit(tmp)
    assert verdict == "ready"


def test_an_exception_whose_value_is_gone_is_a_broken_locator():
    tmp = _tree(["2026-12-03T23:58:00"])
    (tmp / "docs" / "DATE-FIELD-EXCEPTIONS.json").write_text(json.dumps({"exceptions": [{
        "path": "vectors/v.json", "key": "at", "value": "1999-01-01T00:00:00",
        "reason": "stale"}]}), encoding="utf-8")
    _, checks = audit(tmp)
    grounded = [c for c in checks if c.name == "exceptions:grounded"][0]
    assert grounded.verdict == "fail"
    assert "no longer there" in grounded.reason


def test_an_exception_with_no_reason_is_refused():
    tmp = _tree(["2026-12-03T23:58:00"])
    (tmp / "docs" / "DATE-FIELD-EXCEPTIONS.json").write_text(json.dumps({"exceptions": [{
        "path": "vectors/v.json", "key": "at", "value": "2026-12-03T23:58:00", "reason": " "}]}),
        encoding="utf-8")
    _, checks = audit(tmp)
    assert [c for c in checks if c.name == "exceptions:grounded"][0].verdict == "fail"


def test_an_exception_may_not_cover_a_bad_value_it_does_not_name():
    tmp = _tree(["2026-11-26T00:00:00Z", "zzz"])
    (tmp / "docs" / "DATE-FIELD-EXCEPTIONS.json").write_text(json.dumps({"exceptions": [{
        "path": "vectors/v.json", "key": "at", "value": "2026-12-03T23:58:00",
        "reason": "negative control"}]}), encoding="utf-8")
    verdict, checks = audit(tmp)
    assert verdict == "blocked"
    assert "zzz" in [c for c in checks if c.name == "fields:dated"][0].reason


def test_an_empty_scope_is_unknown_not_ready():
    verdict, checks = audit(pathlib.Path(tempfile.mkdtemp()))
    assert verdict == "blocked"
    assert checks[0].verdict == "unknown"


def test_summary_counts_the_two_kinds_of_defect():
    assert summary(ROOT) == ('{"dated": 200, "exceptions": 1, '
                             '"of_which_device": {"naive": 1, "other": 0}}')
