"""Is this tree one release, or three? Run before publishing, and in CI."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.release_identity import check_identity, versions_in  # noqa: E402


def main():
    versions = versions_in(ROOT)
    verdict, checks = check_identity(versions)
    for label, value in sorted(versions.items()):
        print("%-8s %s" % (label, value))
    for check in checks:
        print("%-8s %-20s %s" % (check.verdict, check.name, check.reason))
    print(verdict.upper())
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
