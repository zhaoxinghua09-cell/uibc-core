"""Reconcile the manifest's human-readable expectation with its accept/refuse side.

The manifest records the side of a case in machine-readable fields: `expect`,
`expected_checks`, and `expected_result`. It also records an `expectation`
prose label that readers use to understand the case. The other reconciliations
do not compare that prose with the machine-readable side; an accepted case could
therefore be labeled `FAIL`, or a mutated case could be labeled "must be
accepted", while the runner still branches on `expect`.

This module checks the prose label against the case's declared side:

* every `expectation` is non-empty;
* an accepted case (`expect == "accept"`) uses the accepted prose label;
* a refused case uses a refused/non-pass label from the recorded vocabulary.

The check reads the label only for direction. It does not judge whether the
`why` explanation accurately describes the package.

Controls on a synthetic manifest: an accepted case whose expectation is `FAIL`,
a refused case whose expectation says it must be accepted, a blank expectation,
and an outside-vocabulary refused label are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]

ACCEPT = "accept"
ACCEPT_EXPECTATIONS = {"must be accepted"}
REFUSE_EXPECTATIONS = {"FAIL", "NOT_PASS"}


def _is_accepted(case: dict) -> bool:
    return case.get("expect") == ACCEPT


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    manifest = manifest if manifest is not None else _manifest(root)
    cases = manifest.get("cases") or []
    checks: list[Check] = []

    blank: list[str] = []
    for case in cases:
        cid = str(case.get("id", "?"))
        if not str(case.get("expectation", "")).strip():
            blank.append(cid)
    checks.append(Check("manifest:expectation-nonempty", PASS if not blank else FAIL,
                        "expectation labels are non-empty%s" % (
                            "; missing: " + ", ".join(blank) if blank else "")))

    mismatched: list[str] = []
    for case in cases:
        cid = str(case.get("id", "?"))
        accepted = _is_accepted(case)
        text = str(case.get("expectation", "")).strip()
        wanted = ACCEPT_EXPECTATIONS if accepted else REFUSE_EXPECTATIONS
        if text not in wanted:
            mismatched.append("%s (%s, expected one of %s)" % (
                cid, text, sorted(wanted)))

    checks.append(Check("manifest:expectation-direction", PASS if not mismatched else FAIL,
                        "prose expectation agrees with the accept/refuse side%s" % (
                            "; " + "; ".join(mismatched) if mismatched else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    verdict, _ = audit(root, manifest)
    return json.dumps(
        {"cases": len(manifest.get("cases") or []), "verdict": verdict}, sort_keys=True)
