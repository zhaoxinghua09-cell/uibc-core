"""Reconcile the decision-vector manifest with its on-disk case trees.

The decision layer sits above ``verify()``: ``conformance/decisions/manifest.json``
declares gate cases, each with a package directory and an optional revocation
overlay and owner anchor. Existing decision-vector tests score our gate and two
stubs against the manifest, but they do not join the declared paths back to
disk. A declared package directory or sidecar file could be missing, an on-disk
case directory could be left unregistered, or a sidecar could point outside its
own case, while the runner still scores whatever it happens to find.

This module checks:

* case ids are unique;
* every declared package directory exists;
* every declared overlay/anchor file exists;
* every sidecar belongs to its own case directory;
* every on-disk case directory joins back to a manifest record;
* the expected decision and exit code agree (ALLOW/0, DENY/2, HOLD/3).

It does not re-run the gate, judge whether a decision matches policy, or
verify package bytes; those belong to the decision-vector runner and replay
tests.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

SUITE_REL = pathlib.Path("conformance/decisions")
DECISION_EXIT = {"ALLOW": 0, "DENY": 2, "HOLD": 3}


def _load(root: pathlib.Path) -> tuple[dict, set[str]]:
    root = pathlib.Path(root)
    suite = root / SUITE_REL
    manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    case_dirs = {p.name for p in (suite / "cases").iterdir() if p.is_dir()}
    return manifest, case_dirs


def _registered_dirs(cases: list[dict]) -> set[str]:
    dirs: set[str] = set()
    for case in cases:
        pkg = str(case.get("pkg", ""))
        parts = [p for p in pkg.split("/") if p]
        if len(parts) >= 2 and parts[0] == "cases":
            dirs.add(parts[1])
    return dirs


def audit(root: pathlib.Path, manifest: dict | None = None,
          on_disk_dirs: set[str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    suite = root / SUITE_REL
    try:
        if manifest is None or on_disk_dirs is None:
            manifest, on_disk_dirs = _load(root)
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    cases = manifest.get("cases", [])
    ids = [str(c.get("id", "")) for c in cases]
    duplicates = sorted({cid for cid in ids if ids.count(cid) > 1 and cid})

    missing_pkg: list[str] = []
    missing_sidecar: list[str] = []
    stray_sidecar: list[str] = []
    bad_expect: list[str] = []

    for case in cases:
        cid = str(case.get("id", ""))
        pkg = str(case.get("pkg", ""))
        if pkg:
            if not (suite / pkg).is_dir():
                missing_pkg.append("%s:%s" % (cid, pkg))
        for side in ("overlay", "anchor"):
            rel = case.get(side)
            if not rel:
                continue
            rel = str(rel)
            if not (suite / rel).is_file():
                missing_sidecar.append("%s:%s" % (cid, rel))
                continue
            parent = rel.split("/")
            if len(parent) >= 2 and parent[0] == "cases" and parent[1] != cid:
                stray_sidecar.append("%s:%s" % (cid, rel))

        expect = case.get("expect", {})
        decision = expect.get("decision")
        exit_code = expect.get("exit")
        if decision not in DECISION_EXIT:
            bad_expect.append("%s:decision=%r" % (cid, decision))
        elif exit_code != DECISION_EXIT[decision]:
            bad_expect.append("%s:%s/exit=%s" % (cid, decision, exit_code))

    registered = _registered_dirs(cases)
    stray_dirs = sorted(on_disk_dirs - registered)

    checks = [
        Check("cases:ids-unique", PASS if not duplicates else FAIL,
              "decision case ids are unique%s" % (
                  "; duplicates: " + ", ".join(duplicates) if duplicates else "")),
        Check("cases:pkg-directories-exist", PASS if not missing_pkg else FAIL,
              "every declared package directory exists%s" % (
                  "; missing: " + ", ".join(missing_pkg) if missing_pkg else "")),
        Check("cases:sidecar-files-exist", PASS if not missing_sidecar else FAIL,
              "every declared overlay/anchor file exists%s" % (
                  "; missing: " + ", ".join(missing_sidecar) if missing_sidecar else "")),
        Check("cases:sidecar-belong-to-case", PASS if not stray_sidecar else FAIL,
              "every sidecar belongs to its own case directory%s" % (
                  "; stray: " + ", ".join(stray_sidecar) if stray_sidecar else "")),
        Check("dirs:manifest-registered", PASS if not stray_dirs else FAIL,
              "every on-disk case directory joins back to a manifest record%s" % (
                  "; stray: " + ", ".join(stray_dirs) if stray_dirs else "")),
        Check("expect:decision-exit-aligned", PASS if not bad_expect else FAIL,
              "expected decision and exit code agree%s" % (
                  "; mismatched: " + ", ".join(bad_expect) if bad_expect else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    manifest, case_dirs = _load(root)
    cases = manifest.get("cases", [])
    sidecars = sum(1 for c in cases if c.get("overlay") or c.get("anchor"))
    verdict, _ = audit(root, manifest, case_dirs)
    return json.dumps({"cases": len(cases), "case_directories": len(case_dirs),
                       "sidecar_cases": sidecars, "verdict": verdict}, sort_keys=True)
