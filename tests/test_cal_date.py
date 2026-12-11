"""The #293 date family: the gate refuses what string ordering accepted."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from uibc_core.cal_date import (
    days_between,
    is_calendar_date,
    probe_string_order_sites,
)

ROOT = Path(__file__).resolve().parents[1]

REAL = ["2026-01-01", "2026-12-31", "1970-01-01", "2000-02-29", "2024-02-29"]
FAKE = ["aaa", "bbb", "jan", "month", "2026-04-04x", "2026-02-31", "99999-04-04",
        "2026-3-4", "2026-13-01", "2026-00-10", "", " 2026-04-04", "2026-04-04 ",
        "2026/04/04", "20260404", "\uff12\uff10\uff12\uff16-\uff10\uff14-\uff10\uff14", None, 20260101]


def test_real_days_are_days():
    for value in REAL:
        assert is_calendar_date(value) is True


def test_every_hole_muse_named_is_refused_here():
    for value in FAKE:
        assert is_calendar_date(value) is False


def test_a_non_leap_february_29_is_not_a_day():
    assert is_calendar_date("1900-02-29") is False
    assert is_calendar_date("2023-02-29") is False


def test_days_between_counts_forward_and_backward():
    assert days_between("2026-04-01", "2026-04-01") == 0
    assert days_between("2026-04-01", "2026-04-16") == 15
    assert days_between("2026-04-16", "2026-04-01") == -15


def test_days_between_raises_instead_of_returning_on_time():
    for bad in ("zzz", "2026-02-31", "2026-03-32"):
        try:
            days_between(bad, "2026-04-10")
        except ValueError:
            continue
        raise AssertionError("read %r as a distance" % (bad,))


def test_the_probe_names_our_own_string_ordered_sites():
    srcs = [(p.name, p.read_text(encoding="utf-8"))
            for p in sorted((ROOT / "uibc_core").glob("*.py"))]
    hits = probe_string_order_sites(srcs)
    files = {h["file"] for h in hits}
    # observability.py is the third site and it is a justified one: the value is
    # parsed with `fromisoformat` two lines above and the comparison is between
    # datetimes, not strings. The probe names it because the variable is called
    # `at`, which is in DATE_NAMES. Renaming the variable would hide the site from
    # the probe, and a probe you can hide from is not a probe.
    assert files == {"revocation_delta.py", "revocation_list.py", "observability.py"}
    assert len(hits) == 5


def test_the_probe_does_not_flag_a_module_that_parses_first():
    hits = probe_string_order_sites([("safe.py", "if _read_time(a) < _read_time(b):\n")])
    assert hits == []


def test_the_probe_ignores_arrows_and_byte_unpacking():
    text = ("def f(data: bytes) -> int:\n"
            "    return struct.unpack('>H', data)[0] > 4\n")
    assert probe_string_order_sites([("bytes.py", text)]) == []


def test_the_runner_reports_the_same_readings():
    out = subprocess.run([sys.executable, "tools/probe_cal_dates.py"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    assert "string-order accepts 4/5" in out
    assert "cal-date accepts 1" in out
    assert "probe scanned" in out and "string-ordered date sites" in out
    assert out.strip().endswith("OK")
