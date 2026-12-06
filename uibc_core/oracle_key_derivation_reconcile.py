"""Reconcile oracle throwaway keys with their deterministic derivation.

`conformance/oracle/keys.json` publishes the synthetic owner keys used by strict
mode. The corpus must be rebuildable: these keys are not random per run, they
are the SHA-256 of a fixed prefix plus the case name. Earlier oracle audits
check the registry joins expected cases, the 64-hex shape, and case-unique
values, but they do not prove the committed key actually follows the generator
derivation.

This module checks every registered key against:

``sha256("uibc-oracle-key/" + case_name)``.

It does not prove the seal matches the package, that an open-mode key should be
absent, or that the synthetic key protects a real owner; those remain the
replay verifier's and the fixture's responsibilities.
"""

from __future__ import annotations

import hashlib
import json
import pathlib

from uibc_core.oracle_expected_reconcile import EXPECTED
from uibc_core.oracle_keys_reconcile import KEYS
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "derived_key", "summary"]

KEY_PREFIX = "uibc-oracle-key/"


def derived_key(case: str) -> str:
    return hashlib.sha256((KEY_PREFIX + case).encode("utf-8")).hexdigest()


def _load(root: pathlib.Path) -> tuple[list[dict], dict[str, str]]:
    root = pathlib.Path(root)
    expected = json.loads((root / EXPECTED).read_text(encoding="utf-8"))["cases"]
    keys = json.loads((root / KEYS).read_text(encoding="utf-8"))["keys"]
    return expected, keys


def audit(root: pathlib.Path, expected: list[dict] | None = None,
           keys: dict[str, str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None or keys is None:
            expected, keys = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    missing: list[str] = []
    mismatch: list[str] = []
    for entry in expected:
        cid = str(entry.get("case", ""))
        if cid not in keys:
            missing.append(cid)
            continue
        want = derived_key(cid)
        if str(keys[cid]) != want:
            mismatch.append(cid)

    checks = [
        Check("keys:cases-registered", PASS if not missing else FAIL,
              "every expected case has a synthetic key%s" % (
                  "; missing: " + ", ".join(missing) if missing else "")),
        Check("keys:derived-from-case-name", PASS if not mismatch else FAIL,
              "keys match sha256(uibc-oracle-key/<case>)%s" % (
                  "; mismatched: " + ", ".join(mismatch) if mismatch else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected, keys = _load(root)
    verdict, _ = audit(root, expected, keys)
    return json.dumps({"expected": len(expected), "keys": len(keys),
                       "verdict": verdict}, sort_keys=True)
