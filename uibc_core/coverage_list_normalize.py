"""List hygiene for case and oracle-case tokens in the coverage table.

Set-level audits already reconcile coverage rows against the manifest, runner
emissions, and oracle grounds. A list can still carry a duplicate case id or an
empty token without changing those sets. Those defects can pad a count, confuse a
diff, or later hide a real missing case. The existing code-list hygiene module
covers manifest `expected_checks` and runner row `expected`/`reported`; this one
applies the same precondition to the coverage source tables.

It audits:

* each main check's `cases` and `oracle_cases`;
* each `uncovered` entry's `oracle_cases`;
* each `also_covered_by_oracle` entry's `oracle_cases`.

Every token must be a non-empty string, and no token may repeat within the same
list. Vocabulary membership, set equality, and oracle grounding remain the
existing coverage audits; this module does not decide whether a case belongs to
a check.

Controls on a synthetic coverage table: a duplicated corpus case, an empty
oracle token, a duplicated uncovered oracle case, and an empty also-covered
oracle token are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

COVERAGE = "conformance/coverage.json"


def _bad_tokens(tokens: list) -> list[str]:
    bad: list[str] = []
    seen: set[str] = set()
    for token in tokens or []:
        if not isinstance(token, str) or not token.strip():
            bad.append(repr(token))
            continue
        if token in seen:
            bad.append("duplicate %s" % token)
        seen.add(token)
    return bad


def _load(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / COVERAGE).read_text(encoding="utf-8"))


def audit(root: pathlib.Path, coverage: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        coverage = coverage if coverage is not None else _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("coverage:readable", UNKNOWN, str(exc))]

    main_rows = coverage.get("checks") or []
    uncovered_rows = coverage.get("uncovered") or []
    also_rows = coverage.get("also_covered_by_oracle") or []

    main_cases: list[str] = []
    main_oracle: list[str] = []
    for row in main_rows:
        cid = str(row.get("id", "?"))
        for bad in _bad_tokens(row.get("cases") or []):
            main_cases.append("%s: %s" % (cid, bad))
        for bad in _bad_tokens(row.get("oracle_cases") or []):
            main_oracle.append("%s: %s" % (cid, bad))

    uncovered_oracle: list[str] = []
    for row in uncovered_rows:
        cid = str(row.get("id", "?"))
        for bad in _bad_tokens(row.get("oracle_cases") or []):
            uncovered_oracle.append("%s: %s" % (cid, bad))

    also_oracle: list[str] = []
    for row in also_rows:
        cid = str(row.get("id", "?"))
        for bad in _bad_tokens(row.get("oracle_cases") or []):
            also_oracle.append("%s: %s" % (cid, bad))

    checks = [
        Check("main:cases-shape", PASS if not main_cases else FAIL,
              "main cases are unique nonempty strings%s" % (
                  "; " + "; ".join(main_cases) if main_cases else "")),
        Check("main:oracle-cases-shape", PASS if not main_oracle else FAIL,
              "main oracle_cases are unique nonempty strings%s" % (
                  "; " + "; ".join(main_oracle) if main_oracle else "")),
        Check("uncovered:oracle-cases-shape", PASS if not uncovered_oracle else FAIL,
              "uncovered oracle_cases are unique nonempty strings%s" % (
                  "; " + "; ".join(uncovered_oracle) if uncovered_oracle else "")),
        Check("also:oracle-cases-shape", PASS if not also_oracle else FAIL,
              "also-covered oracle_cases are unique nonempty strings%s" % (
                  "; " + "; ".join(also_oracle) if also_oracle else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    coverage = _load(root)
    verdict, _ = audit(root, coverage)
    cases = sum(len(r.get("cases") or []) for r in coverage.get("checks") or [])
    oracle = sum(len(r.get("oracle_cases") or []) for r in coverage.get("checks") or [])
    return json.dumps({"checks": len(coverage.get("checks") or []),
                       "cases": cases, "oracle_cases": oracle,
                       "verdict": verdict}, sort_keys=True)
