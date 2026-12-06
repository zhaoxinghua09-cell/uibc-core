"""Reconcile a corpus case's declared group with its decision direction.

`conformance/manifest.json` tags each case with a `group` that records how the
package was built: the `positive` rows are untouched or correctly augmented
baselines that must not be refused; every other group is a mutated package where
at least one check must fire. The existing expectation audits join `expect`,
`expected_checks` and `expected_result` to each other, and the schema audit
checks the verdict vocabulary, but none of them reads `group` back against the
direction those fields imply. A row could be filed under a mutated group while
declaring an empty check set and a passing result, or under `positive` while
naming fired checks, and the expectation joins would still look internally
consistent.

This module checks the frozen build-time convention recorded in
`tools/export_conformance.py`:

* every declared group is one of the fixed vocabulary;
* a `positive` case declares no fired check and does not expect FAIL;
* a mutated case declares at least one fired check and expects FAIL;
* a mutated case must not carry an `expect: accept` declaration.

It does not judge whether the mutation is real, whether the named check is the
right one, or what the runner actually reports; those remain the mutation,
basis, and replay audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary", "GROUPS"]

GROUPS = {"positive", "core", "tree-and-chain", "extended", "checkpoint",
          "seal", "scale"}


def _load(root: pathlib.Path) -> list[dict]:
    return _manifest(root).get("cases") or []


def audit(root: pathlib.Path, cases: list[dict] | None = None
          ) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if cases is None:
            cases = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    bad_group, pos_checks, pos_fail, mut_checks, mut_result, mut_accept = [], [], [], [], [], []

    for case in cases:
        cid = str(case.get("id", ""))
        group = str(case.get("group", ""))
        checks = case.get("expected_checks") or []
        result = str(case.get("expected_result", ""))
        expect = str(case.get("expect", ""))
        positive = group == "positive"

        if group not in GROUPS:
            bad_group.append("%s=%r" % (cid, group))
            continue

        if positive:
            if checks:
                pos_checks.append(cid)
            if result == "FAIL":
                pos_fail.append(cid)
        else:
            if not checks:
                mut_checks.append(cid)
            if result != "FAIL":
                mut_result.append("%s=%r" % (cid, result))
            if expect == "accept":
                mut_accept.append(cid)

    checks = [
        Check("groups:vocabulary", PASS if not bad_group else FAIL,
              "group is one of the fixed build groups%s" % (
                  "; outside: " + ", ".join(bad_group) if bad_group else "")),
        Check("positive:checks-empty", PASS if not pos_checks else FAIL,
              "positive cases declare no fired check%s" % (
                  "; nonempty: " + ", ".join(pos_checks) if pos_checks else "")),
        Check("positive:result-not-fail", PASS if not pos_fail else FAIL,
              "positive cases do not expect FAIL%s" % (
                  "; FAIL: " + ", ".join(pos_fail) if pos_fail else "")),
        Check("mutant:checks-nonempty", PASS if not mut_checks else FAIL,
              "mutated cases declare at least one fired check%s" % (
                  "; empty: " + ", ".join(mut_checks) if mut_checks else "")),
        Check("mutant:result-fail", PASS if not mut_result else FAIL,
              "mutated cases expect FAIL%s" % (
                  "; non-FAIL: " + ", ".join(mut_result) if mut_result else "")),
        Check("mutant:not-accept", PASS if not mut_accept else FAIL,
              "mutated cases do not declare accept%s" % (
                  "; accept: " + ", ".join(mut_accept) if mut_accept else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    cases = _load(root)
    verdict, _ = audit(root, cases)
    positive = sum(1 for c in cases if c.get("group") == "positive")
    return json.dumps({"cases": len(cases), "positive": positive,
                       "verdict": verdict}, sort_keys=True)
