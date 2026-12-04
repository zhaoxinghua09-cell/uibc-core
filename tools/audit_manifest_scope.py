"""Print the manifest-scope audit: named cases judged, unnamed packages ignored, absences loud."""

from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from uibc_core.manifest_scope import audit, summary  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.root).resolve()
    verdict, checks = audit(root)
    for check in checks:
        print("%-34s %-8s %s" % (check.name, check.verdict, check.reason))
    print(summary(root))
    print(verdict.upper())
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
