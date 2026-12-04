"""When a receipt landed here, written down by the person who let it land.

The slot can check that a receipt is shaped right, that it echoes an issued challenge,
and that its run time is not before that challenge existed. None of those say when the
file arrived. A receipt can claim it ran at any time after the issue - including a time
after it was already sitting in this repository.

So the merge is the other clock. Whoever lands a receipt writes its arrival here:

    python tools/record_arrival.py --file docs/independent-runs/<name>-01-allow.json \
        --arrived 2026-12-05T09:14:07Z --commit <sha>

The slot then refuses a receipt whose declared run time is later than its arrival:
a run cannot happen after the paper about it was filed. Both times end up in the
reading, so "ran seconds after the issue" and "ran a week after it" stay separable,
and so does "claims to have run after it arrived".

The file is committed, and `--check` rebuilds it from the receipts on disk: an entry
whose receipt is gone, or a receipt with no entry, is reported instead of ignored.

Run: python tools/record_arrival.py [--file PATH --arrived ISO --commit SHA] [--write|--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402
import independent_run_slot as slot  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs" / "independent-runs" / "ARRIVALS.json"
SCHEMA = "uibc-arrivals/1"


def load() -> dict:
    if not LOG.is_file():
        return {"schema": SCHEMA, "arrivals": {}}
    return json.loads(LOG.read_text(encoding="utf-8"))


def record(file_path: Path, arrived: str, commit: str, pr: int | None = None) -> dict:
    doc = load()
    receipt = json.loads(file_path.read_text(encoding="utf-8"))
    ran = slot._parse_utc((receipt.get("runner") or {}).get("run_at_utc"))
    got = slot._parse_utc(arrived)
    if ran is None:
        raise SystemExit("%s has no comparable runner.run_at_utc" % file_path.name)
    if got is None:
        raise SystemExit("--arrived must be %s, got %r" % (slot.TIME_FORMAT, arrived))
    if got < ran:
        raise SystemExit("this receipt claims it ran at %s, later than the arrival %s you are "
                         "recording - one of the two times is wrong"
                         % (receipt["runner"]["run_at_utc"], arrived))
    key = file_path.name
    if key not in doc["arrivals"] and any(a["run_at_utc"] == receipt["runner"]["run_at_utc"]
                                          for a in doc["arrivals"].values()):
        raise SystemExit("a receipt with this run time is already logged under another name")
    doc["arrivals"][key] = {
        "arrived_utc": arrived,
        "run_at_utc": receipt["runner"]["run_at_utc"],
        "commit": commit,
    }
    if pr:
        doc["arrivals"][key]["pr"] = pr
    return doc


def build() -> dict:
    doc = load()
    present = {p.name for p in slot._receipts(slot.SLOT)}
    recorded = set(doc["arrivals"])
    return {
        "schema": SCHEMA,
        "log": "docs/independent-runs/ARRIVALS.json",
        "arrivals": dict(sorted(doc["arrivals"].items())),
        "count": len(doc["arrivals"]),
        "receipts_without_an_arrival": sorted(present - recorded),
        "arrivals_without_a_receipt": sorted(recorded - present),
        "rule": ("a receipt's declared run time may not be later than the arrival recorded here; "
                 "the arrival is written by whoever lands the file, not by the runner"),
    }


def render_md(doc: dict) -> str:
    out = ["# When each receipt landed", ""]
    out.append("The slot can check a receipt's shape, its challenge and its own run time. It cannot "
               "know when the file arrived unless somebody writes that down at the merge. This is that "
               "list, and the slot refuses a receipt whose declared run is later than its arrival.")
    out.append("")
    if not doc["arrivals"]:
        out.append("**No receipt has landed yet, so this is empty.** An empty log is the honest state; "
                   "it is not `verified`, and it is not a placeholder to be filled later.")
    else:
        out.append("| receipt | ran at | arrived | commit |")
        out.append("|---|---|---|---|")
        for name, row in doc["arrivals"].items():
            out.append("| `%s` | %s | %s | `%s` |" % (
                name, row["run_at_utc"], row["arrived_utc"], (row.get("commit") or "-")[:12]))
    out.append("")
    if doc["receipts_without_an_arrival"]:
        out.append("Receipts with no arrival recorded: %s." % ", ".join(
            "`%s`" % n for n in doc["receipts_without_an_arrival"]))
        out.append("")
    if doc["arrivals_without_a_receipt"]:
        out.append("Arrivals whose receipt is no longer here: %s." % ", ".join(
            "`%s`" % n for n in doc["arrivals_without_a_receipt"]))
        out.append("")
    out.append("## The rule")
    out.append("")
    out.append(doc["rule"])
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--arrived")
    ap.add_argument("--commit", default="")
    ap.add_argument("--pr", type=int, help="the pull request the file came in through, if any")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.file:
        if not args.arrived:
            raise SystemExit("--file needs --arrived (%s)" % slot.TIME_FORMAT)
        doc = record(Path(args.file), args.arrived, args.commit, args.pr)
        write_lf(LOG, json.dumps(doc, indent=2, sort_keys=True) + "\n")
        print("recorded: %s arrived %s" % (Path(args.file).name, args.arrived))
    doc = build()
    if args.write:
        write_lf(LOG, json.dumps({k: v for k, v in doc.items()
                                  if k in ("schema", "arrivals")}, indent=2, sort_keys=True) + "\n")
        write_lf(ROOT / "docs" / "ARRIVALS.md", render_md(doc))
        print("written: ARRIVALS.json, ARRIVALS.md (%d arrivals)" % doc["count"])
    if args.check:
        committed = json.loads(LOG.read_text(encoding="utf-8"))
        ok = committed.get("arrivals", {}) == doc["arrivals"]
        md = ROOT / "docs" / "ARRIVALS.md"
        ok = ok and md.is_file() and md.read_text(encoding="utf-8") == render_md(doc)
        ok = ok and not doc["receipts_without_an_arrival"] and not doc["arrivals_without_a_receipt"]
        print("ARRIVALS %s (%d receipt(s) landed)" % ("OK" if ok else "FAIL", doc["count"]))
        return 0 if ok else 1
    print("ARRIVALS %d receipt(s) landed" % doc["count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
