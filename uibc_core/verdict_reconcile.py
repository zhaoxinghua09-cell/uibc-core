"""Reconcile each answer row's verdict with the manifest's expected result.

The answer schema checks that a row's verdict is one of PASS / FAIL /
INCONCLUSIVE, and the expected-check reconcile compares expected codes. Neither
compares the emitted verdict with the result recorded for that case in the
manifest. A runner could label an accepted package FAIL or a mutated package
PASS while every reported/expected code still looked plausible; the shape and
expected-code checks would stay green.

This module joins rows to manifest cases on id and compares:

* every row id joins to a manifest case (no stranger before the join);
* every manifest `expected_result` is in the three-value verdict vocabulary;
* for each joined case, the row verdict equals the manifest `expected_result`;
  a disagreement is named per case with both values.

Controls on a synthetic envelope: a row whose verdict was flipped away from the
manifest result must be named, as must a stranger id and an outside-vocabulary
manifest expected result.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.answer_schema import ALLOWED_VERDICTS, run_envelope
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

    bad_expected = sorted(
        cid for cid, case in cases.items()
        if case.get("expected_result") not in ALLOWED_VERDICTS)
    checks.append(Check("expected-result:vocabulary", PASS if not bad_expected else FAIL,
                        "manifest expected results are in PASS/FAIL/INCONCLUSIVE%s" % (
                            "; outside: " + ", ".join(bad_expected) if bad_expected else "")))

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
        wanted = cases[rid].get("expected_result")
        got = row.get("verdict")
        compared += 1
        if got != wanted:
            mismatches.append("%s (manifest %s, row %s)" % (rid, wanted, got))

    checks.append(Check("verdict:matches-manifest", PASS if not mismatches else FAIL,
                        "row verdict matches the manifest expected result for %d cases%s" % (
                            compared, "" if not mismatches else
                            "; " + "; ".join(mismatches))))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
