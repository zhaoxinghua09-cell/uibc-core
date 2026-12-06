"""Compare a runner's answers against the frozen corpus table."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from uibc_core.parity_table import Table, Case, check, load, summarise  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default=str(ROOT / "docs" / "PARITY-TABLE.json"))
    ap.add_argument("--actual", required=True, help="JSON with a rows[] list of {id, verdict, reported}")
    args = ap.parse_args(argv)
    table = load(pathlib.Path(args.table))
    raw = json.loads(pathlib.Path(args.actual).read_text(encoding="utf-8"))
    rows = raw.get("rows", raw.get("cases", []))
    if isinstance(rows, list) and rows and "id" not in rows[0] and isinstance(rows[0], (list, tuple)):
        rows = [{"id": r[0], "verdict": r[1], "reported": r[2] if len(r) > 2 else []} for r in rows]
    actual = Table("", "", tuple(Case(r["id"], r["verdict"], tuple(sorted(r.get("reported", [])))) for r in rows), "")
    verdict, checks = check(ROOT, table, actual)
    for c in checks:
        if c.verdict != "pass":
            print("%-8s %-18s %s" % (c.verdict, c.name, c.reason))
    print("table:", summarise(table))
    print(verdict.upper())
    return 0 if verdict == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
