"""Reconcile the decision-vector manifest's descriptive fields.

The decision manifest declares gate cases above ``verify()``. The existing
decision audit joins the declared package and sidecar paths to disk and aligns
the expected decision with its exit code, but it does not read the free-text
fields back: a row could carry a blank `what` or `why` while the paths and
decision/exit pairing still check out, leaving a gate case with no readable
scenario or rationale for another runner to compare against.

This module checks:

* every decision case has a non-empty `what` scenario description;
* every decision case has a non-empty `why` rationale;
* decision case ids are unique (same identity check the disk join relies on).

It does not judge whether the description accurately characterizes the
package, re-run the gate, or verify package bytes; those belong to the
decision-vector runner, replay and digest audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

SUITE_REL = pathlib.Path("conformance/decisions")
DESCRIPTION_FIELDS = ("what", "why")


def _load(root: pathlib.Path) -> list[dict]:
    root = pathlib.Path(root)
    manifest = json.loads((root / SUITE_REL / "manifest.json").read_text(encoding="utf-8"))
    return manifest.get("cases", [])


def audit(root: pathlib.Path, cases: list[dict] | None = None
          ) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if cases is None:
            cases = _load(root)
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    ids = [str(c.get("id", "")) for c in cases]
    duplicates = sorted({cid for cid in ids if ids.count(cid) > 1 and cid})

    blank: list[str] = []
    for case in cases:
        cid = str(case.get("id", ""))
        missing = [f for f in DESCRIPTION_FIELDS if not str(case.get(f, "")).strip()]
        if missing:
            blank.append("%s (%s)" % (cid, ", ".join(missing)))

    checks = [
        Check("cases:ids-unique", PASS if not duplicates else FAIL,
              "decision case ids are unique%s" % (
                  "; duplicates: " + ", ".join(duplicates) if duplicates else "")),
        Check("cases:description-fields", PASS if not blank else FAIL,
              "what/why are non-empty for every decision case%s" % (
                  "; " + "; ".join(blank) if blank else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    cases = _load(root)
    verdict, _ = audit(root, cases)
    return json.dumps({"cases": len(cases), "verdict": verdict}, sort_keys=True)
