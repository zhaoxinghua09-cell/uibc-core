"""Reconcile case descriptions between the manifest and answer rows.

The manifest schema checks ids, paths, verdicts, codes, and digests; the answer
schema checks row fields are present. Neither confirms that the descriptive
fields carry readable text, nor that the `attack` copied into an answer row
still matches the manifest case it claims to describe. A row could therefore
report a different scenario description than the case registered under that
id, or carry an empty `why` / `expectation` while the shape checks pass.

This module joins rows to manifest cases on id and compares:

* every manifest case has non-empty `attack`, `why`, and `expectation`;
* every row id joins to a manifest case;
* the row `attack` equals the manifest `attack` for that case.

The check reads description text only for identity/non-emptiness. It does not
judge whether the description accurately characterizes the package; that
remains the coverage/oracle line.

Controls on a synthetic envelope/manifest: a blank manifest description, a row
attack that disagrees with the manifest, and a stranger id are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.answer_schema import run_envelope
from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary"]

DESCRIPTION_FIELDS = ("attack", "why", "expectation")


def audit(root: pathlib.Path, envelope: dict | None = None,
          manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    envelope = envelope if envelope is not None else run_envelope(root)
    manifest = manifest if manifest is not None else _manifest(root)

    rows = envelope.get("rows")
    if not isinstance(rows, list):
        return BLOCKED, [Check("envelope:rows-list", FAIL,
                              "rows is not a list; envelope keys: %s" % sorted(envelope.keys()))]

    cases = {str(c["id"]): c for c in manifest.get("cases", [])}
    checks: list[Check] = []

    blank: list[str] = []
    for cid, case in cases.items():
        missing = [f for f in DESCRIPTION_FIELDS if not str(case.get(f, "")).strip()]
        if missing:
            blank.append("%s (%s)" % (cid, ", ".join(missing)))
    checks.append(Check("manifest:description-fields", PASS if not blank else FAIL,
                        "attack/why/expectation are non-empty%s" % (
                            "; " + "; ".join(blank) if blank else "")))

    stranger = sorted({str(r.get("id", "")) for r in rows} - set(cases))
    checks.append(Check("rows:ids-joinable", PASS if not stranger else FAIL,
                        "every row id joins to a manifest case%s" % (
                            "; strangers: " + ", ".join(stranger) if stranger else "")))

    mismatches: list[str] = []
    for row in rows:
        rid = str(row.get("id", ""))
        if rid not in cases:
            continue
        wanted = str(cases[rid].get("attack", ""))
        got = str(row.get("attack", ""))
        if got != wanted:
            mismatches.append("%s (manifest %r, row %r)" % (rid, wanted, got))

    checks.append(Check("rows:attack-matches-manifest", PASS if not mismatches else FAIL,
                        "row attack matches the manifest case description%s" % (
                            "; " + "; ".join(mismatches) if mismatches else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    env = run_envelope(root)
    verdict, _ = audit(root, env)
    return json.dumps({"rows": len(env.get("rows", [])), "verdict": verdict}, sort_keys=True)
