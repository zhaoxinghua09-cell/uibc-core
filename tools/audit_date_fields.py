"""Every field this repository calls a date must be a date, or say why it is not."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.date_fields import audit, summary  # noqa: E402


def main():
    verdict, checks = audit(ROOT)
    for c in checks:
        print("%-24s %-8s %s" % (c.name, c.verdict, c.reason))
    print(summary(ROOT))
    print(verdict.upper())
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
