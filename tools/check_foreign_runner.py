"""Accept or refuse a foreign runner against docs/THIRD-RUNNER-SPEC.md."""

from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.foreign_runner import DEFAULT_VECTORS, Contract, check  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--command", required=True,
                    help="runner command line; use {request} where the request path goes")
    ap.add_argument("--timeout", type=float, default=10.0)
    args = ap.parse_args(argv)
    contract = Contract(tuple(args.command.split()), timeout=args.timeout)
    verdict, checks = check(contract, list(DEFAULT_VECTORS))
    for c in checks:
        print("%-8s %-24s %s" % (c.verdict, c.name, c.reason))
    print("%d vectors, %s" % (len(DEFAULT_VECTORS), verdict.upper()))
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
