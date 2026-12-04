"""Re-read the repository and refuse any reason whose locator does not resolve."""

from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.reason_locator import audit, load  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(ROOT / "docs" / "CLAIM-REASONS.json"))
    args = ap.parse_args(argv)
    reasons = load(pathlib.Path(args.file))
    verdict, checks = audit(ROOT, reasons)
    for check in checks:
        print("%-8s %-24s %s" % (check.verdict, check.name, check.reason))
    print("%d reasons, %s" % (len(reasons), verdict.upper()))
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
