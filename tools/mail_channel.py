"""Two ways a receipt can reach this repository, kept apart on purpose.

A receipt can come in through a pull request, or it can arrive by mail. Both end up in
`docs/independent-runs/`, and both are judged by the same slot. They are not the same
thing afterwards:

- through a pull request: the arrival has a window the provider assigned, so something
  outside this repository can say when it landed;
- by mail: nothing outside this repository says anything about it. It is a claim with a
  name on it, and it is recorded as `unbracketed`.

This page prints those two numbers side by side, because the failure to avoid is not
"we counted too few" - it is "the two got added together later, by someone in a hurry".

    python tools/mail_channel.py [--write|--check]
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
READING = ROOT / "docs" / "mail-channel.json"
PAGE = ROOT / "docs" / "MAIL-CHANNEL.md"


def build() -> dict:
    doc = json.loads(SLOT.read_text(encoding="utf-8")) if SLOT.is_file() else {}
    bracketed = doc.get("receipts_bracketed", 0)
    mail = doc.get("receipts_unbracketed", 0)
    accepted = doc.get("receipts_accepted", 0)
    return {
        "schema": "uibc-channel-split/1",
        "source": "docs/independent-run-slot.json",
        "channels": {
            "pull_request": {
                "runs": bracketed,
                "needs": "an arrival inside the window the provider gave its pull request",
                "what_it_is": ("a run placed in time by something outside this repository; it still "
                               "carries only the runner's own word about who ran it"),
            },
            "mail": {
                "runs": mail,
                "needs": "an arrival in ARRIVALS.json and nothing else",
                "what_it_is": ("a claim with a name on it - accepted, recorded, and not placeable in "
                               "time by anything we do not control"),
            },
        },
        "totals": {"accepted": accepted, "bracketed": bracketed, "unbracketed": mail},
        "check": ("bracketed + unbracketed == accepted: %s"
                  % (bracketed + mail == accepted)),
        "rule": ("the two channels are printed separately and are never added together; a mail "
                 "receipt does not become a bracketed one by being counted again"),
        "independent_party_runs": 0,
        "why_zero": ("neither channel has a receipt yet. The zero is not a scoring choice: the chair "
                     "is empty, and this page exists so that an empty chair cannot later be filled "
                     "by adding a number from the wrong column"),
    }


def render_md(doc: dict) -> str:
    ch = doc["channels"]
    out = ["# Two doors, two numbers", ""]
    out.append("A receipt reaches this repository one of two ways. Both are judged by the same slot, "
               "and afterwards they are not the same thing.")
    out.append("")
    out.append("| door | runs | what it needs | what it is |")
    out.append("|---|---|---|---|")
    out.append("| pull request | **%d** | %s | %s |" % (ch["pull_request"]["runs"],
                                                         ch["pull_request"]["needs"],
                                                         ch["pull_request"]["what_it_is"]))
    out.append("| mail | **%d** | %s | %s |" % (ch["mail"]["runs"], ch["mail"]["needs"],
                                               ch["mail"]["what_it_is"]))
    out.append("")
    out.append("Accepted in total: **%d**. Bracketed %d, unbracketed %d. %s." % (
        doc["totals"]["accepted"], doc["totals"]["bracketed"], doc["totals"]["unbracketed"],
        doc["check"]))
    out.append("")
    out.append("`independent_party_runs` on the standing page: **%d**. %s." % (
        doc["independent_party_runs"], doc["why_zero"]))
    out.append("")
    out.append("## The rule")
    out.append("")
    out.append(doc["rule"] + ".")
    out.append("")
    out.append("## Why this page exists")
    out.append("")
    out.append("The tempting failure is silent: mail receipts and pull-request receipts both live in "
               "`docs/independent-runs/`, both are `accepted_self_declared`, and a later summary that "
               "just says \"accepted: N\" would make the weaker door look like the stronger one. "
               "Printing them apart costs one table and removes that move.")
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
        print("written: mail-channel.json, MAIL-CHANNEL.md (%d bracketed, %d mail)"
              % (doc["totals"]["bracketed"], doc["totals"]["unbracketed"]))
        return 0
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ok = READING.is_file() and READING.read_text(encoding="utf-8") == fresh
        ok = ok and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        ok = ok and doc["totals"]["bracketed"] + doc["totals"]["unbracketed"] == doc["totals"]["accepted"]
        print("CHANNELS %s (%d bracketed + %d mail = %d accepted)"
              % ("OK" if ok else "FAIL", doc["totals"]["bracketed"], doc["totals"]["unbracketed"],
                 doc["totals"]["accepted"]))
        return 0 if ok else 1
    print("CHANNELS %d bracketed, %d mail" % (doc["totals"]["bracketed"], doc["totals"]["unbracketed"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
