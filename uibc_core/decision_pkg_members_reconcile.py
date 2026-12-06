"""Reconcile decision package directories against their required members.

The decision manifest points each gate case at a package directory by `pkg`
(`cases/<id>/pkg`). The existing decision audit joins the declared package
directory to disk and confirms it exists, but it does not check that the
directory actually carries the members a sealed package must have. A package
directory could be present but empty, or missing its identity record,
lifecycle log, manifest, evidence index, or seal, while the directory
existence, sidecar ownership, and decision/exit pairing checks still pass.

This module joins the package directory to its required member files on the
decision side, paralleling the corpus case-tree membership idea:

* every `pkg` directory carries `identity.json`, `lifecycle.json`,
  `manifest.json`, `evidence/index.json`, and `signatures/seal.json`.

It checks member presence only. It does not recompute any digest, verify the
seal, re-run the gate, or decide the verdict; those remain digest, seal,
runner, replay, and verdict audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "summary"]

SUITE_REL = pathlib.Path("conformance/decisions")
REQUIRED_MEMBERS = (
    "identity.json",
    "lifecycle.json",
    "manifest.json",
    "evidence/index.json",
    "signatures/seal.json",
)


def compare(cases: list[dict], suite: pathlib.Path) -> tuple[str, list[Check]]:
    missing: list[str] = []

    for case in cases:
        cid = str(case.get("id", ""))
        pkg = str(case.get("pkg", ""))
        pkg_dir = suite / pkg
        absent = [m for m in REQUIRED_MEMBERS if not (pkg_dir / m).is_file()]
        if absent:
            missing.append("%s (%s): %s" % (cid or "?", pkg, ", ".join(absent)))

    checks = [
        Check("pkg:members-present", PASS if not missing else FAIL,
              "every decision package carries identity/lifecycle/manifest/evidence-index/seal%s" % (
                  "; " + "; ".join(missing[:6]) if missing else "")),
    ]

    verdict = BLOCKED if missing else READY
    return verdict, checks


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    suite = root / SUITE_REL
    try:
        if manifest is None:
            manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]
    return compare(manifest.get("cases", []), suite)


def summary(root: pathlib.Path) -> str:
    manifest = json.loads((root / SUITE_REL / "manifest.json").read_text(encoding="utf-8"))
    cases = manifest.get("cases", [])
    verdict, _ = audit(root, manifest)
    return json.dumps({"cases": len(cases), "verdict": verdict}, sort_keys=True)
