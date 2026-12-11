"""Reconcile the coverage table's corpus-uncovered list with its main rows.

`conformance/coverage.json` separates checks that have a corpus case from those
that do not. The main `checks` rows carry the per-check `cases` and
`oracle_cases`; the `uncovered` list repeats the corpus-uncovered rows with a
human reason; `also_covered_by_oracle` repeats those rows' oracle coverage;
and `totals.uncovered` records the count. Existing audits compare the main
table against the manifest cases and against the runner's emitted codes, but
none reconciles these secondary copies back to the main rows.

That leaves a source-to-table drift open: an empty-case check could stay out of
the `uncovered` list, an uncovered entry could keep an old title or oracle case,
or the also-covered/oracle copy and the total could name a different set, while
the emitted-code audit still sees another row carrying the same code.

This module joins the published coverage sources before either copy is trusted:

* every `uncovered` and `also_covered_by_oracle` id joins to a main check;
* the main checks with an empty corpus-case list equal exactly the `uncovered`
  ids;
* each uncovered entry's title and oracle-case set agree with its main row;
* each also-covered oracle copy agrees with the same main row;
* `totals.uncovered` agrees with both derived sets.

The check reconciles declarations and membership only. It does not verify
that an oracle case really exercises the check, and it does not judge whether
the reason text is complete.

Controls on a synthetic coverage table: a missing uncovered entry, an extra
uncovered id, a title mismatch, an oracle-case mismatch, an also-covered
mismatch, and an uncovered-total drift are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "summary"]

COVERAGE = "conformance/coverage.json"


def _coverage(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / COVERAGE).read_text(encoding="utf-8"))


def _by_id(rows: list[dict]) -> dict[str, dict]:
    return {str(row.get("id", "")): row for row in rows if isinstance(row, dict)}


def _cases(row: dict) -> set[str]:
    return {str(c) for c in (row.get("cases") or [])}


def _oracle_cases(row: dict) -> set[str]:
    return {str(c) for c in (row.get("oracle_cases") or [])}


def compare(coverage: dict) -> tuple[str, list[Check]]:
    main_rows = coverage.get("checks") or []
    uncovered_rows = coverage.get("uncovered") or []
    also_rows = coverage.get("also_covered_by_oracle") or []
    totals = coverage.get("totals") or {}

    main = _by_id(main_rows)
    uncovered = _by_id(uncovered_rows)
    also = _by_id(also_rows)
    checks: list[Check] = []

    def _duplicates(rows: list[dict]) -> set[str]:
        seen: dict[str, int] = {}
        for row in rows:
            cid = str(row.get("id", ""))
            if cid:
                seen[cid] = seen.get(cid, 0) + 1
        return {cid for cid, count in seen.items() if count > 1}

    duplicates = sorted(_duplicates(main_rows) | _duplicates(uncovered_rows) | _duplicates(also_rows))
    main_ids = set(main)
    stranger_uncovered = sorted(set(uncovered) - main_ids)
    stranger_also = sorted(set(also) - main_ids)
    checks.append(Check(
        "ids:unique", PASS if not duplicates else FAIL,
        "check ids are unique in every coverage list%s" % (
            "; duplicates: " + ", ".join(duplicates) if duplicates else "")))
    checks.append(Check(
        "uncovered:ids-joinable", PASS if not stranger_uncovered and not stranger_also else FAIL,
        "uncovered and also-covered ids join to main checks%s%s" % (
            "; uncovered strangers: " + ", ".join(stranger_uncovered) if stranger_uncovered else "",
            "; also-covered strangers: " + ", ".join(stranger_also) if stranger_also else "")))

    empty_cases = sorted(cid for cid, row in main.items() if not _cases(row))
    uncovered_ids = sorted(uncovered)
    missing = sorted(set(empty_cases) - set(uncovered_ids))
    extra = sorted(set(uncovered_ids) - set(empty_cases))
    checks.append(Check(
        "uncovered:set-matches-empty-cases", PASS if not missing and not extra else FAIL,
        "uncovered list matches main checks with no corpus case%s%s" % (
            "; missing: " + ", ".join(missing) if missing else "",
            "; extra: " + ", ".join(extra) if extra else "")))

    title_mismatch: list[str] = []
    oracle_mismatch: list[str] = []
    blank_reason: list[str] = []
    for cid in empty_cases:
        entry = uncovered.get(cid)
        if entry is None:
            continue
        main_row = main[cid]
        if str(entry.get("title", "")) != str(main_row.get("title", "")):
            title_mismatch.append(
                "%s (main %r, uncovered %r)" % (cid, main_row.get("title"), entry.get("title")))
        if _oracle_cases(entry) != _oracle_cases(main_row):
            oracle_mismatch.append(
                "%s (main %s, uncovered %s)" % (
                    cid, sorted(_oracle_cases(main_row)), sorted(_oracle_cases(entry))))
        if not str(entry.get("reason", "")).strip():
            blank_reason.append(cid)
    checks.append(Check(
        "uncovered:title-agrees", PASS if not title_mismatch else FAIL,
        "uncovered titles match the main check rows%s" % (
            "; " + "; ".join(title_mismatch) if title_mismatch else "")))
    checks.append(Check(
        "uncovered:oracle-cases-agree", PASS if not oracle_mismatch else FAIL,
        "uncovered oracle cases match the main check rows%s" % (
            "; " + "; ".join(oracle_mismatch) if oracle_mismatch else "")))
    checks.append(Check(
        "uncovered:reason-present", PASS if not blank_reason else FAIL,
        "every uncovered entry carries a non-empty reason%s" % (
            "; missing: " + ", ".join(blank_reason) if blank_reason else "")))

    # also_covered_by_oracle is the uncovered rows that HAVE an oracle case,
    # not every uncovered row: S20 has neither a corpus case nor an oracle
    # one (its cases are verifier-side, conformance/key-lifecycle/), and
    # demanding an also-covered copy of it would invent oracle coverage.
    empty_with_oracle = sorted(cid for cid in empty_cases if _oracle_cases(main[cid]))
    also_mismatch: list[str] = []
    for cid in empty_with_oracle:
        entry = also.get(cid)
        if entry is None:
            continue
        if _oracle_cases(entry) != _oracle_cases(main[cid]):
            also_mismatch.append(
                "%s (main %s, also-covered %s)" % (
                    cid, sorted(_oracle_cases(main[cid])), sorted(_oracle_cases(entry))))
    missing_also = sorted(set(empty_with_oracle) - set(also))
    extra_also = sorted(set(also) - set(empty_with_oracle))
    if missing_also:
        also_mismatch.append("missing: " + ", ".join(missing_also))
    if extra_also:
        also_mismatch.append("extra: " + ", ".join(extra_also))
    checks.append(Check(
        "also-oracle:matches-uncovered", PASS if not also_mismatch else FAIL,
        "also-covered oracle copies match uncovered main rows%s" % (
            "; " + "; ".join(also_mismatch) if also_mismatch else "")))

    claimed = totals.get("uncovered")
    count_ok = claimed == len(empty_cases) == len(uncovered_ids)
    checks.append(Check(
        "totals:uncovered-agrees", PASS if count_ok else FAIL,
        "totals.uncovered %s the %d empty-case main checks and %d uncovered entries" % (
            "agrees with" if count_ok else "does not match", len(empty_cases), len(uncovered_ids))))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def audit(root: pathlib.Path, coverage: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        coverage = coverage if coverage is not None else _coverage(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("coverage:readable", UNKNOWN, str(exc))]
    return compare(coverage)


def summary(root: pathlib.Path) -> str:
    coverage = _coverage(root)
    verdict, _ = audit(root, coverage)
    empty = [str(r.get("id", "")) for r in coverage.get("checks") or []
             if not (r.get("cases") or [])]
    return json.dumps({"checks": len(coverage.get("checks") or []),
                       "uncovered": len(empty), "verdict": verdict}, sort_keys=True)
