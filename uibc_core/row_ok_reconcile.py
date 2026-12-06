"""Reconcile each row's `ok` flag with the verdict, expected codes, and reported codes.

The runner's per-case `ok` is not "the row is not FAIL": it means the case was
handled the way its expected answer requires. For an accepted case that means the
verdict is not FAIL and no failure code was reported; for a refused case it means
the runner did refuse and named at least one expected check. Earlier gates check
the verdict, expected list, reported list, and refused flag separately, but
nothing recomputed the row's own `ok` from those facts. A row could therefore be
marked `ok: true` after a refused-but-unreasoned case, or `ok: false` after a
correct accepted case, while the other fields still looked tidy.

This module joins rows to manifest cases on id and recomputes the expected `ok`:

* accepted cases (empty `expected_checks`): `ok` requires verdict != FAIL and an
  empty reported failure set;
* refused cases: `ok` requires a FAIL/INCONCLUSIVE verdict and at least one
  reported code that intersects the expected checks.

Controls on a synthetic envelope: an accepted row marked not ok although it
passed, a refused row marked not ok although it refused and named an expected
code, and a stranger id are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.answer_schema import run_envelope
from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]

REFUSED_VERDICTS = {"FAIL", "INCONCLUSIVE"}


def _expected_ok(row: dict, expected: list[str]) -> bool:
    reported = set(row.get("reported") or [])
    if not expected:
        return row.get("verdict") != "FAIL" and not reported
    verdict = row.get("verdict")
    return verdict in REFUSED_VERDICTS and bool(reported & set(expected))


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

    non_boolean: list[str] = []
    mismatches: list[str] = []
    for row in rows:
        rid = str(row.get("id", ""))
        if rid not in cases:
            continue
        if not isinstance(row.get("ok"), bool):
            non_boolean.append(rid)
            continue
        expected = cases[rid].get("expected_checks") or []
        expected_ok = _expected_ok(row, expected)
        if bool(row["ok"]) != expected_ok:
            mismatches.append("%s (row ok=%s, expected ok=%s)" % (rid, row["ok"], expected_ok))

    checks.append(Check("row:ok-boolean", PASS if not non_boolean else FAIL,
                        "every row ok flag is a boolean%s" % (
                            "; bad: " + ", ".join(non_boolean) if non_boolean else "")))
    checks.append(Check("row:ok-agrees-facts", PASS if not mismatches else FAIL,
                        "row ok agrees with verdict, expected, and reported codes%s" % (
                            "; " + "; ".join(mismatches) if mismatches else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
