"""Do the metamorphic relations hold, and does the control prove they can be seen?"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.metamorphic import audit, summary  # noqa: E402


def main():
    verdict, checks = audit()
    for c in checks:
        print("%-18s %-8s %s" % (c.name, c.verdict, c.reason))
    print(summary())
    print(verdict.upper())
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
