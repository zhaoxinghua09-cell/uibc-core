"""Reconcile the coverage table with the manifest's expected-check declarations.

The manifest names, per case, the checks a correct verifier must report.
`conformance/coverage.json` turns that around: per check, it lists the cases
that exercise it. Existing audits compare the table against what the runner
actually emits, and compare its oracle cases against the oracle grounds; they
do not recompute the table's corpus case list from the manifest itself.

That leaves a source-to-table drift open: a coverage row could keep a case that
the manifest no longer expects for that check, or lose a case the manifest does
expect, while the emitted-code audit still sees some other case emitting the
same code. This module joins the two published sources before either side is
trusted:

* every case id named in a coverage row joins to a manifest case;
* for every check id, the coverage table's corpus cases equal exactly the
  manifest cases whose `expected_checks` declare that check;
* `totals.cases` agrees with the manifest case count.

The check counts declarations and table membership only. It does not verify
that a verifier emits the code, and it does not judge oracle-case coverage.

Controls on a synthetic manifest/coverage pair: a stranger case id, a missing
manifest-to-table case, and an extra table-only case are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "manifest_by_code", "summary"]

COVERAGE = "conformance/coverage.json"


def _coverage(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / COVERAGE).read_text(encoding="utf-8"))


def manifest_by_code(manifest: dict) -> dict[str, list[str]]:
    """Map each declared check to the manifest cases expecting it."""
    by_code: dict[str, list[str]] = {}
    for case in manifest.get("cases") or []:
        cid = str(case.get("id", ""))
        for code in case.get("expected_checks") or []:
            by_code.setdefault(str(code), []).append(cid)
    return {code: sorted(set(cases)) for code, cases in by_code.items()}


def coverage_by_code(coverage: dict) -> dict[str, list[str]]:
    """Map each coverage row to its declared corpus cases."""
    by_code: dict[str, list[str]] = {}
    for row in coverage.get("checks") or []:
        code = str(row.get("id", ""))
        by_code[code] = sorted(set(str(c) for c in (row.get("cases") or [])))
    return by_code


def compare(manifest: dict, coverage: dict) -> tuple[str, list[Check]]:
    manifest_ids = {str(c.get("id", "")) for c in manifest.get("cases") or []}
    want = manifest_by_code(manifest)
    have = coverage_by_code(coverage)
    checks: list[Check] = []

    named = sorted({case for cases in have.values() for case in cases} - manifest_ids)
    checks.append(Check("table:cases-joinable", PASS if not named else FAIL,
                        "every coverage case id joins to the manifest%s" % (
                            "; strangers: " + ", ".join(named) if named else "")))

    mismatches: list[str] = []
    for code in sorted(set(want) | set(have)):
        wanted = set(want.get(code, []))
        got = set(have.get(code, []))
        if wanted == got:
            continue
        missing = sorted(wanted - got)
        extra = sorted(got - wanted)
        parts = []
        if missing:
            parts.append("missing " + ", ".join(missing))
        if extra:
            parts.append("extra " + ", ".join(extra))
        mismatches.append("%s (%s)" % (code, "; ".join(parts)))

    checks.append(Check("table:cases-match-manifest", PASS if not mismatches else FAIL,
                        "coverage cases match manifest expected_checks%s" % (
                            "; " + "; ".join(mismatches) if mismatches else "")))

    totals = coverage.get("totals") or {}
    case_count = len(manifest.get("cases") or [])
    count_ok = totals.get("cases") == case_count
    checks.append(Check("totals:cases-agrees", PASS if count_ok else FAIL,
                        "coverage totals.cases %s the manifest count %d" % (
                            "agrees with" if count_ok else "does not match", case_count)))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def audit(root: pathlib.Path, manifest: dict | None = None,
          coverage: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        manifest = manifest if manifest is not None else _manifest(root)
        coverage = coverage if coverage is not None else _coverage(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    return compare(manifest, coverage)


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    coverage = _coverage(root)
    verdict, _ = audit(root, manifest, coverage)
    by_code = manifest_by_code(manifest)
    return json.dumps(
        {"cases": len(manifest.get("cases") or []),
         "declared_checks": len(by_code), "verdict": verdict}, sort_keys=True)
