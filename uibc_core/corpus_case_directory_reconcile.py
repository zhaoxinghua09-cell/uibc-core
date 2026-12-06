"""Reconcile the corpus manifest with its case directories in both directions.

`conformance/manifest.json` registers the 58 synthetic packages the runner must
judge, and `conformance/cases/` holds the package directories. The existing
path-prefix audit joins a manifest row's id to its directory name, and the
digest audit recomputes a case's bytes from the manifest row; neither walks the
directory on disk to name a package that has no manifest row, and neither
flags two rows that point at the same directory. A stray package left behind by
a build can sit beside the sealed corpus unregistered, while the manifest,
coverage table and digest still quote only the registered rows.

This module checks the static set join in both directions:

* manifest case ids are unique;
* manifest case paths are unique;
* every declared case directory exists on disk;
* every on-disk case directory joins back to a manifest record.

It does not verify package bytes, recompute the digest, decide the verdict, or
prove the runner ignores an unregistered package; those remain `case_digest`,
`manifest_scope` and the replay audits.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import CONF, _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

CASES = CONF + "/cases"


def _load(root: pathlib.Path) -> tuple[list[dict], set[str]]:
    manifest = _manifest(root)
    cases = manifest.get("cases") or []
    directories = {p.name for p in (root / CASES).iterdir() if p.is_dir()}
    return cases, directories


def _duplicates(values: list[str]) -> list[str]:
    return sorted({v for v in values if values.count(v) > 1 and v})


def audit(root: pathlib.Path, cases: list[dict] | None = None,
          directories: set[str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if cases is None or directories is None:
            cases, directories = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    ids = [str(c.get("id", "")) for c in cases]
    paths = [str(c.get("path", "")) for c in cases]

    duplicate_ids = _duplicates(ids)
    duplicate_paths = _duplicates(paths)

    declared = {p.rsplit("/", 1)[-1] for p in paths}
    missing = sorted(declared - directories)
    stray = sorted(directories - declared)

    checks = [
        Check("cases:ids-unique", PASS if not duplicate_ids else FAIL,
              "corpus case ids are unique%s" % (
                  "; duplicates: " + ", ".join(duplicate_ids) if duplicate_ids else "")),
        Check("cases:paths-unique", PASS if not duplicate_paths else FAIL,
              "corpus case paths are unique%s" % (
                  "; duplicates: " + ", ".join(duplicate_paths) if duplicate_paths else "")),
        Check("cases:directories-exist", PASS if not missing else FAIL,
              "every declared case directory exists%s" % (
                  "; missing: " + ", ".join(missing) if missing else "")),
        Check("dirs:manifest-registered", PASS if not stray else FAIL,
              "every on-disk case directory joins back to a manifest record%s" % (
                  "; stray: " + ", ".join(stray) if stray else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    cases, directories = _load(root)
    verdict, _ = audit(root, cases, directories)
    return json.dumps({"cases": len(cases), "directories": len(directories),
                       "verdict": verdict}, sort_keys=True)
