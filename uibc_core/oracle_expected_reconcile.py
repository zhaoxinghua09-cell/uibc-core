"""Reconcile oracle expected records against oracle grounds and case directories.

`conformance/oracle/expected.json` declares, for each oracle package, whether the
verifier should accept it and, for a rejected package, which check should fail
first. `conformance/oracle/grounds.json` records the rejected oracle cases that
the coverage table joins to S-numbers. Existing coverage audits compare those
grounds against the coverage table; they do not check that the expected record
itself is internally consistent and that every rejected expected case has a
matching ground.

This module checks:

* expected case ids are unique and join to an oracle case directory;
* a `PASS` expected case has no `expected_first_fail`;
* a `FAIL` expected case has a non-empty `expected_first_fail`;
* every first-fail check id joins to the evidence index;
* every ground case appears in expected;
* each ground check agrees with the expected first-fail check;
* every FAIL expected case has a ground record.

It does not verify that the oracle package bytes actually exercise the check,
and it does not judge the ground `basis` text.

Controls on synthetic expected/grounds/index/directory sets: a duplicate case id,
a missing oracle directory, a PASS case carrying a first fail, a FAIL case
missing one, an unknown first-fail id, a ground case outside expected, a
ground check mismatch, and a FAIL case without grounds are each named.
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.coverage_title_reconcile import parse_index
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

EXPECTED = "conformance/oracle/expected.json"
GROUNDS = "conformance/oracle/grounds.json"
INDEX = "docs/EVIDENCE-INDEX.md"
ORACLE_CASES = "conformance/oracle/cases"


def _load(root: pathlib.Path) -> tuple[dict, list[dict], dict[str, str], set[str]]:
    root = pathlib.Path(root)
    expected = json.loads((root / EXPECTED).read_text(encoding="utf-8"))
    grounds = json.loads((root / GROUNDS).read_text(encoding="utf-8"))["cases"]
    index = parse_index((root / INDEX).read_text(encoding="utf-8"))
    cases = {p.name for p in (root / ORACLE_CASES).iterdir() if p.is_dir()}
    return expected, grounds, index, cases


def audit(root: pathlib.Path, expected: dict | None = None,
          grounds: list[dict] | None = None, index: dict[str, str] | None = None,
          oracle_dirs: set[str] | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None or grounds is None or index is None or oracle_dirs is None:
            expected, grounds, index, oracle_dirs = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    entries = expected.get("cases") or []
    ids = [str(x.get("case", "")) for x in entries]
    duplicates = sorted({cid for cid in ids if ids.count(cid) > 1 and cid})
    missing_dirs = sorted({cid for cid in ids if cid and cid not in oracle_dirs})

    pass_with_fail: list[str] = []
    fail_without_fail: list[str] = []
    unknown_fail: list[str] = []
    fail_without_ground: list[str] = []
    expected_by_case = {str(x.get("case", "")): x for x in entries}

    for entry in entries:
        cid = str(entry.get("case", ""))
        verdict = str(entry.get("expected_verdict", ""))
        first = entry.get("expected_first_fail")
        if verdict == "PASS":
            if first:
                pass_with_fail.append(cid)
        elif verdict == "FAIL":
            if not first:
                fail_without_fail.append(cid)
            elif str(first) not in index:
                unknown_fail.append("%s (%s)" % (cid, first))
        else:
            fail_without_fail.append("%s (verdict %r)" % (cid, verdict))

    grounds_by_case = {str(x.get("case", "")): str(x.get("check", "")) for x in grounds}
    grounds_outside = sorted(set(grounds_by_case) - set(expected_by_case))
    check_mismatch: list[str] = []
    for cid, check in sorted(grounds_by_case.items()):
        if cid in expected_by_case:
            want = str(expected_by_case[cid].get("expected_first_fail", ""))
            if check != want:
                check_mismatch.append("%s (ground %s, expected %s)" % (cid, check, want))

    for entry in entries:
        cid = str(entry.get("case", ""))
        if str(entry.get("expected_verdict", "")) == "FAIL" and cid not in grounds_by_case:
            fail_without_ground.append(cid)

    checks = [
        Check("cases:ids-unique", PASS if not duplicates else FAIL,
              "expected oracle case ids are unique%s" % (
                  "; duplicates: " + ", ".join(duplicates) if duplicates else "")),
        Check("cases:ids-exist", PASS if not missing_dirs else FAIL,
              "expected oracle case ids join to oracle directories%s" % (
                  "; missing: " + ", ".join(missing_dirs) if missing_dirs else "")),
        Check("pass:without-first-fail", PASS if not pass_with_fail else FAIL,
              "PASS cases carry no first-fail check%s" % (
                  "; " + ", ".join(pass_with_fail) if pass_with_fail else "")),
        Check("fail:first-fail-present", PASS if not fail_without_fail else FAIL,
              "FAIL cases carry a first-fail check%s" % (
                  "; " + ", ".join(fail_without_fail) if fail_without_fail else "")),
        Check("first-fail:ids-known", PASS if not unknown_fail else FAIL,
              "first-fail checks join to the index%s" % (
                  "; " + ", ".join(unknown_fail) if unknown_fail else "")),
        Check("grounds:subset-expected", PASS if not grounds_outside else FAIL,
              "every ground case appears in expected%s" % (
                  "; outside: " + ", ".join(grounds_outside) if grounds_outside else "")),
        Check("grounds:first-fail-agree", PASS if not check_mismatch else FAIL,
              "ground checks agree with expected first fails%s" % (
                  "; " + "; ".join(check_mismatch) if check_mismatch else "")),
        Check("fail:grounds-present", PASS if not fail_without_ground else FAIL,
              "every FAIL expected case has a ground record%s" % (
                  "; missing: " + ", ".join(fail_without_ground) if fail_without_ground else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected, grounds, _, _ = _load(root)
    entries = expected.get("cases") or []
    rejects = sum(1 for x in entries if x.get("expected_verdict") == "FAIL")
    accepts = len(entries) - rejects
    verdict, _ = audit(root, expected, grounds)
    return json.dumps({"expected": len(entries), "grounds": len(grounds),
                       "accept": accepts, "reject": rejects, "verdict": verdict},
                      sort_keys=True)
