"""Reconcile each row's expected checks against the manifest, case by case.

The answer schema only checked that a row's `expected` is a list; it did not compare the
codes against what the manifest expects for that case. A runner could emit the wrong
expected code for a case, and the shape check would still pass. This module joins rows to
manifest cases on id and compares the expected-check sets case by case:

* every row id maps to a manifest case (no stranger, before the join);
* for each case, the row's `expected` set equals the manifest's `expected_checks` set -
  a missing expected code and an extra expected code are both named, per case.

Controls on a synthetic envelope: a row that drops an expected code, and a row that adds a
strange expected code, are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.answer_schema import run_envelope
from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]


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

    mismatches: list[str] = []
    compared = 0
    for row in rows:
        rid = str(row.get("id", ""))
        if rid not in cases:
            continue
        expected = {str(c) for c in (row.get("expected") or [])}
        wanted = {str(c) for c in (cases[rid].get("expected_checks") or [])}
        missing = sorted(wanted - expected)
        extra = sorted(expected - wanted)
        if missing or extra:
            parts = []
            if missing:
                parts.append("missing " + ", ".join(missing))
            if extra:
                parts.append("extra " + ", ".join(extra))
            mismatches.append("%s (%s)" % (rid, "; ".join(parts)))
        compared += 1

    checks.append(Check("expected:matches-manifest", PASS if not mismatches else FAIL,
                        "expected checks match the manifest for %d cases%s" % (
                            compared, "" if not mismatches else
                            "; " + "; ".join(mismatches))))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
