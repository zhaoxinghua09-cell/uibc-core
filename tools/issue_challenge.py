"""One issued challenge per invitation, and a ledger that says when each was issued.

Round 124 gave the bundle a single challenge, so a receipt could be checked against
"the" challenge. That works for one bundle but not for invitations: two strangers
both need a value that existed before their run, and the slot has to be able to tell
"issued on Tuesday, spent on Tuesday" from "typed out of nothing".

This tool owns that list. It reads every `docs/independent-runs/CHALLENGE*.json`,
takes their digests and the per-case nonces derived from them, and writes
`docs/independent-run-challenges.json` plus a readable page. The slot reads the same
file, so a receipt can only be counted against a challenge that appears here.

Issue one:

    python tools/issue_challenge.py --issue invite-2 --issued 2026-12-03 --note "to the reviewer"

That writes `docs/independent-runs/CHALLENGE-invite-2.json` with a nonce derived from
the id, the date and the note - reproducible, so `--check` rebuilds the same ledger.
The file is what gets attached to the invitation; it is public, and its publicness is
stated in the page rather than hidden.

Run: python tools/issue_challenge.py [--issue ID --issued DATE --note TEXT] [--write|--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "docs" / "independent-runs"
LEDGER = ROOT / "docs" / "independent-run-challenges.json"
MD_OUT = ROOT / "docs" / "CHALLENGE-LEDGER.md"

SCHEMA = "uibc-challenge-ledger/1"
CASES = ("01-allow", "04-tampered")


def nonce_for(data: bytes, case: str) -> str:
    """The per-case value a receipt has to echo. One formula, used by the checker too."""
    return hashlib.sha256(data + b"|" + case.encode("utf-8")).hexdigest()[:32]


def challenge_files() -> list[Path]:
    return sorted((p for p in DIR.glob("CHALLENGE*.json")), key=lambda p: p.name)


def challenge_id(path: Path) -> str:
    stem = path.stem
    if stem == "CHALLENGE":
        return "bundle"
    return stem[len("CHALLENGE-"):]


def issue(challenge_id_: str, issued: str, note: str) -> Path:
    if not challenge_id_ or challenge_id_ == "bundle":
        raise SystemExit("an issued challenge needs an id other than 'bundle'")
    path = DIR / ("CHALLENGE-%s.json" % challenge_id_)
    if path.exists():
        raise SystemExit("%s already exists; a challenge is issued once" % path.name)
    nonce = hashlib.sha256(
        ("uibc-challenge|%s|%s|%s" % (challenge_id_, issued, note)).encode("utf-8")).hexdigest()[:24]
    doc = {
        "schema": "uibc-run-challenge/1",
        "nonce": nonce,
        "issued_utc": issued,
        "one_receipt_per_case": True,
        "per_case_rule": "the nonce a receipt has to carry is sha256(these bytes + b'|' + the case name), "
                         "first 32 hex characters",
        "why": note,
    }
    write_lf(path, json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return path


def build() -> dict:
    entries = []
    for path in challenge_files():
        data = path.read_bytes()
        try:
            doc = json.loads(data.decode("utf-8"))
        except ValueError as exc:
            raise SystemExit("%s is not JSON: %s" % (path.name, exc))
        entries.append({
            "id": challenge_id(path),
            "file": path.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(data).hexdigest(),
            "issued_utc": doc.get("issued_utc", ""),
            "nonce": doc.get("nonce", ""),
            "nonces": {case: nonce_for(data, case) for case in CASES},
            "what_signed_this_off": doc.get("why", ""),
        })
    return {
        "schema": SCHEMA,
        "challenges": entries,
        "count": len(entries),
        "per_case_nonce_rule": "sha256(challenge bytes + '|' + case name), first 32 hex",
        "boundary": (
            "a challenge is public: the ledger proves a value was issued before a run and that it was "
            "spent once, not that a command executed"
        ),
    }


def render_md(doc: dict) -> str:
    out = ["# Issued challenges, and which of them were spent", ""]
    out.append("A receipt is counted only against a challenge that appears here. A value nobody issued "
               "is refused, and a challenge that already bought a counted run refuses a second one.")
    out.append("")
    out.append("**%d issued.**" % doc["count"])
    out.append("")
    out.append("| id | file | issued | digest |")
    out.append("|---|---|---|---|")
    for entry in doc["challenges"]:
        out.append("| `%s` | `%s` | %s | `%s` |" % (
            entry["id"], Path(entry["file"]).name, entry["issued_utc"] or "-", entry["sha256"][:16]))
    out.append("")
    out.append("Per-case nonce: %s." % doc["per_case_nonce_rule"])
    out.append("")
    out.append("## What the ledger does not prove")
    out.append("")
    out.append(doc["boundary"])
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue")
    ap.add_argument("--issued", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.issue:
        if not args.issued:
            raise SystemExit("--issue needs --issued (a date), so the ledger says when it existed")
        print("issued: %s" % issue(args.issue, args.issued, args.note).relative_to(ROOT).as_posix())
    doc = build()
    if args.write:
        write_lf(LEDGER, json.dumps(doc, indent=2, sort_keys=True) + "\n")
        write_lf(MD_OUT, render_md(doc))
        print("written: %s, %s (%d challenges)" % (LEDGER.name, MD_OUT.name, doc["count"]))
    if args.check:
        ok = json.loads(LEDGER.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("CHALLENGES %s (%d issued)" % ("OK" if ok else "FAIL", doc["count"]))
        return 0 if ok else 1
    print("CHALLENGES %d issued" % doc["count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
