"""Reconcile each row's diagnostic note with the verdict and reported codes.

The runner writes a short note only when a row needs an explanation: a correct
accepted package that was refused, a refused case that did not name an expected
check, or a broken case that was not refused. Earlier gates check the verdict,
expected list, reported list, refused flag, and `ok` flag separately, but nothing
recomputed the row's own `note` from those facts. A note could therefore be
missing, carry the wrong explanation, or be present on an otherwise clean row
while the other fields still looked tidy.

This module joins rows to manifest cases on id and recomputes the expected note:

* accepted cases: an empty reported set and a non-FAIL verdict leave the note
  empty; otherwise the note says the package was refused although it was correct;
* refused cases: a FAIL/INCONCLUSIVE verdict that names an expected check leaves
  the note empty; a refused case without a named expected check says so; a
  non-refused broken case says it was not refused.

Controls on a synthetic envelope: an accepted row carrying a nonempty note, a
refused-but-unreasoned row missing its note, a non-refused broken row with the
wrong note, and a stranger id are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.answer_schema import run_envelope
from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]

REFUSED_VERDICTS = {"FAIL", "INCONCLUSIVE"}
NOTE_ACCEPTED_REFUSED = "refused a package that is correct"
NOTE_REFUSED_UNNAMED = "refused but did not name an expected check"
NOTE_NOT_REFUSED = "did not refuse a package that is broken"


def _expected_note(row: dict, expected: list[str]) -> str:
    reported = set(row.get("reported") or [])
    if not expected:
        ok = row.get("verdict") != "FAIL" and not reported
        return "" if ok else NOTE_ACCEPTED_REFUSED
    refused = row.get("verdict") in REFUSED_VERDICTS
    named = bool(reported & set(expected))
    if refused and named:
        return ""
    if refused:
        return NOTE_REFUSED_UNNAMED
    return NOTE_NOT_REFUSED


def audit(root: pathlib.Path, envelope: dict | None = None,
          manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    envelope = envelope if envelope is not None else run_envelope(root)
    manifest = manifest if manifest is not None else _manifest(root)

    rows = envelope.get("rows")
    if not isinstance(rows, list):
        return BLOCKED, [Check("envelope:rows-list", FAIL,
                              "rows is not a list; envelope keys: %s" % sorted(envelope.keys()))]

    cases = {str(c["id"]): c for c in manifest.get("cases", [])}
    checks: list[Check] = []

    stranger = sorted({str(r.get("id", "")) for r in rows} - set(cases))
    checks.append(Check("rows:ids-joinable", PASS if not stranger else FAIL,
                        "every row id joins to a manifest case%s" % (
                            "; strangers: " + ", ".join(stranger) if stranger else "")))

    non_string: list[str] = []
    mismatches: list[str] = []
    for row in rows:
        rid = str(row.get("id", ""))
        if rid not in cases:
            continue
        if not isinstance(row.get("note"), str):
            non_string.append(rid)
            continue
        expected = cases[rid].get("expected_checks") or []
        expected_note = _expected_note(row, expected)
        if row["note"] != expected_note:
            mismatches.append("%s (row note=%r, expected note=%r)" % (rid, row["note"], expected_note))

    checks.append(Check("row:note-string", PASS if not non_string else FAIL,
                        "every row note is a string%s" % (
                            "; bad: " + ", ".join(non_string) if non_string else "")))
    checks.append(Check("row:note-agrees-facts", PASS if not mismatches else FAIL,
                        "row note agrees with verdict, expected, and reported codes%s" % (
                            "; " + "; ".join(mismatches) if mismatches else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
