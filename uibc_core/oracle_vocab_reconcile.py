"""Reconcile oracle expected kind, mode, and verdict vocabulary.

`expected.json` labels each synthetic oracle case with a `kind` (accept,
reject, or reject-or-accept), a verification `mode` (strict or open), and an
`expected_verdict` (PASS or FAIL). Earlier audits join verdicts and first-fail
checks to grounds and the index, but they do not check that these labels stay
inside the declared vocabulary or that the accept/reject kind agrees with the
verdict and first-fail field.

This module checks:

* `kind`, `mode`, and `expected_verdict` use the declared vocabulary;
* an `accept` case is PASS without a first-fail check;
* a `reject` case is FAIL with a first-fail check;
* a `reject-or-accept` case agrees with either PASS/no-fail or FAIL/fail;
* PASS cases carry no first-fail and FAIL cases carry one.

It does not prove the package actually reaches the declared verdict; that
remains the replay verifier's responsibility.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.oracle_expected_reconcile import EXPECTED
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

KINDS = {"accept", "reject", "reject-or-accept"}
MODES = {"strict", "open"}
VERDICTS = {"PASS", "FAIL"}


def _load(root: pathlib.Path) -> list[dict]:
    root = pathlib.Path(root)
    return json.loads((root / EXPECTED).read_text(encoding="utf-8"))["cases"]


def audit(root: pathlib.Path, expected: list[dict] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None:
            expected = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    bad_kind: list[str] = []
    bad_mode: list[str] = []
    bad_verdict: list[str] = []
    kind_mismatch: list[str] = []
    verdict_field: list[str] = []

    for entry in expected:
        cid = str(entry.get("case", ""))
        kind = str(entry.get("kind", ""))
        mode = str(entry.get("mode", ""))
        verdict = str(entry.get("expected_verdict", ""))
        first_fail = entry.get("expected_first_fail")

        if kind not in KINDS:
            bad_kind.append("%s (%r)" % (cid, kind))
        if mode not in MODES:
            bad_mode.append("%s (%r)" % (cid, mode))
        if verdict not in VERDICTS:
            bad_verdict.append("%s (%r)" % (cid, verdict))

        if verdict == "PASS" and first_fail:
            verdict_field.append("%s (PASS carries first fail)" % cid)
        if verdict == "FAIL" and not first_fail:
            verdict_field.append("%s (FAIL lacks first fail)" % cid)

        if kind == "accept" and (verdict != "PASS" or first_fail):
            kind_mismatch.append("%s (accept must be PASS/no fail)" % cid)
        elif kind == "reject" and (verdict != "FAIL" or not first_fail):
            kind_mismatch.append("%s (reject must be FAIL/fail)" % cid)
        elif kind == "reject-or-accept" and verdict not in VERDICTS:
            kind_mismatch.append("%s (unknown verdict)" % cid)
        elif kind == "reject-or-accept" and ((verdict == "PASS") != (not first_fail)):
            kind_mismatch.append("%s (reject-or-accept verdict and first fail disagree)" % cid)

    checks = [
        Check("kind:vocabulary", PASS if not bad_kind else FAIL,
              "kind values use the declared vocabulary%s" % (
                  "; " + ", ".join(bad_kind) if bad_kind else "")),
        Check("mode:vocabulary", PASS if not bad_mode else FAIL,
              "mode values use strict/open%s" % (
                  "; " + ", ".join(bad_mode) if bad_mode else "")),
        Check("verdict:vocabulary", PASS if not bad_verdict else FAIL,
              "verdict values use PASS/FAIL%s" % (
                  "; " + ", ".join(bad_verdict) if bad_verdict else "")),
        Check("kind:verdict-alignment", PASS if not kind_mismatch else FAIL,
              "kind agrees with verdict and first-fail field%s" % (
                  "; " + "; ".join(kind_mismatch) if kind_mismatch else "")),
        Check("verdict:fail-field-consistency", PASS if not verdict_field else FAIL,
              "PASS cases lack first fail and FAIL cases carry one%s" % (
                  "; " + "; ".join(verdict_field) if verdict_field else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected = _load(root)
    verdict, _ = audit(root, expected)
    accepts = sum(x.get("kind") == "accept" for x in expected)
    rejects = sum(x.get("kind") == "reject" for x in expected)
    flexible = len(expected) - accepts - rejects
    return json.dumps({"cases": len(expected), "accept": accepts, "reject": rejects,
                       "reject_or_accept": flexible, "verdict": verdict}, sort_keys=True)
