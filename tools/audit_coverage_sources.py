"""Reconcile the two published statements about which case exercises which check."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.coverage_audit import audit, summary  # noqa: E402


def main():
    verdict, checks = audit(ROOT)
    for c in checks:
        print("%-8s %-18s %s" % (c.verdict, c.name, c.reason))
    print(summary(ROOT))
    print(verdict.upper())
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
