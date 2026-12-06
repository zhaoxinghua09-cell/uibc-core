"""Reconcile emitted refusal codes against the manifest expectation, case by case.

The expected-check reconcile compares the row's `expected` list with the
manifest's `expected_checks`; the verdict reconcile compares the row verdict
with `expected_result`. Neither asks whether the emitted `reported` codes
actually serve that expectation. A refused case could fail without naming any
code the manifest expects, or an accepted case could carry a refusal code, and
the earlier checks would still pass.

This module joins rows to manifest cases on id and compares the emitted codes:

* every row id joins to a manifest case (no stranger before the join);
* a case with non-empty `expected_checks` must report at least one of those
  expected codes;
* a case with no expected checks must report no refusal code at all.

The check requires an intersection for refused cases; it does not claim the
reported list must be a subset of the expected list, because a verifier may
legitimately name an additional diagnosis.

Controls on a synthetic envelope: a refused case that reports no expected code,
and an accepted case that reports a refusal code, are each named.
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

    missed: list[str] = []
    refused_accept: list[str] = []
    compared = 0
    for row in rows:
        rid = str(row.get("id", ""))
        if rid not in cases:
            continue
        expected = {str(c) for c in (cases[rid].get("expected_checks") or [])}
        reported = {str(c) for c in (row.get("reported") or [])}
        compared += 1
        if expected:
            if not (reported & expected):
                missed.append("%s (reported %s, expected %s)" % (
                    rid, sorted(reported), sorted(expected)))
        elif reported:
            refused_accept.append("%s (reported %s)" % (rid, sorted(reported)))

    checks.append(Check("refuse:hits-expected", PASS if not missed else FAIL,
                        "refused cases report at least one expected code for %d cases%s" % (
                            compared, "" if not missed else "; " + "; ".join(missed))))
    checks.append(Check("accept:reports-none", PASS if not refused_accept else FAIL,
                        "accepted cases report no refusal code%s" % (
                            "; " + "; ".join(refused_accept) if refused_accept else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
