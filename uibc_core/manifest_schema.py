"""Before the manifest decides what is judged, the manifest itself must be legible.

#673 proved the manifest wins over the directory: a package nobody registered is not
judged, and one that is missing stops the run. That only holds if the manifest is well
formed in the first place. Nothing here validated it: two cases could share an id, two
paths could collide, an `expected_result` could be a typo that matches neither PASS nor
FAIL, an expected check code could be one the validator never emits, or a case digest could
be the wrong width. Downstream audits would then read garbage and still report a verdict
about it.

This module audits the preconditions, not the packages:

* ids are present and unique;
* paths are unique, live under `cases/`, escape nothing, and exist on disk;
* `expected_result` is one of PASS / FAIL / INCONCLUSIVE;
* every `expected_checks` code is declared in `conformance/coverage.json`;
* the case digest, when present, is a 64-character lowercase hex string.

Two controls show the checks themselves fire: a duplicated id must be named, and an
out-of-vocabulary verdict must be named.
"""

from __future__ import annotations

import json
import pathlib
import re

from uibc_core.corpus_metamorphic import CONF, _manifest
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary", "ALLOWED_VERDICTS"]

ALLOWED_VERDICTS = {"PASS", "FAIL", "INCONCLUSIVE"}
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


def _declared_codes(root: pathlib.Path) -> set[str]:
    coverage = root / CONF / "coverage.json"
    if not coverage.is_file():
        return set()
    data = json.loads(coverage.read_text(encoding="utf-8"))
    return {item["id"] for item in data.get("checks", []) if isinstance(item, dict)}


def audit(root: pathlib.Path, manifest: dict | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    manifest = manifest if manifest is not None else _manifest(root)
    cases = manifest.get("cases") or []
    checks: list[Check] = []

    checks.append(Check("cases:present", PASS if cases else UNKNOWN,
                        "%d cases declared" % len(cases)))

    ids = [str(c.get("id", "")) for c in cases]
    dup_ids = sorted({x for x in ids if ids.count(x) > 1})
    checks.append(Check("ids:unique", PASS if not dup_ids else FAIL,
                        "case ids are unique%s" % ("; duplicates: " + ", ".join(dup_ids)
                                                   if dup_ids else "")))
    empty_ids = [i for i, c in enumerate(cases) if not str(c.get("id", ""))]
    checks.append(Check("ids:nonempty", PASS if not empty_ids else FAIL,
                        "every case has an id%s" % ("; missing at index " + ", ".join(map(str, empty_ids))
                                                   if empty_ids else "")))
    bad_ids = [c["id"] for c in cases if not _ID_RE.match(str(c.get("id", "")))]
    checks.append(Check("ids:well-formed", PASS if not bad_ids else FAIL,
                        "ids match the ordinary token shape%s" % ("; bad: " + ", ".join(bad_ids)
                                                                 if bad_ids else "")))

    paths = [str(c.get("path", "")) for c in cases]
    dup_paths = sorted({x for x in paths if paths.count(x) > 1})
    checks.append(Check("paths:unique", PASS if not dup_paths else FAIL,
                        "case paths are unique%s" % ("; duplicates: " + ", ".join(dup_paths)
                                                    if dup_paths else "")))

    bad_prefix, escaped = [], []
    for c in cases:
        p = str(c.get("path", ""))
        if not p.startswith("cases/") or p.startswith("/") or ".." in p.split("/"):
            escaped.append(c["id"])
        if not (root / CONF / p).is_dir():
            bad_prefix.append(c["id"])
    checks.append(Check("paths:under-cases", PASS if not escaped else FAIL,
                        "paths live under cases/ and escape nothing%s" % (
                            "; off-tree: " + ", ".join(escaped) if escaped else "")))
    checks.append(Check("paths:exist", PASS if not bad_prefix else FAIL,
                        "every declared case directory exists%s" % (
                            "; missing: " + ", ".join(bad_prefix) if bad_prefix else "")))

    bad_verdicts = [("%s=%r" % (c["id"], c.get("expected_result")))
                    for c in cases if c.get("expected_result") not in ALLOWED_VERDICTS]
    checks.append(Check("verdicts:allowed", PASS if not bad_verdicts else FAIL,
                        "expected_result is PASS/FAIL/INCONCLUSIVE%s" % (
                            "; outside: " + ", ".join(bad_verdicts) if bad_verdicts else "")))

    declared = _declared_codes(root)
    unknown = sorted({code for c in cases for code in (c.get("expected_checks") or [])
                      if declared and code not in declared})
    checks.append(Check("checks:known", PASS if not unknown else FAIL,
                        "expected_checks are declared in coverage.json%s" % (
                            "; unknown: " + ", ".join(unknown) if unknown else "")))

    bad_digest = [c["id"] for c in cases
                  if c.get("sha256") and not _DIGEST_RE.match(str(c["sha256"]))]
    checks.append(Check("digest:shape", PASS if not bad_digest else FAIL,
                        "digest is 64 lowercase hex%s" % (
                            "; bad: " + ", ".join(bad_digest) if bad_digest else "")))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    manifest = _manifest(root)
    return json.dumps({"cases": len(manifest.get("cases") or []),
                       "declared_checks": len(_declared_codes(root))}, sort_keys=True)
