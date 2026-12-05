"""Reconcile the oracle throwaway key registry with expected cases.

`conformance/oracle/keys.json` maps each oracle case to the synthetic owner key
used in strict mode. The committed corpus test reads that map while verifying
packages, but it does not check that the registry and `expected.json` stay
joined in both directions, that every value is a 64-character lowercase hex
string, or that two cases do not share one synthetic key.

This module checks:

* every expected case has a registry entry, and every registry entry names an
  expected case;
* each registry value is a non-empty 64-character lowercase hex digest;
* no two cases share the same registry value.

It does not verify that the key actually corresponds to a package seal, that
open-mode cases should lack a key, or that the synthetic key protects a real
owner.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.oracle_expected_reconcile import EXPECTED
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

KEYS = "conformance/oracle/keys.json"
_HEX = set("0123456789abcdef")


def _load(root: pathlib.Path) -> tuple[list[dict], dict[str, str]]:
    root = pathlib.Path(root)
    expected = json.loads((root / EXPECTED).read_text(encoding="utf-8"))["cases"]
    keys = json.loads((root / KEYS).read_text(encoding="utf-8"))["keys"]
    return expected, keys


def _shape_ok(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in _HEX for c in value)


def audit(root: pathlib.Path, expected: list[dict] | None = None,
          keys: dict[str, str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None or keys is None:
            expected, keys = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    expected_ids = {str(x.get("case", "")) for x in expected}
    key_ids = {str(x) for x in keys}
    missing_key = sorted(expected_ids - key_ids)
    unknown_key = sorted(key_ids - expected_ids)

    bad_shape = []
    for cid, value in sorted(keys.items()):
        if not _shape_ok(str(value)):
            bad_shape.append("%s (%s)" % (cid, str(value)[:12]))

    by_value: dict[str, list[str]] = {}
    for cid, value in keys.items():
        by_value.setdefault(str(value), []).append(str(cid))
    shared = sorted(", ".join(sorted(cids)) for value, cids in by_value.items()
                    if len(cids) > 1 and _shape_ok(str(value)))

    checks = [
        Check("keys:cases-match-expected", PASS if not missing_key and not unknown_key else FAIL,
              "registry cases match expected cases%s" % (
                  ("; missing keys: " + ", ".join(missing_key) if missing_key else "") +
                  ("; unknown keys: " + ", ".join(unknown_key) if unknown_key else ""))),
        Check("keys:hex-shape", PASS if not bad_shape else FAIL,
              "registry values are 64-character lowercase hex%s" % (
                  "; " + ", ".join(bad_shape) if bad_shape else "")),
        Check("keys:unique", PASS if not shared else FAIL,
              "registry values are case-unique%s" % (
                  "; shared: " + "; ".join(shared) if shared else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected, keys = _load(root)
    verdict, _ = audit(root, expected, keys)
    return json.dumps({"expected": len(expected), "keys": len(keys),
                       "verdict": verdict}, sort_keys=True)
