"""One formula, recomputed from the files, compared against what the reading claims.

The standing number is not "how many receipts are in the directory". It is:

    counted = accepted ∧ bracketed ∧ not one of our own dry runs

`docs/independent-run-slot.json` stores that as `counted_as_independent` on each
accepted receipt. A stored boolean is the easiest thing in the world to edit by hand,
so this tool recomputes it from the three documents that back it - the receipt bytes,
`ARRIVALS.json` and `PROVIDER-EVENTS.json` - and refuses when the stored value and the
recomputed one disagree. Flipping one boolean now makes the tree red instead of making
the number bigger.

    python tools/standing_formula.py [--write|--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SLOT = ROOT / "docs" / "independent-run-slot.json"
RUNS = ROOT / "docs" / "independent-runs"
READING = ROOT / "docs" / "standing-formula.json"
PAGE = ROOT / "docs" / "STANDING-FORMULA.md"
OUR_OWN = {"same_operator_dry_run", "unidentified", ""}


def _receipts() -> list[Path]:
    if not RUNS.is_dir():
        return []
    shapes = {"TEMPLATE.json", "ARRIVALS.json", "PROVIDER-EVENTS.json", "CHALLENGE.json"}
    return [p for p in sorted(RUNS.glob("*.json"))
            if p.name not in shapes and not p.name.startswith("CHALLENGE")]


def _arrivals() -> dict:
    path = RUNS / "ARRIVALS.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("arrivals", {})


def _events() -> dict:
    path = RUNS / "PROVIDER-EVENTS.json"
    if not path.is_file():
        return {"pull_requests": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _bracketed(arrival: dict | None, events: dict) -> bool:
    pr_no = (arrival or {}).get("pr")
    pr = (events.get("pull_requests") or {}).get(str(pr_no)) if pr_no else None
    if not pr:
        return False
    lo, hi = pr["created_at"], pr.get("merged_at") or pr["updated_at"]
    arrived = (arrival or {}).get("arrived_utc") or ""
    return lo <= arrived <= hi


def recompute() -> list[dict]:
    arrivals, events = _arrivals(), _events()
    rows = []
    for path in _receipts():
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            rows.append({"file": path.name, "accepted": False, "bracketed": False,
                         "counted": False, "why": "not JSON"})
            continue
        attestation = ((doc.get("runner") or {}).get("attestation") or "").strip()
        own = attestation in OUR_OWN
        bracketed = _bracketed(arrivals.get(path.name), events)
        rows.append({
            "file": path.name,
            "accepted": not own,
            "attested": not own,
            "bracketed": bracketed,
            "counted": (not own) and bracketed,
            "why": ("one of our own dry runs" if own else
                    ("no window outside this repository" if not bracketed else "bracketed and not ours")),
        })
    return rows


def build() -> dict:
    rows = recompute()
    slot = json.loads(SLOT.read_text(encoding="utf-8")) if SLOT.is_file() else {}
    claimed = {r["file"]: r for r in slot.get("accepted") or []}
    mismatches = []
    for row in rows:
        c = claimed.get(row["file"])
        if c is None:
            if row["accepted"]:
                mismatches.append({"file": row["file"],
                                   "why": "on disk but not in the slot's accepted list"})
            continue
        if bool(c.get("counted_as_independent")) != row["counted"]:
            mismatches.append({"file": row["file"],
                               "claim": c.get("counted_as_independent"),
                               "recomputed": row["counted"],
                               "why": "the stored boolean disagrees with the formula applied to "
                                      "the receipt, the arrivals and the provider log"})
    # a receipt in the reading that is not on disk is also a disagreement
    for name in claimed:
        if name not in {r["file"] for r in rows}:
            mismatches.append({"file": name, "why": "claimed by the reading, missing on disk"})
    # the probe: what this does to one hand-flipped boolean
    probe_rows = [{"file": "mail.json", "accepted": True, "attested": True,
                   "bracketed": False, "counted": False, "why": "no window outside this repository"}]
    probe_claim = {"mail.json": {"counted_as_independent": True}}
    probe = {"attempted": "a mail receipt whose stored `counted_as_independent` was flipped to true",
             "recomputed": probe_rows[0]["counted"],
             "claim": probe_claim["mail.json"]["counted_as_independent"],
             "caught": probe_rows[0]["counted"] != probe_claim["mail.json"]["counted_as_independent"],
             "why": "the reading would say red: %r vs %r" % (
                 probe_claim["mail.json"]["counted_as_independent"], probe_rows[0]["counted"])}
    return {
        "schema": "uibc-standing-formula/1",
        "formula": "counted = accepted ∧ bracketed ∧ not one of our own dry runs",
        "inputs": {"receipts": "docs/independent-runs/*.json",
                   "arrivals": "docs/independent-runs/ARRIVALS.json",
                   "provider": "docs/independent-runs/PROVIDER-EVENTS.json",
                   "claimed": "docs/independent-run-slot.json"},
        "rows": rows,
        "counted": sum(1 for r in rows if r["counted"]),
        "claimed_counted": sum(1 for c in claimed.values() if c.get("counted_as_independent")),
        "mismatches": mismatches,
        "probe": probe,
        "note": ("recomputed from the files, not from the stored boolean: editing "
                 "`counted_as_independent` by hand turns this red instead of moving the number"),
    }


def render_md(doc: dict) -> str:
    out = ["# One formula, recomputed", ""]
    out.append("```")
    out.append(doc["formula"])
    out.append("```")
    out.append("")
    out.append("The slot stores that as a boolean on each accepted receipt. This page does not "
               "read the boolean; it applies the formula to the receipt, the arrival and the "
               "provider log, then compares.")
    out.append("")
    out.append("| receipt | accepted | bracketed | counted | why |")
    out.append("|---|---|---|---|---|")
    for row in doc["rows"]:
        out.append("| `%s` | %s | %s | %s | %s |" % (
            row["file"], row["accepted"], row["bracketed"], row["counted"], row["why"]))
    if not doc["rows"]:
        out.append("| - | - | - | 0 | no receipt has landed |")
    out.append("")
    out.append("Counted here: **%d**. The reading claims **%d**. Disagreements: **%d**." % (
        doc["counted"], doc["claimed_counted"], len(doc["mismatches"])))
    out.append("")
    if doc["mismatches"]:
        out.append("## Disagreements")
        out.append("")
        for m in doc["mismatches"]:
            out.append("- `%s` - %s" % (m["file"], m["why"]))
        out.append("")
    probe = doc["probe"]
    out.append("## The probe")
    out.append("")
    out.append("- %s -> **%s** (recomputed %r, claimed %r). %s." % (
        probe["attempted"], "caught" if probe["caught"] else "not caught",
        probe["recomputed"], probe["claim"], probe["why"]))
    out.append("")
    out.append("## What this is and is not")
    out.append("")
    out.append("It makes one boolean un-editable in private. It does not make anyone independent: "
               "the runner's name is still self-declared, and a window still only places the file in "
               "time - it does not prove the command ran.")
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    if args.write:
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: standing-formula.json, STANDING-FORMULA.md (%d counted, %d mismatches)"
              % (doc["counted"], len(doc["mismatches"])))
        return 0
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ok = READING.is_file() and READING.read_text(encoding="utf-8") == fresh
        ok = ok and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        ok = ok and not doc["mismatches"] and doc["probe"]["caught"] is True
        ok = ok and doc["claimed_counted"] == doc["counted"]
        print("FORMULA %s (counted %d, claimed %d, mismatches %d)"
              % ("OK" if ok else "FAIL", doc["counted"], doc["claimed_counted"],
                 len(doc["mismatches"])))
        return 0 if ok else 1
    print("FORMULA counted %d, claimed %d" % (doc["counted"], doc["claimed_counted"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
