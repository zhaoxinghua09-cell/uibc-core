"""Normalization hygiene for expected and reported reason-code lists.

Set-level reconciliation compares expected and reported codes as sets: missing
codes, extra codes, and declared/undeclared codes are all already covered. A
list can still carry a duplicate token or an empty string without changing
those sets. Those defects can pad a summary, confuse a diff, or later hide a
real missing code. This module audits list hygiene before the set comparisons
matter:

* every manifest `expected_checks` entry is a nonempty string and appears once
  within that case;
* every row `expected` entry is a nonempty string and appears once;
* every row `reported` entry is a nonempty string and appears once.

Declared-code vocabulary and set equality remain the existing gates; this one
does not decide whether a code is declared or whether the row hit the right
expected set.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.answer_schema import run_envelope
from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]


def _bad_tokens(codes: list) -> list[str]:
    bad: list[str] = []
    seen: set[str] = set()
    for code in codes or []:
        if not isinstance(code, str) or not code.strip():
            bad.append(repr(code))
            continue
        if code in seen:
            bad.append("duplicate %s" % code)
        seen.add(code)
    return bad


def audit(root: pathlib.Path, envelope: dict | None = None,
          manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    envelope = envelope if envelope is not None else run_envelope(root)
    manifest = manifest if manifest is not None else _manifest(root)

    rows = envelope.get("rows")
    if not isinstance(rows, list):
        return BLOCKED, [Check("envelope:rows-list", FAIL,
                              "rows is not a list; envelope keys: %s" % sorted(envelope.keys()))]

    manifest_bad: list[str] = []
    for case in manifest.get("cases", []):
        cid = str(case.get("id", "?"))
        for bad in _bad_tokens(case.get("expected_checks") or []):
            manifest_bad.append("%s: %s" % (cid, bad))

    expected_bad: list[str] = []
    reported_bad: list[str] = []
    for row in rows:
        rid = str(row.get("id", "?"))
        for bad in _bad_tokens(row.get("expected") or []):
            expected_bad.append("%s: %s" % (rid, bad))
        for bad in _bad_tokens(row.get("reported") or []):
            reported_bad.append("%s: %s" % (rid, bad))

    checks = [
        Check("manifest:expected-codes-shape", PASS if not manifest_bad else FAIL,
              "manifest expected_checks are unique nonempty strings%s" % (
                  "; " + "; ".join(manifest_bad) if manifest_bad else "")),
        Check("rows:expected-codes-shape", PASS if not expected_bad else FAIL,
              "row expected lists are unique nonempty strings%s" % (
                  "; " + "; ".join(expected_bad) if expected_bad else "")),
        Check("rows:reported-codes-shape", PASS if not reported_bad else FAIL,
              "row reported lists are unique nonempty strings%s" % (
                  "; " + "; ".join(reported_bad) if reported_bad else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
