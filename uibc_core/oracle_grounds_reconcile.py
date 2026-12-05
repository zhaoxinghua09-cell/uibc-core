"""Reconcile oracle grounds records with expected cases and the shipped basis table.

`conformance/oracle/grounds.json` records which check each rejected oracle case
rests on, together with an accountable basis class. Earlier oracle audits join
grounds to expected first failures and verify quoted clauses against vendored
drafts, but they do not expose a reusable reconciliation axis for duplicate
ground records, unknown check ids, basis vocabulary, clause-field conditions,
or agreement with `uibc_core.basis.BASIS`.

This module checks:

* each ground case appears once and joins to an expected case;
* each ground check joins to the evidence index and agrees with the expected
  first-fail check;
* each basis label is one of `draft_mandated`, `borrowed_idea`, `own_choice`;
* a `draft_mandated` record carries source, section, and quote; other records
  do not claim a quoted clause;
* the ground basis agrees with the shipped basis table for that check.

It does not verify that the vendored draft actually says the quoted clause,
that the package reaches the check, or that the external source has not been
edited after vendoring.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.basis import BASIS
from uibc_core.coverage_title_reconcile import parse_index
from uibc_core.oracle_expected_reconcile import EXPECTED, GROUNDS, INDEX
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

BASES = {"draft_mandated", "borrowed_idea", "own_choice"}
BASIS_CLASS = {"direct": "draft_mandated", "related": "borrowed_idea",
               "none": "own_choice"}


def _load(root: pathlib.Path) -> tuple[list[dict], list[dict], dict[str, str]]:
    root = pathlib.Path(root)
    expected = json.loads((root / EXPECTED).read_text(encoding="utf-8"))["cases"]
    grounds = json.loads((root / GROUNDS).read_text(encoding="utf-8"))["cases"]
    index = parse_index((root / INDEX).read_text(encoding="utf-8"))
    return expected, grounds, index


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def audit(root: pathlib.Path, expected: list[dict] | None = None,
          grounds: list[dict] | None = None,
          index: dict[str, str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None or grounds is None or index is None:
            expected, grounds, index = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    expected_by_case = {str(x.get("case", "")): x for x in expected}

    case_ids = [str(x.get("case", "")) for x in grounds]
    duplicates = sorted({cid for cid in case_ids if case_ids.count(cid) > 1 and cid})
    outside = sorted(set(case_ids) - set(expected_by_case))

    unknown_check: list[str] = []
    check_mismatch: list[str] = []
    bad_basis: list[str] = []
    clause_problem: list[str] = []
    basis_mismatch: list[str] = []

    for row in grounds:
        cid = str(row.get("case", ""))
        check = str(row.get("check", ""))
        basis = str(row.get("basis", ""))

        if check and check not in index:
            unknown_check.append("%s (%s)" % (cid, check))

        if cid in expected_by_case:
            want = str(expected_by_case[cid].get("expected_first_fail", ""))
            if check != want:
                check_mismatch.append("%s (ground %s, expected %s)" % (cid, check, want))

        if basis not in BASES:
            bad_basis.append("%s (%r)" % (cid, basis))

        if basis == "draft_mandated":
            missing = [field for field in ("clause_source", "clause_section", "clause_quote")
                       if not _nonempty(row.get(field))]
            if missing:
                clause_problem.append("%s missing %s" % (cid, ", ".join(missing)))
        elif _nonempty(row.get("clause_quote")):
            clause_problem.append("%s non-draft basis carries a clause quote" % cid)

        if check in BASIS:
            want_basis = BASIS_CLASS[BASIS[check]["class"]]
            if basis != want_basis:
                basis_mismatch.append("%s (%s: ground %s, table %s)" %
                                      (cid, check, basis, want_basis))

    checks = [
        Check("grounds:cases-unique", PASS if not duplicates else FAIL,
              "ground case ids are unique%s" % (
                  "; duplicates: " + ", ".join(duplicates) if duplicates else "")),
        Check("grounds:cases-join-expected", PASS if not outside else FAIL,
              "ground cases join to expected cases%s" % (
                  "; outside: " + ", ".join(outside) if outside else "")),
        Check("grounds:check-known", PASS if not unknown_check else FAIL,
              "ground checks join to the evidence index%s" % (
                  "; " + ", ".join(unknown_check) if unknown_check else "")),
        Check("grounds:check-matches-expected", PASS if not check_mismatch else FAIL,
              "ground checks agree with expected first fails%s" % (
                  "; " + "; ".join(check_mismatch) if check_mismatch else "")),
        Check("grounds:basis-vocabulary", PASS if not bad_basis else FAIL,
              "basis labels use the declared vocabulary%s" % (
                  "; " + ", ".join(bad_basis) if bad_basis else "")),
        Check("grounds:clause-fields-conditional", PASS if not clause_problem else FAIL,
              "draft-mandated records carry clause fields; others do not quote one%s" % (
                  "; " + "; ".join(clause_problem) if clause_problem else "")),
        Check("grounds:basis-matches-table", PASS if not basis_mismatch else FAIL,
              "ground basis agrees with the shipped basis table%s" % (
                  "; " + "; ".join(basis_mismatch) if basis_mismatch else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected, grounds, _ = _load(root)
    verdict, _ = audit(root, expected, grounds)
    counts = {basis: 0 for basis in sorted(BASES)}
    for row in grounds:
        basis = str(row.get("basis", ""))
        if basis in counts:
            counts[basis] += 1
    return json.dumps({"expected": len(expected), "grounds": len(grounds),
                       **counts, "verdict": verdict}, sort_keys=True)
