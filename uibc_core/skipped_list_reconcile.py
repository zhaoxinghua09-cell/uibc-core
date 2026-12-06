"""Reconcile the manifest's skipped-attack list against the exported cases.

`conformance/manifest.json` keeps a `skipped` list: attacks the export build
could not turn into a vector because no check fired, each recorded with an
attack name and the reason it was not exportable. The case-side audits join
ids, paths, digests and descriptions, but nothing reads the skipped list
back: a skipped row could carry a blank reason, repeat another skipped attack,
or name an attack that already appears as an exported case, while every
case-side check still passes.

This module checks the skipped list's static consistency with the cases:

* every skipped row has a non-empty `attack` and `reason`;
* skipped attack names are unique within the list;
* no skipped attack name repeats an exported case's attack.

It does not judge whether the reason is accurate, whether the attack truly
fired no check, or what the runner reports; those remain the replay and
red-team audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]


def _load(root: pathlib.Path) -> tuple[list[dict], list[dict]]:
    manifest = _manifest(root)
    return manifest.get("cases") or [], manifest.get("skipped") or []


def audit(root: pathlib.Path, cases: list[dict] | None = None,
          skipped: list[dict] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if cases is None or skipped is None:
            cases, skipped = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    blank: list[str] = []
    attacks: list[str] = []
    for i, row in enumerate(skipped):
        attack = str(row.get("attack", "")).strip()
        reason = str(row.get("reason", "")).strip()
        if not attack or not reason:
            blank.append("index %d" % i)
        if attack:
            attacks.append(attack)

    duplicates = sorted({a for a in attacks if attacks.count(a) > 1})
    case_attacks = {str(c.get("attack", "")).strip() for c in cases}
    overlap = sorted(set(attacks) & case_attacks)

    checks = [
        Check("skipped:fields-nonempty", PASS if not blank else FAIL,
              "every skipped row has attack and reason%s" % (
                  "; blank: " + ", ".join(blank) if blank else "")),
        Check("skipped:attacks-unique", PASS if not duplicates else FAIL,
              "skipped attack names are unique%s" % (
                  "; duplicates: " + ", ".join(duplicates) if duplicates else "")),
        Check("skipped:no-case-overlap", PASS if not overlap else FAIL,
              "no skipped attack repeats an exported case%s" % (
                  "; overlap: " + ", ".join(overlap) if overlap else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    cases, skipped = _load(root)
    verdict, _ = audit(root, cases, skipped)
    return json.dumps({"cases": len(cases), "skipped": len(skipped),
                       "verdict": verdict}, sort_keys=True)
