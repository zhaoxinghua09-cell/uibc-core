"""Reconcile the oracle expected registry with its case directories in both directions.

`conformance/oracle/expected.json` is the registry that names which synthetic
oracle package the replay must judge. The existing expected audit checks that a
registered case has a directory, but it does not name a directory that has no
registry row. Such a stray directory can sit beside the sealed corpus without
being judged, while the registry and grounds tables still look internally
consistent.

This module checks:

* every expected case id joins to an oracle case directory;
* every oracle case directory joins back to an expected record;
* expected case ids are unique.

It does not verify package bytes, the expected verdict, or that a stray
directory would be ignored by the runner; those belong to replay and scope
tests.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.oracle_expected_reconcile import EXPECTED, ORACLE_CASES
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]


def _load(root: pathlib.Path) -> tuple[list[dict], set[str]]:
    root = pathlib.Path(root)
    expected = json.loads((root / EXPECTED).read_text(encoding="utf-8"))["cases"]
    directories = {p.name for p in (root / ORACLE_CASES).iterdir() if p.is_dir()}
    return expected, directories


def audit(root: pathlib.Path, expected: list[dict] | None = None,
          directories: set[str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None or directories is None:
            expected, directories = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    ids = [str(x.get("case", "")) for x in expected]
    duplicates = sorted({cid for cid in ids if ids.count(cid) > 1 and cid})
    expected_ids = set(ids)

    missing_dirs = sorted(expected_ids - directories)
    stray_dirs = sorted(directories - expected_ids)

    checks = [
        Check("cases:ids-unique", PASS if not duplicates else FAIL,
              "expected oracle case ids are unique%s" % (
                  "; duplicates: " + ", ".join(duplicates) if duplicates else "")),
        Check("cases:expected-join-directories", PASS if not missing_dirs else FAIL,
              "every expected case joins to an oracle directory%s" % (
                  "; missing: " + ", ".join(missing_dirs) if missing_dirs else "")),
        Check("dirs:expected-joined", PASS if not stray_dirs else FAIL,
              "every oracle directory joins back to an expected record%s" % (
                  "; stray: " + ", ".join(stray_dirs) if stray_dirs else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected, directories = _load(root)
    verdict, _ = audit(root, expected, directories)
    return json.dumps({"expected": len(expected), "directories": len(directories),
                       "verdict": verdict}, sort_keys=True)
