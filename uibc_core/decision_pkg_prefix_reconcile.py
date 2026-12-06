"""Reconcile decision case ids with their package-directory prefixes.

The decision manifest names a case by `id` and points at a package directory by
`pkg` (`cases/<dir>/pkg`). The existing decision audit joins declared package
and sidecar paths to disk and aligns the decision with its exit code, but it
does not verify that the directory's prefix belongs to the manifest id. A row
could therefore point at another case's package directory while the sidecar
ownership, decision/exit pairing, and description checks still pass.

This module joins the two local names on the decision side, paralleling the
corpus manifest path-prefix audit:

* the `pkg` path has the expected `cases/<dir>/pkg` shape;
* the directory segment before the first dash equals the case id.

It checks the manifest-to-directory naming join only. It does not recompute
the package digest, verify package bytes, or decide the verdict; those remain
the decision-vector runner, replay, and digest audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "summary"]

SUITE_REL = pathlib.Path("conformance/decisions")


def compare(cases: list[dict]) -> tuple[str, list[Check]]:
    shape_bad: list[str] = []
    prefix_bad: list[str] = []

    for case in cases:
        cid = str(case.get("id", ""))
        pkg = str(case.get("pkg", ""))
        parts = [p for p in pkg.split("/") if p]
        if len(parts) != 3 or parts[0] != "cases" or parts[2] != "pkg":
            shape_bad.append("%s: %s" % (cid or "?", pkg))
            continue
        directory = parts[1]
        prefix = directory.split("-", 1)[0] if "-" in directory else directory
        if not cid or directory != cid and not directory.startswith(cid + "-"):
            prefix_bad.append("%s -> %s" % (cid, pkg))
        elif prefix != cid:
            prefix_bad.append("%s -> prefix %s (%s)" % (cid, prefix, pkg))

    checks = [
        Check("pkg:shape", PASS if not shape_bad else FAIL,
              "each pkg path is cases/<dir>/pkg%s" % (
                  "; " + "; ".join(shape_bad[:6]) if shape_bad else "")),
        Check("pkg:prefix-matches-id", PASS if not prefix_bad else FAIL,
              "each package directory prefix matches its decision id%s" % (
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
    verdict, _ = audit(root, manifest)
    return json.dumps({"cases": len(cases), "verdict": verdict}, sort_keys=True)
