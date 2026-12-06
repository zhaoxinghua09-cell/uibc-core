"""Recompute each case's digest from its on-disk bytes and reconcile with the manifest.

The manifest records a `sha256` per case, but the schema check only confirms the digest
is 64 lowercase hex; it never recomputes it from the bytes. A case file could have been
edited after export, or a digest could be typed against another case, and the shape check
would still pass. This module walks each declared case directory with the same order the
exporter uses and compares the recomputed digest to the one recorded in the manifest.

Checks:

* `digest:present` - every case carries a non-empty `sha256`;
* `digest:matches-bytes` - the recomputed digest equals the recorded one; a missing or
  altered case directory is named per case.

Controls on a synthetic manifest: a forged digest for a case must be named, and a case
directory that has moved bytes must break the match.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib

from uibc_core.corpus_metamorphic import CONF, _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, Check

__all__ = ["audit", "summary", "case_digest"]


def case_digest(pkg: pathlib.Path) -> str:
    """Walk a case directory in exporter order; return its SHA-256 hex digest."""
    h = hashlib.sha256()
    for root, dirs, files in os.walk(pkg):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, pkg).replace("\\", "/")
            h.update(rel.encode("utf-8"))
            h.update(b"\0")
            with open(full, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    manifest = manifest if manifest is not None else _manifest(root)
    cases = manifest.get("cases") or []
    checks: list[Check] = []

    missing_digest = [str(c.get("id", "?")) for c in cases if not c.get("sha256")]
    checks.append(Check("digest:present", PASS if not missing_digest else FAIL,
                        "every case records a sha256%s" % (
                            "; missing: " + ", ".join(missing_digest) if missing_digest else "")))

    mismatches: list[str] = []
    recomputed = 0
    for case in cases:
        cid = str(case.get("id", "?"))
        pkg = root / CONF / str(case.get("path", ""))
        if not pkg.is_dir():
            mismatches.append("%s (directory absent)" % cid)
            continue
        stated = str(case.get("sha256", ""))
        got = case_digest(pkg)
        recomputed += 1
        if got != stated:
            mismatches.append("%s (stated %s, bytes %s)" % (cid, stated[:12], got[:12]))

    checks.append(Check("digest:matches-bytes", PASS if not mismatches else FAIL,
                        "digest matches the on-disk bytes for %d cases%s" % (
                            recomputed, "" if not mismatches else
                            "; " + "; ".join(mismatches))))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    verdict, _ = audit(root, manifest)
    return json.dumps({"cases": len(manifest.get("cases") or []),
                       "verdict": verdict}, sort_keys=True)
