"""Reconcile decision case sidecar paths with their case ids.

The decision manifest names a case by `id` and points at an optional revocation
overlay and owner anchor by `overlay` / `anchor` (`cases/<id>/<file>`). The
existing decision audit joins declared sidecar paths to disk and confirms each
belongs to its own case directory, but it does not verify the path's shape or
that its prefix segment equals the manifest id. A row could therefore put a
sidecar under another case's directory with a non-`cases` prefix while the
sidecar existence, ownership, decision/exit pairing, and package-prefix checks
still pass.

This module joins the two local names on the decision side, paralleling the
package-directory prefix audit:

* each declared sidecar path has the expected `cases/<id>/<file>` shape;
* the directory segment equals the case id.

It checks the manifest-to-path naming join only. It does not recompute the
sidecar digest, verify the overlay bytes, or decide the verdict; those remain
the decision-vector runner, replay, and digest audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "summary"]

SUITE_REL = pathlib.Path("conformance/decisions")
SIDECARS = ("overlay", "anchor")


def compare(cases: list[dict]) -> tuple[str, list[Check]]:
    shape_bad: list[str] = []
    prefix_bad: list[str] = []

    for case in cases:
        cid = str(case.get("id", ""))
        for side in SIDECARS:
            rel = case.get(side)
            if not rel:
                continue
            rel = str(rel)
            parts = [p for p in rel.split("/") if p]
            if len(parts) != 3 or parts[0] != "cases" or not parts[2]:
                shape_bad.append("%s:%s=%s" % (cid, side, rel))
                continue
            directory = parts[1]
            if directory != cid:
                prefix_bad.append("%s:%s -> %s" % (cid, side, rel))

    checks = [
        Check("sidecar:shape", PASS if not shape_bad else FAIL,
              "each sidecar path is cases/<id>/<file>%s" % (
                  "; " + "; ".join(shape_bad[:6]) if shape_bad else "")),
        Check("sidecar:prefix-matches-id", PASS if not prefix_bad else FAIL,
              "each sidecar directory segment matches its decision id%s" % (
                  "; " + "; ".join(prefix_bad[:6]) if prefix_bad else "")),
    ]

    verdict = BLOCKED if shape_bad or prefix_bad else READY
    return verdict, checks


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if manifest is None:
            manifest = json.loads((root / SUITE_REL / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]
    return compare(manifest.get("cases", []))


def summary(root: pathlib.Path) -> str:
    manifest = json.loads((root / SUITE_REL / "manifest.json").read_text(encoding="utf-8"))
    cases = manifest.get("cases", [])
    sidecars = sum(1 for c in cases if c.get("overlay") or c.get("anchor"))
    verdict, _ = audit(root, manifest)
    return json.dumps({"cases": len(cases), "sidecar_cases": sidecars,
                       "verdict": verdict}, sort_keys=True)
