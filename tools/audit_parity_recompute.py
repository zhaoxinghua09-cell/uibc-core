"""Does every published parity row reproduce from that case alone?"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.parity_recompute import audit, summary  # noqa: E402


def main():
    verdict, checks = audit(ROOT)
    for c in checks:
        print("%-30s %-6s %s" % (c.name, c.verdict, c.reason))
    print(summary(ROOT))
    print(verdict.upper())
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
