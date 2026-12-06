"""Reconcile manifest case ids with their case-directory prefixes.

The manifest names a case by `id` and points at a directory by `path`.
Existing schema checks verify that ids are unique, paths are unique, and the
directory exists; they do not verify that the directory's prefix belongs to the
manifest id. A manifest row can therefore point at another case's directory
while the answer row, coverage pair, and digest still quote the manifest id.

This module joins the two local names:

* the path basename must start with `<case-id>-`;
* the directory prefix before the first dash must equal the case id.

It checks the manifest-to-directory naming join only. It does not recompute the
package digest, verify the package bytes, or decide the verdict; those remain
`case_digest`, `manifest_scope`, and the runner audits.

Control: a manifest row that points at a directory belonging to another id is
named by id and path.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "summary"]


def compare(manifest: dict) -> tuple[str, list[Check]]:
    cases = manifest.get("cases") or []
    checks: list[Check] = []
    mismatches: list[str] = []

    for case in cases:
        cid = str(case.get("id", ""))
        path = str(case.get("path", ""))
        base = path.rsplit("/", 1)[-1]
        prefix = base.split("-", 1)[0] if "-" in base else base
        if not cid or not base:
            mismatches.append("%s: missing id or path" % (cid or "?"))
        elif base != cid and not base.startswith(cid + "-"):
            mismatches.append("%s -> %s" % (cid, path))
        elif prefix != cid:
            mismatches.append("%s -> prefix %s (%s)" % (cid, prefix, path))

    checks.append(Check("paths:prefix-matches-id",
                        PASS if not mismatches else FAIL,
                        "each case directory prefix matches its manifest id%s" % (
                            "; " + "; ".join(mismatches[:6]) if mismatches else "")))

    verdict = READY if not mismatches else BLOCKED
    return verdict, checks


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        manifest = manifest if manifest is not None else _manifest(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("manifest:readable", UNKNOWN, str(exc))]
    return compare(manifest)


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    verdict, _ = audit(root, manifest)
    return json.dumps({"cases": len(manifest.get("cases") or []), "verdict": verdict},
                      sort_keys=True)
