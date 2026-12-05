"""Reconcile the oracle README prose against the shipped expected corpus.

`conformance/oracle/README.md` tells a stranger how to read the oracle corpus.
Earlier oracle audits join expected records, keys, grounds, inputs, and basis
records to one another; they do not check that the prose still matches the
actual corpus. A stale sentence can survive every row-level join: the case count
can drift, or a newly introduced kind can be absent from the README's kind
vocabulary.

This module checks:

* the README's opening case count equals the number of expected cases;
* every `kind` used by expected records is documented in the README.

It does not verify every prose claim, quote the verifier semantics, or prove the
README's rebuilt corpus instructions reproduce the committed bytes; that
reproducibility remains the oracle reproducibility test's responsibility.
"""

from __future__ import annotations

import json
import pathlib
import re

from uibc_core.oracle_expected_reconcile import EXPECTED
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "summary"]

README = "conformance/oracle/README.md"
COUNT_RE = re.compile(r"^\s*(\d+)\s+cases\b", re.MULTILINE)
BACKTICK_KIND_RE = re.compile(r"`([a-z][a-z0-9-]*)`")


def _load(root: pathlib.Path) -> tuple[list[dict], str]:
    root = pathlib.Path(root)
    expected = json.loads((root / EXPECTED).read_text(encoding="utf-8"))["cases"]
    readme = (root / README).read_text(encoding="utf-8")
    return expected, readme


def audit(root: pathlib.Path, expected: list[dict] | None = None,
          readme: str | None = None) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    try:
        if expected is None or readme is None:
            expected, readme = _load(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("sources:readable", UNKNOWN, str(exc))]

    expected_count = len(expected)
    count_match = COUNT_RE.search(readme)
    readme_count = int(count_match.group(1)) if count_match else None
    count_mismatch: list[str] = []
    if readme_count is None:
        count_mismatch.append("README does not declare an opening case count")
    elif readme_count != expected_count:
        count_mismatch.append("README %d, expected %d" % (readme_count, expected_count))

    used_kinds = sorted({str(x.get("kind", "")) for x in expected if x.get("kind")})
    documented = set(BACKTICK_KIND_RE.findall(readme))
    missing_kinds = sorted(set(used_kinds) - documented)

    checks = [
        Check("readme:cases-count-accurate", PASS if not count_mismatch else FAIL,
              "README case count matches expected%s" % (
                  "; " + "; ".join(count_mismatch) if count_mismatch else "")),
        Check("readme:kinds-documented", PASS if not missing_kinds else FAIL,
              "README documents every expected kind%s" % (
                  "; missing: " + ", ".join(missing_kinds) if missing_kinds else "")),
    ]

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> str:
    expected, readme = _load(root)
    verdict, _ = audit(root, expected, readme)
    kinds = sorted({str(x.get("kind", "")) for x in expected if x.get("kind")})
    return json.dumps({"expected": len(expected), "kinds": kinds,
                       "verdict": verdict}, sort_keys=True)
