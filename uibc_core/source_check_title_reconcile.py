"""Reconcile verifier-declared check ids/titles against the evidence index.

The evidence index names every check with its human-readable title. Existing
coverage audits join coverage rows to that index, and basis audits classify each
check; they do not re-join the check declarations parsed from `verify.py` back to
the index. A source declaration could therefore keep an old title, omit a check
the index still lists, or add a check the index no longer names while every
coverage row still looks internally consistent.

This module checks:

* every verifier-declared check id joins to an evidence-index row;
* every evidence-index row joins to a verifier-declared check;
* shared check ids use the same title in source and index.

It does not verify that the verifier reaches each check, judge the check's
semantics, or review the red-team and test counts in the index.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.coverage_title_reconcile import parse_index
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

INDEX = "docs/EVIDENCE-INDEX.md"


def _load(root: pathlib.Path) -> tuple[dict[str, str], dict[str, str]]:
    root = pathlib.Path(root)
    index = parse_index((root / INDEX).read_text(encoding="utf-8"))
    tools = root / "tools"
    import sys

    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import build_evidence_index as bei

    return dict(bei.checks_declared()), index


def audit(root: pathlib.Path, declared: dict[str, str] | None = None,
           index: dict[str, str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if declared is None or index is None:
            declared, index = _load(root)
    except (OSError, json.JSONDecodeError, ImportError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    source_only = sorted(set(declared) - set(index))
    index_only = sorted(set(index) - set(declared))
    title_mismatch: list[str] = []
    for cid in sorted(set(declared) & set(index)):
        if declared[cid] != index[cid]:
            title_mismatch.append("%s (source %r, index %r)" % (cid, declared[cid], index[cid]))

    checks = [
        Check("source:ids-join-index", PASS if not source_only else FAIL,
              "every source check id joins to the index%s" % (
                  "; strangers: " + ", ".join(source_only) if source_only else "")),
        Check("index:source-joined", PASS if not index_only else FAIL,
              "every index check id joins to the source%s" % (
                  "; missing: " + ", ".join(index_only) if index_only else "")),
        Check("source:titles-agree-index", PASS if not title_mismatch else FAIL,
              "source titles agree with the index%s" % (
                  "; " + "; ".join(title_mismatch) if title_mismatch else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    declared, index = _load(root)
    verdict, _ = audit(root, declared, index)
    return json.dumps({"source_checks": len(declared), "index_rows": len(index),
                       "verdict": verdict}, sort_keys=True)
