"""One open chair, and a validator that refuses to sit in it ourselves.

The standing page says "independent third-party runs: 0" and the bundle makes a
stranger's run possible. Both are still words until there is a place for a
stranger's receipt to land and something that judges it on arrival. This is that
place:

- `docs/independent-runs/` holds receipts a stranger sends back, one JSON per run.
- This tool validates each one and only then counts it. A receipt is refused if it
  does not carry its runner, if it was produced by one of our own dry runs, if the
  case is not one we shipped, or if its verdict disagrees with the case's own
  `expected.json`.
- `docs/independent-runs/TEMPLATE.json` is the shape to send back; it is never
  counted, and its fields are empty on purpose.

What acceptance does **not** mean: we do not verify the runner's identity. A
receipt is `self-declared`, and the tool records it as
`accepted_self_declared`, never as `verified`. Counting a stranger's word as a
verified fact would be the exact failure this repository exists to avoid.

Run: python tools/independent_run_slot.py [--write|--check]
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SLOT = ROOT / "docs" / "independent-runs"
JSON_OUT = ROOT / "docs" / "independent-run-slot.json"
MD_OUT = ROOT / "docs" / "INDEPENDENT-RUN-SLOT.md"

SCHEMA = "uibc-outsider-receipt/1"
MANIFEST = ROOT / "docs" / "outsider-bundle" / "MANIFEST.json"
CHALLENGE = SLOT / "CHALLENGE.json"
LEDGER = ROOT / "docs" / "independent-run-challenges.json"
PROVIDER = SLOT / "PROVIDER-EVENTS.json"
KNOWN_CASES = {"01-allow": "valid", "04-tampered": "invalid"}
OUR_OWN_LABELS = {"same_operator_dry_run", "unidentified", ""}


def ledger_entries() -> list[dict]:
    """The challenges that were actually issued upstream, by `tools/issue_challenge.py`."""
    if not LEDGER.is_file():
        return []
    try:
        return json.loads(LEDGER.read_text(encoding="utf-8")).get("challenges", [])
    except ValueError:
        return []


def _entry_for(sha: str, case: str) -> dict | None:
    if not sha:
        return None
    for entry in ledger_entries():
        if entry.get("sha256") == sha:
            return entry if case in (entry.get("nonces") or {}) else None
    return None


def challenge_bytes() -> bytes:
    return CHALLENGE.read_bytes() if CHALLENGE.is_file() else b""


def challenge_sha256() -> str:
    data = challenge_bytes()
    return hashlib.sha256(data).hexdigest() if data else ""


def expected_nonce(case: str) -> str:
    """The value a receipt has to echo for this case, derived from the bundle's challenge."""
    data = challenge_bytes()
    if not data:
        return ""
    return hashlib.sha256(data + b"|" + case.encode("utf-8")).hexdigest()[:32]


TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _parse_utc(text) -> datetime.datetime | None:
    """One accepted spelling of a time. A receipt that says `2026-12-03` or nothing at all
    is not a time we can compare, and a comparison we cannot make is not a tick."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.strptime(text.strip(), TIME_FORMAT).replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def _receipts(slot: Path) -> list[Path]:
    """Receipts only. `TEMPLATE.json`, the bundle's `CHALLENGE.json` and the issued
    `CHALLENGE-*.json` files are shapes, not runs."""
    if not slot.is_dir():
        return []
    shapes = {"TEMPLATE.json", "README.md", "ARRIVALS.json", "PROVIDER-EVENTS.json"}
    return sorted(p for p in slot.glob("*.json")
                  if p.name not in shapes and not p.name.startswith("CHALLENGE"))


def _manifest_sha256() -> str:
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest() if MANIFEST.is_file() else ""


def arrival_log() -> dict:
    """When each receipt landed, written by whoever merged it. Empty until one does."""
    path = SLOT / "ARRIVALS.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("arrivals", {})
    except ValueError:
        return {}



def provider_events() -> dict:
    """What the provider said about the pull requests our receipts came in through.

    Empty until somebody fetches one. An empty log is not a licence to count: a
    receipt with no window is recorded as `unbracketed`, not as a bracketed run.
    """
    if not PROVIDER.is_file():
        return {"pull_requests": {}}
    try:
        return json.loads(PROVIDER.read_text(encoding="utf-8"))
    except ValueError:
        return {"pull_requests": {}}


def bracket_status(arrival: dict | None, events: dict) -> dict:
    """Where the arrival sits relative to the pull request that carried it."""
    import arrival_third_clock  # noqa: PLC0415  (imports us back; defer until needed)

    return arrival_third_clock.judge({"_": arrival or {}}, events, "_")


def _validate(path: Path, arrivals: dict | None = None) -> dict:
    arrivals = arrival_log() if arrivals is None else arrivals
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return {"file": path.name, "accepted": False, "why": "not JSON: %s" % exc}
    runner = doc.get("runner") if isinstance(doc.get("runner"), dict) else {}
    name = (runner.get("name") or "").strip()
    attestation = (runner.get("attestation") or "").strip()
    case = doc.get("case")
    verdict = (doc.get("result") or {}).get("verdict")
    if doc.get("schema") != SCHEMA:
        return {"file": path.name, "accepted": False, "why": "schema is not %s" % SCHEMA}
    if attestation in OUR_OWN_LABELS or not name or name.lower() == "unidentified":
        return {"file": path.name, "accepted": False,
                "why": "the receipt does not name who ran it (name=%r, attestation=%r)" % (name, attestation)}
    if case not in KNOWN_CASES:
        return {"file": path.name, "accepted": False, "why": "case %r is not one we shipped" % (case,)}
    digest = doc.get("bundle", {}).get("manifest_sha256") if isinstance(doc.get("bundle"), dict) else None
    if digest != _manifest_sha256():
        return {"file": path.name, "accepted": False,
                "why": "the receipt does not say which bundle it came from (bundle.manifest_sha256=%r, "
                       "this bundle=%r)" % (digest, _manifest_sha256()[:16])}
    chal = doc.get("challenge") if isinstance(doc.get("challenge"), dict) else {}
    entry = _entry_for(chal.get("sha256"), case)
    if entry is None:
        return {"file": path.name, "accepted": False,
                "why": "the receipt echoes a challenge that was never issued (challenge.sha256=%r) - "
                       "the ledger at docs/independent-run-challenges.json has no such digest"
                       % (chal.get("sha256"),)}
    if chal.get("nonce") != entry["nonces"][case]:
        return {"file": path.name, "accepted": False,
                "why": "challenge.nonce %r is not the one derived for case %r under challenge %r (%r)"
                       % (chal.get("nonce"), case, entry.get("id"), entry["nonces"][case])}
    # When the run says it happened, and whether that could have followed the issuance.
    ran = _parse_utc(runner.get("run_at_utc"))
    if ran is None:
        return {"file": path.name, "accepted": False,
                "why": "the receipt does not say when it ran in a form we can compare "
                       "(runner.run_at_utc=%r, wanted %s)" % (runner.get("run_at_utc"), TIME_FORMAT)}
    issued = _parse_utc(entry.get("issued_utc"))
    if issued is None:
        return {"file": path.name, "accepted": False,
                "why": "challenge %r does not record when it was issued (%r), so the receipt's "
                       "time cannot be placed after it" % (entry.get("id"), entry.get("issued_utc"))}
    if ran < issued:
        return {"file": path.name, "accepted": False,
                "why": "the receipt says it ran at %s, before challenge %r was issued at %s - a run "
                       "cannot precede the value it echoes"
                       % (runner.get("run_at_utc"), entry.get("id"), entry.get("issued_utc"))}
    # When the file landed here, as recorded by the person who merged it.
    arrival = arrivals.get(path.name) if isinstance(arrivals, dict) else None
    if not isinstance(arrival, dict):
        return {"file": path.name, "accepted": False,
                "why": "no arrival is recorded for this receipt in docs/independent-runs/ARRIVALS.json - "
                       "a file that has not been logged as landed is not counted"}
    landed = _parse_utc(arrival.get("arrived_utc"))
    if landed is None:
        return {"file": path.name, "accepted": False,
                "why": "the arrival recorded for this receipt is not a time we can compare (%r)"
                       % (arrival.get("arrived_utc"),)}
    if ran > landed:
        return {"file": path.name, "accepted": False,
                "why": "the receipt says it ran at %s, after it landed here at %s - a run cannot "
                       "happen after the file about it arrived"
                       % (runner.get("run_at_utc"), arrival.get("arrived_utc"))}
    if verdict != KNOWN_CASES[case] or doc.get("agrees_with_expected") is not True:
        return {"file": path.name, "accepted": False,
                "why": "verdict %r does not agree with the case's expected %r" % (verdict, KNOWN_CASES[case])}
    return {
        "file": path.name,
        "accepted": True,
        "status": "accepted_self_declared",
        "runner": {"name": name, "org": runner.get("org", ""), "machine": runner.get("machine", ""),
                   "run_at_utc": runner.get("run_at_utc", "")},
        "case": case,
        "verdict": verdict,
        "challenge_id": entry.get("id"),
        "challenge_nonce": chal.get("nonce"),
        "challenge_issued_utc": entry.get("issued_utc"),
        "spent_at_utc": runner.get("run_at_utc"),
        "lag_seconds": int((ran - issued).total_seconds()),
        "arrived_utc": arrival.get("arrived_utc"),
        "arrived_after_run_seconds": int((landed - ran).total_seconds()),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "verified_by_us": False,
    }


def build(slot: Path | None = None, arrivals: dict | None = None,
          events: dict | None = None) -> dict:
    slot = slot or SLOT
    arrivals = arrival_log() if arrivals is None else arrivals
    events = provider_events() if events is None else events
    rows = [_validate(path, arrivals) for path in _receipts(slot)]
    # One challenge, one receipt per case. A second receipt echoing the same nonce for
    # the same case is a copy of a run already counted, so it is refused rather than
    # stacked on top of the first. The refusal is applied here because it is a property
    # of the slot's contents, not of any single file.
    spent: set = set()
    kept = []
    for row in rows:
        key = (row.get("challenge_id"), row.get("case"))
        if row["accepted"] and key in spent:
            kept.append({"file": row["file"], "accepted": False,
                         "why": "challenge %r was already spent on case %r by another receipt - "
                                "this is a second copy of a run, not a second run"
                                % (row.get("challenge_id"), row.get("case"))})
            continue
        if row["accepted"]:
            spent.add(key)
        kept.append(row)
    rows = kept
    accepted = [r for r in rows if r["accepted"]]
    # Ninth rule: a run counts only when something outside this repository brackets it.
    # A receipt that arrived by mail is still accepted as a claim - and recorded as one.
    for row in accepted:
        key = row["file"]
        b = bracket_status((arrivals or {}).get(key), events)
        row["bracket_status"] = b["status"]
        row["bracketed"] = b["status"] == "inside"
        row["bracket_why"] = b["why"]
        row["counted_as_independent"] = bool(row["bracketed"])
    entries = ledger_entries()
    consumed = sorted({r["challenge_id"] for r in accepted})
    return {
        "slot": "docs/independent-runs",
        "slots": 1,
        "template": "docs/independent-runs/TEMPLATE.json",
        "receipts_found": len(rows),
        "receipts_accepted": len(accepted),
        "receipts_bracketed": sum(1 for r in accepted if r["bracketed"]),
        "receipts_unbracketed": sum(1 for r in accepted if not r["bracketed"]),
        "receipts_refused": [r for r in rows if not r["accepted"]],
        "accepted": accepted,
        "occupied": bool(accepted),
        "challenge": {
            "ledger": "docs/independent-run-challenges.json",
            "issued": len(entries),
            "consumed": consumed,
            "open": [e.get("id") for e in entries if e.get("id") not in consumed],
            "spent": [{"challenge_id": r["challenge_id"], "case": r["case"],
                       "issued_utc": r["challenge_issued_utc"], "spent_at_utc": r["spent_at_utc"],
                       "lag_seconds": r["lag_seconds"]} for r in accepted],
            "bundle_challenge": {
                "path": "docs/independent-runs/CHALLENGE.json",
                "sha256": challenge_sha256(),
                "per_case_nonce": {case: expected_nonce(case) for case in sorted(KNOWN_CASES)},
            },
            "one_receipt_per_case": True,
            "arrivals": {
                "log": "docs/independent-runs/ARRIVALS.json",
                "recorded": len(arrivals),
                "receipts_without_an_arrival": sorted(
                    p.name for p in _receipts(slot) if p.name not in arrivals),
            },
            "time_rule": ("a receipt must say when it ran, in %s, and that time must not be earlier "
                          "than the date its challenge was issued nor later than the date the file "
                          "was recorded as having landed" % TIME_FORMAT),
        },
        "acceptance_means": (
            "the receipt names the bundle version it was made against, echoes a challenge that appears in "
            "the ledger (issued before the run, and not already spent on that case), says when it ran "
            "and that time sits between the issue and a recorded arrival, and agrees with the case it "
            "names"
        ),
        "acceptance_does_not_mean": (
            "that we verified who ran it, or that a command actually ran - the manifest digest and every "
            "issued challenge are public, so a receipt that reads the bundle without executing it can "
            "still pass. Copies that never read a bundle, values nobody issued, and second copies of a "
            "receipt already counted, are refused"
        ),
        "invite": ["docs/INVITE-RECEIPT-BUNDLE.md", "docs/INVITE-RECEIPT-BUNDLE.zh-CN.md"],
        "limit": (
            "A stranger who wants the chair filled has to send a file. Nothing in this repository can "
            "make that happen, and a receipt we wrote ourselves is refused by the rules above rather "
            "than counted. The challenge narrows what a copy can look like; it cannot make a person "
            "run the checker."
        ),
    }


def render_md(doc: dict) -> str:
    out = ["# The open chair for an independent run", ""]
    out.append("The bundle makes a stranger's run possible. This is where the receipt lands, and what "
               "happens when it does.")
    out.append("")
    if doc["occupied"]:
        out.append("**Chair filled: %d receipt(s) accepted.**" % doc["receipts_accepted"])
    else:
        out.append("**Chair empty: 0 receipts accepted.** That is the honest state, not a placeholder "
                   "we intend to fill ourselves.")
    out.append("")
    out.append("## What a receipt has to carry to be counted")
    out.append("")
    out.append("1. `schema` = `%s`." % SCHEMA)
    out.append("2. A runner: `runner.name` set, `runner.attestation` = `self-declared`. An `unidentified` "
               "runner or one of our own dry-run labels is refused.")
    out.append("3. A case we shipped (`01-allow` or `04-tampered`) and a verdict that agrees with that "
               "case's `expected.json`.")
    out.append("4. `bundle.manifest_sha256` equal to the manifest of this bundle version (%s). "
               "`verify.py` writes it; a receipt made against an older or edited bundle is refused."
               % (_manifest_sha256()[:16] or "missing"))
    out.append("5. `challenge.sha256` must be one that was **issued** - it has to appear in "
               "`docs/independent-run-challenges.json` (the bundle's own is `%s`) - and "
               "`challenge.nonce` must be the value derived for that case. A value nobody issued has "
               "nothing to match, so a receipt typed out of `TEMPLATE.json`, or one that never opened "
               "the bundle, is refused here." % (challenge_sha256()[:16] or "missing"))
    out.append("6. One counted run per challenge per case. A second copy of a receipt already counted is "
               "refused, and the ledger then says which challenges were spent: %d issued, %d spent, "
               "%d never spent." % (
                   doc["challenge"]["issued"], len(doc["challenge"]["consumed"]),
                   doc["challenge"]["issued"] - len(doc["challenge"]["consumed"])))
    out.append("7. `runner.run_at_utc` in `%s`, and not earlier than the date its challenge was issued. "
               "A receipt that cannot say when it ran, or that claims to have run before the value it "
               "echoes existed, is refused." % TIME_FORMAT)
    out.append("8. An arrival in `docs/independent-runs/ARRIVALS.json`, written by whoever merged the "
               "file, and not earlier than the run it describes. A receipt with no arrival is not "
               "counted, and a receipt claiming to have run after it landed is refused - nobody runs a "
               "checker after filing the paper about it. The reading keeps both numbers "
               "(`lag_seconds` from issue, `arrived_after_run_seconds` to arrival).")
    out.append("9. A pull request window around the arrival: when the file came in through a pull "
               "request, `docs/independent-runs/PROVIDER-EVENTS.json` has the opened and closed times "
               "the provider assigned, and the arrival has to fall between them. A receipt that "
               "arrived by mail has no window: it is **accepted as a claim and counted as "
               "`unbracketed`**, not as a run anything outside this repository can place in time. "
               "Right now: %d accepted, %d bracketed, %d unbracketed." % (
                   doc["receipts_accepted"], doc["receipts_bracketed"], doc["receipts_unbracketed"]))
    out.append("")
    if doc["receipts_refused"]:
        out.append("## Refused on arrival")
        out.append("")
        for row in doc["receipts_refused"]:
            out.append("- `%s` - %s" % (row["file"], row["why"]))
        out.append("")
    out.append("## What acceptance means, and what it does not")
    out.append("")
    out.append("Means: %s." % doc["acceptance_means"])
    out.append("")
    out.append("Does not mean: %s." % doc["acceptance_does_not_mean"])
    out.append("")
    out.append("## The limit")
    out.append("")
    out.append(doc["limit"])
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    doc = build()
    if args.write:
        write_lf(JSON_OUT, json.dumps(doc, indent=2, sort_keys=True) + "\n")
        write_lf(MD_OUT, render_md(doc))
        print("written: %s, %s" % (JSON_OUT.name, MD_OUT.name))
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("SLOT %s (%d/%d receipts accepted)" % ("OK" if ok else "FAIL",
                                                     doc["receipts_accepted"], doc["receipts_found"]))
        return 0 if ok else 1
    print("SLOT accepted %d/%d" % (doc["receipts_accepted"], doc["receipts_found"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
