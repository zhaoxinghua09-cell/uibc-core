"""Recompute the coverage table's arithmetic totals from its source rows.

Set-level audits reconcile coverage rows against manifest declarations, runner
emissions, oracle grounds, and secondary uncovered copies. A totals block can
still drift from those rows: a count may be left stale after a row is added,
removed, or marked covered, or an arithmetic relation such as
`covered + uncovered == checks` may stop holding while every individual row
still looks plausible.

This module recomputes each published total from the manifest, main coverage
rows, and oracle expected cases. It does not decide membership, verify that an
oracle case exercises the check, or judge the reason text for uncovered rows.

Checks:

* `totals.cases` agrees with the manifest case count;
* `totals.checks` agrees with the main row count;
* `totals.covered` agrees with rows that have at least one corpus case;
* `totals.uncovered` agrees with rows that have no corpus case;
* `covered + uncovered` agrees with `checks`;
* `totals.oracle_checks` agrees with rows that name at least one oracle case;
* `totals.oracle_cases` agrees with the oracle-case tokens named in main rows;
* `totals.oracle_cases_total` agrees with the oracle expected-case count.

Controls on a synthetic coverage/manifest/expected pair: stale covered,
uncovered, oracle-check, oracle-token, or oracle-total counts, and an
inconsistent covered/uncovered/checks relation are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "recompute", "summary"]

COVERAGE = "conformance/coverage.json"
ORACLE_EXPECTED = "conformance/oracle/expected.json"


def _coverage(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / COVERAGE).read_text(encoding="utf-8"))


def _expected(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / ORACLE_EXPECTED).read_text(encoding="utf-8"))


def recompute(manifest: dict, coverage: dict, expected: dict) -> dict:
    rows = coverage.get("checks") or []
    corpus_cases = len(manifest.get("cases") or [])
    covered = sum(1 for row in rows if row.get("cases"))
    uncovered = len(rows) - covered
    oracle_checks = sum(1 for row in rows if row.get("oracle_cases"))
    oracle_cases = sum(len(row.get("oracle_cases") or []) for row in rows)
    oracle_cases_total = len(expected.get("cases") or [])
    return {
        "cases": corpus_cases,
        "checks": len(rows),
        "covered": covered,
        "uncovered": uncovered,
        "oracle_checks": oracle_checks,
        "oracle_cases": oracle_cases,
        "oracle_cases_total": oracle_cases_total,
    }


def audit(root: pathlib.Path, manifest: dict | None = None,
          coverage: dict | None = None, expected: dict | None = None
          ) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        manifest = manifest if manifest is not None else _manifest(root)
        coverage = coverage if coverage is not None else _coverage(root)
        expected = expected if expected is not None else _expected(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    totals = coverage.get("totals") or {}
    want = recompute(manifest, coverage, expected)
    checks: list[Check] = []

    def compare(name: str, label: str, key: str) -> None:
        claimed = totals.get(key)
        actual = want[key]
        ok = claimed == actual
        checks.append(Check(name, PASS if ok else FAIL,
                            "%s: claimed %r, recomputed %d" % (label, claimed, actual)
                            if not ok else
                            "%s agrees with the recomputed row/source count" % label))

    compare("totals:cases-agrees", "cases", "cases")
    compare("totals:checks-agrees", "checks", "checks")
    compare("totals:covered-agrees", "covered", "covered")
    compare("totals:uncovered-agrees", "uncovered", "uncovered")

    claimed_covered = totals.get("covered")
    claimed_uncovered = totals.get("uncovered")
    claimed_checks = totals.get("checks")
    relation_ok = (
        isinstance(claimed_covered, int) and isinstance(claimed_uncovered, int)
        and isinstance(claimed_checks, int)
        and claimed_covered + claimed_uncovered == claimed_checks
    )
    checks.append(Check(
        "totals:covered-plus-uncovered", PASS if relation_ok else FAIL,
        "published covered + uncovered agrees with published checks%s" % (
            "" if relation_ok else
            ": %r + %r != %r" % (claimed_covered, claimed_uncovered, claimed_checks))))

    compare("totals:oracle-checks-agrees", "oracle_checks", "oracle_checks")
    compare("totals:oracle-cases-agrees", "oracle_cases", "oracle_cases")
    compare("totals:oracle-cases-total-agrees", "oracle_cases_total", "oracle_cases_total")

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    coverage = _coverage(root)
    expected = _expected(root)
    verdict, _ = audit(root, manifest, coverage, expected)
    return json.dumps({**recompute(manifest, coverage, expected), "verdict": verdict},
                      sort_keys=True)
