"""Dates that are dates: a strict calendar-date gate and a probe for the sites
that never had one.

Muse's UC30 probe #293 found two holes in one family - a closure step judge
that ordered four step dates as strings, and a report-deadline judge whose
``_days_between`` swallowed ValueError and returned 0. Both accepted
``"aaa" < "bbb"`` and ``2026-02-31`` as chronological, so a record with no
dates at all passed a flow check, and an unreadable report date was read as
"on time".

The two fixes are cheap. The reusable part is the gate below, plus
``probe_string_order_sites``, which finds the places in this tree that order
something date-shaped without parsing it first. Fixing one judge does not
remove the next one; naming the sites does.

A calendar date here is ten characters, ASCII digits around two dashes, and
round-trips through ``datetime.date``. ``2026-02-31`` is refused by
``fromisoformat``; ``99999-04-04`` by the width; ``2026-4-4`` by the shape;
``２０２６-０４-０４`` by the digit test. Sorting is never accepted as proof.
"""

from __future__ import annotations

import datetime
import re

__all__ = [
    "DATE_LIKE",
    "DATE_NAMES",
    "is_calendar_date",
    "days_between",
    "probe_string_order_sites",
]

_EXACT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
DATE_LIKE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|[A-Za-z]{3,}")

#: field names a record uses for a calendar date, in their common spellings
DATE_NAMES = (
    "date", "at", "closed_at", "report_at", "aware_at", "step_date",
    "issued_at", "created_at", "timestamp",
)


def is_calendar_date(value) -> bool:
    """True only for a string that is a real day in the proleptic calendar."""
    if not isinstance(value, str) or not _EXACT.match(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def days_between(earlier: str, later: str) -> int:
    """Whole days from one calendar date to another.

    Unlike the swallowed-exception version this replaces, an unreadable date
    raises: "the report is late" and "the report date could not be read" are
    different facts, and a 0 here says the first one. The caller proves both
    inputs before asking, so the exception is a bug in the caller, not a
    plausible input.
    """
    for name, value in (("earlier", earlier), ("later", later)):
        if not is_calendar_date(value):
            raise ValueError("%s is not a calendar date: %r" % (name, value))
    a = datetime.date.fromisoformat(earlier)
    b = datetime.date.fromisoformat(later)
    return (b - a).days


_CMP = re.compile(
    r"(?P<left>[A-Za-z_][A-Za-z0-9_.]*(?:\[[\"'][^\"']+[\"']\])?)"
    r"\s*(?P<op><=|>=|<|>)\s*"
    r"(?P<right>[A-Za-z_][A-Za-z0-9_.]*(?:\[[\"'][^\"']+[\"']\])?)")
_FIELD = re.compile(r"(?:\.|\[[\"'])(%s)\b" % "|".join(DATE_NAMES))


def probe_string_order_sites(sources):
    """Find comparisons of a date-shaped field that were not parsed first.

    ``sources`` maps a file name to its text. A site is reported when a
    comparison operand reads a :data:`DATE_NAMES` field, the enclosing line
    contains no ``fromisoformat``/``strptime``/``is_calendar_date``, and the
    line is an ``if``/``elif``/``while`` or a boolean assignment - the shapes
    where a comparison decides something. Type hints, ``->`` arrows, shifts and
    ``struct.unpack`` are excluded because they order bytes or describe shapes,
    not dates.

    That is not proof of a defect: a normalized date compares fine as a string.
    But every site it names is one a reader has to justify, and a field that is
    formatted as text somewhere upstream is exactly how #293's holes opened.
    """
    hits = []
    for name, text in sources:
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if "->" in stripped or "unpack" in stripped or ">>" in stripped or "<<" in stripped:
                continue
            if not any(k in stripped for k in ("if ", "elif ", "while ", "= ")):
                continue
            match = _CMP.search(stripped)
            if not match:
                continue
            if any(k in line for k in ("fromisoformat", "strptime", "is_calendar_date")):
                continue
            left, right = match.group("left"), match.group("right")
            found = _FIELD.findall(left) + _FIELD.findall(right)
            word = re.compile(r"\b(%s)\b" % "|".join(DATE_NAMES))
            bare = word.findall(left) + word.findall(right)
            if not found and not bare:
                continue
            hits.append({"file": name, "line": lineno, "op": match.group("op"),
                         "code": stripped[:120], "fields": sorted(set(found + bare))})
    return hits
