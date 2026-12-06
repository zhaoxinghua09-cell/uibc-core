"""Reconcile the basis registry with verifier-declared check ids.

`uibc_core.basis.BASIS` records the external basis class and citation for each
check. Existing basis tests verify the default fallback for an unknown id and
class/citation shape, but they do not explicitly join the registry keys back to
the checks declared in `verify.py`. A stray basis entry could classify a check
the verifier never emits, or a declared check could rely on the silent `none`
fallback without an explicit registry row, while grounds and reports still look
consistent.

This module checks:

* every basis registry key joins to a verifier-declared check;
* every verifier-declared check has an explicit basis registry entry.

It does not judge whether the citation is accurate, whether the basis class is
correct, or whether the verifier reaches the check.
"""

from __future__ import annotations

import json
import pathlib
import sys

from uibc_core.basis import BASIS
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]


def _load(root: pathlib.Path) -> dict[str, str]:
    root = pathlib.Path(root)
    tools = root / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import build_evidence_index as bei

    return dict(bei.checks_declared())


def audit(root: pathlib.Path, declared: dict[str, str] | None = None,
          basis: dict[str, dict] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if declared is None:
            declared = _load(root)
        basis = BASIS if basis is None else basis
    except (OSError, ImportError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    declared_ids = set(declared)
    basis_ids = set(basis)

    stray_basis = sorted(basis_ids - declared_ids)
    missing_basis = sorted(declared_ids - basis_ids)

    checks = [
        Check("basis:ids-join-declared", PASS if not stray_basis else FAIL,
              "every basis registry key joins to a declared check%s" % (
                  "; strangers: " + ", ".join(stray_basis) if stray_basis else "")),
        Check("declared:basis-registered", PASS if not missing_basis else FAIL,
              "every declared check has an explicit basis entry%s" % (
                  "; missing: " + ", ".join(missing_basis) if missing_basis else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    declared = _load(root)
    verdict, _ = audit(root, declared, BASIS)
    return json.dumps({"declared_checks": len(declared), "basis_entries": len(BASIS),
                       "verdict": verdict}, sort_keys=True)
