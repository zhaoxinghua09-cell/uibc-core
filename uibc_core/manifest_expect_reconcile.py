"""Reconcile the manifest's accept/refuse declaration with its check list and expected verdict.

The manifest says whether a case should be accepted in two redundant ways: the
`expect` field and the `expected_checks` / `expected_result` pair. The runner
branches on `expect == "accept"`; the row-level `ok` reconciliation classifies
a case as accepted when `expected_checks` is empty. If those declarations
disagree, the runner and the downstream audit can put the same case on
different sides while every individual shape check still passes.

This module joins the declarations inside the manifest itself:

* `expect` must be absent/refuse or the literal `"accept"`;
* an accepted case must have an empty expected-check list and a `PASS` or
  `INCONCLUSIVE` expected result;
* a refused case must have a nonempty expected-check list and a `FAIL` or
  `INCONCLUSIVE` expected result.

Controls on a synthetic manifest: an accepted case carrying expected checks,
a refused case with an empty check list, an accepted case marked `FAIL`, and
an out-of-vocabulary `expect` value are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]

ACCEPT = "accept"
ACCEPT_RESULTS = {"PASS", "INCONCLUSIVE"}
REFUSE_RESULTS = {"FAIL", "INCONCLUSIVE"}


def _is_accepted(case: dict) -> bool:
    return case.get("expect") == ACCEPT


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    manifest = manifest if manifest is not None else _manifest(root)
    cases = manifest.get("cases") or []
    checks: list[Check] = []

    bad_expect = [
        "%s=%r" % (c.get("id", "?"), c.get("expect"))
        for c in cases if c.get("expect") is not None and c.get("expect") != ACCEPT
    ]
    checks.append(Check("manifest:expect-vocabulary", PASS if not bad_expect else FAIL,
                        "expect is absent/refuse or 'accept'%s" % (
                            "; outside: " + ", ".join(bad_expect) if bad_expect else "")))

    check_mismatch: list[str] = []
    result_mismatch: list[str] = []
    for case in cases:
        cid = str(case.get("id", "?"))
        expected = case.get("expected_checks") or []
        result = case.get("expected_result")
        accepted = _is_accepted(case)
        if accepted and expected:
            check_mismatch.append("%s (accept but expects %s)" % (cid, ",".join(expected)))
        elif not accepted and not expected:
            check_mismatch.append("%s (refuse but has no expected check)" % cid)
        if accepted and result not in ACCEPT_RESULTS:
            result_mismatch.append("%s (accept but expected_result=%r)" % (cid, result))
        elif not accepted and result not in REFUSE_RESULTS:
            result_mismatch.append("%s (refuse but expected_result=%r)" % (cid, result))

    checks.append(Check("manifest:expect-agrees-checks", PASS if not check_mismatch else FAIL,
                        "accept cases have no expected checks; refuse cases name one%s" % (
                            "; " + "; ".join(check_mismatch) if check_mismatch else "")))
    checks.append(Check("manifest:expect-agrees-result", PASS if not result_mismatch else FAIL,
                        "expected_result agrees with the accept/refuse declaration%s" % (
                            "; " + "; ".join(result_mismatch) if result_mismatch else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    verdict, _ = audit(root, manifest)
    return json.dumps(
        {"cases": len(manifest.get("cases") or []), "verdict": verdict}, sort_keys=True)
