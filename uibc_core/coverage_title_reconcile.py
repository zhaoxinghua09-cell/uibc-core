"""Reconcile coverage check rows against the evidence index titles.

The evidence index (`docs/EVIDENCE-INDEX.md`) is the vocabulary that names each
S-number and its human-readable title. The coverage table turns those checks into
per-check case lists. Existing audits compare coverage rows to manifest
declarations, runner emissions, oracle grounds, and secondary copies; they do
not re-join the coverage rows to the index row that owns the title.

That leaves an id/title drift open: a coverage row could keep an S-id that the
index no longer names, show an old or translated title, or omit a non-excluded
index check while every row that remains still looks internally consistent.

This module checks:

* every coverage check id joins to an index row;
* every coverage title equals the index title for that id;
* every non-excluded index row has a coverage row;
* every excluded coverage id still joins to an index row.

It does not verify membership, oracle grounding, or the excluded reason text.

Controls on a synthetic index/coverage pair: a stray coverage id, a title
mismatch, a missing non-excluded index row, and a stray excluded id are each
named.
"""

from __future__ import annotations

import json
import pathlib
import re

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "parse_index", "summary"]

COVERAGE = "conformance/coverage.json"
INDEX = "docs/EVIDENCE-INDEX.md"
ROW = re.compile(r"\|\s*(S\d+)\s*\|\s*([^|]+?)\s*\|")


def parse_index(text: str) -> dict[str, str]:
    return {m.group(1): m.group(2).strip() for m in ROW.finditer(text)}


def _load(root: pathlib.Path) -> tuple[dict, dict[str, str]]:
    root = pathlib.Path(root)
    coverage = json.loads((root / COVERAGE).read_text(encoding="utf-8"))
    index = parse_index((root / INDEX).read_text(encoding="utf-8"))
    return coverage, index


def audit(root: pathlib.Path, coverage: dict | None = None,
          index: dict[str, str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if coverage is None or index is None:
            coverage, index = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    rows = coverage.get("checks") or []
    excluded = {str(x.get("id", "")) for x in coverage.get("excluded") or []}
    coverage_ids = {str(r.get("id", "")) for r in rows}

    stray = sorted(coverage_ids - set(index))
    title_mismatch: list[str] = []
    by_id = {str(r.get("id", "")): r for r in rows}
    for cid in sorted(coverage_ids & set(index)):
        want = index[cid]
        have = str(by_id[cid].get("title", ""))
        if have != want:
            title_mismatch.append("%s (index %r, coverage %r)" % (cid, want, have))

    expected = set(index) - excluded
    missing = sorted(expected - coverage_ids)
    stray_excluded = sorted(excluded - set(index))

    checks = [
        Check("rows:ids-join-index", PASS if not stray else FAIL,
              "coverage check ids join to the index%s" % (
                  "; strangers: " + ", ".join(stray) if stray else "")),
        Check("rows:titles-agree-index", PASS if not title_mismatch else FAIL,
              "coverage titles agree with the index%s" % (
                  "; " + "; ".join(title_mismatch) if title_mismatch else "")),
        Check("index:non-excluded-rows-joined", PASS if not missing else FAIL,
              "every non-excluded index check has a coverage row%s" % (
                  "; missing: " + ", ".join(missing) if missing else "")),
        Check("excluded:ids-join-index", PASS if not stray_excluded else FAIL,
              "excluded coverage ids join to the index%s" % (
                  "; strangers: " + ", ".join(stray_excluded) if stray_excluded else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    coverage, index = _load(root)
    verdict, _ = audit(root, coverage, index)
    return json.dumps({"checks": len(coverage.get("checks") or []),
                       "index_rows": len(index),
                       "excluded": len(coverage.get("excluded") or []),
                       "verdict": verdict}, sort_keys=True)
