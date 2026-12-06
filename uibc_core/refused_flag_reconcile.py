"""Reconcile each row's local `refused` flag with its own verdict.

The answer schema checks row fields are present, and the verdict reconcile
checks the verdict against the manifest. Neither looks at the row's `refused`
boolean. A row could mark a PASS / INCONCLUSIVE case as refused, or leave a
FAIL case unrefused, while the verdict field and envelope counts still looked
acceptable.

This module compares the two fields inside one row:

* every row `refused` is a boolean;
* a `FAIL` row must have `refused: true`; a non-`FAIL` row must have
  `refused: false`; a disagreement names the case and both values.

Controls on a synthetic envelope: a non-`FAIL` row marked refused, a `FAIL`
row marked unrefused, and a non-boolean `refused` are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.answer_schema import run_envelope
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]


def audit(root: pathlib.Path, envelope: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    envelope = envelope if envelope is not None else run_envelope(root)

    rows = envelope.get("rows")
    if not isinstance(rows, list):
        return BLOCKED, [Check("envelope:rows-list", FAIL,
                              "rows is not a list; envelope keys: %s" % sorted(envelope.keys()))]

    bad_bool: list[str] = []
    mismatches: list[str] = []
    for row in rows:
        rid = str(row.get("id", "?"))
        refused = row.get("refused")
        if not isinstance(refused, bool):
            bad_bool.append("%s (refused=%r)" % (rid, refused))
            continue
        verdict = row.get("verdict")
        wanted_refused = verdict == "FAIL"
        if refused != wanted_refused:
            mismatches.append("%s (verdict %s, refused %s)" % (rid, verdict, refused))

    checks: list[Check] = [
        Check("row:refused-boolean", PASS if not bad_bool else FAIL,
              "every row refused flag is a boolean%s" % (
                  "; " + "; ".join(bad_bool) if bad_bool else "")),
        Check("row:refused-agrees-verdict", PASS if not mismatches else FAIL,
              "row refused agrees with its verdict%s" % (
                  "; " + "; ".join(mismatches) if mismatches else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
