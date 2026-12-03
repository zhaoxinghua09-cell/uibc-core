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
KNOWN_CASES = {"01-allow": "valid", "04-tampered": "invalid"}
OUR_OWN_LABELS = {"same_operator_dry_run", "unidentified", ""}


def challenge_bytes() -> bytes:
    return CHALLENGE.read_bytes() if CHALLENGE.is_file() else b""


def challenge_sha256() -> str:
    data = challenge_bytes()
    return hashlib.sha256(data).hexdigest() if data else ""


def expected_nonce(case: str) -> str:
    """The value a receipt has to echo for this case, derived from the open challenge."""
    data = challenge_bytes()
    if not data:
        return ""
    return hashlib.sha256(data + b"|" + case.encode("utf-8")).hexdigest()[:32]


def _receipts(slot: Path) -> list[Path]:
    """Receipts only. `TEMPLATE.json` and the open `CHALLENGE.json` are shapes, not runs."""
    if not slot.is_dir():
        return []
    shapes = {"TEMPLATE.json", "CHALLENGE.json", "README.md"}
    return sorted(p for p in slot.glob("*.json") if p.name not in shapes)


def _manifest_sha256() -> str:
    return hashlib.sha256(MANIFEST.read_bytes()).hexdigest() if MANIFEST.is_file() else ""


def _validate(path: Path) -> dict:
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
    if not chal.get("sha256") or chal.get("sha256") != challenge_sha256():
        return {"file": path.name, "accepted": False,
                "why": "the receipt does not echo the open challenge (challenge.sha256=%r, open challenge=%r)"
                       % (chal.get("sha256"), challenge_sha256()[:16])}
    if chal.get("nonce") != expected_nonce(case):
        return {"file": path.name, "accepted": False,
                "why": "challenge.nonce %r is not the one issued for case %r (%r)"
                       % (chal.get("nonce"), case, expected_nonce(case))}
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
        "challenge_nonce": chal.get("nonce"),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "verified_by_us": False,
    }


def build(slot: Path | None = None) -> dict:
    slot = slot or SLOT
    rows = [_validate(path) for path in _receipts(slot)]
    # One challenge, one receipt per case. A second receipt echoing the same nonce for
    # the same case is a copy of a run already counted, so it is refused rather than
    # stacked on top of the first. The refusal is applied here because it is a property
    # of the slot's contents, not of any single file.
    spent: set = set()
    kept = []
    for row in rows:
        key = (row.get("challenge_nonce"), row.get("case"))
        if row["accepted"] and key in spent:
            kept.append({"file": row["file"], "accepted": False,
                         "why": "the challenge for case %r was already spent by another receipt - "
                                "this is a second copy of a run, not a second run" % (row.get("case"),)})
            continue
        if row["accepted"]:
            spent.add(key)
        kept.append(row)
    rows = kept
    accepted = [r for r in rows if r["accepted"]]
    return {
        "slot": "docs/independent-runs",
        "slots": 1,
        "template": "docs/independent-runs/TEMPLATE.json",
        "receipts_found": len(rows),
        "receipts_accepted": len(accepted),
        "receipts_refused": [r for r in rows if not r["accepted"]],
        "accepted": accepted,
        "occupied": bool(accepted),
        "challenge": {
            "path": "docs/independent-runs/CHALLENGE.json",
            "sha256": challenge_sha256(),
            "per_case_nonce": {case: expected_nonce(case) for case in sorted(KNOWN_CASES)},
            "one_receipt_per_case": True,
        },
        "acceptance_means": (
            "the receipt names the bundle version it was made against, echoes the challenge that was "
            "issued before the run, and agrees with the case it names"
        ),
        "acceptance_does_not_mean": (
            "that we verified who ran it, or that a command actually ran - the manifest digest and the "
            "challenge are both public, so a receipt that reads the bundle without executing it can "
            "still pass. Copies that never read the bundle, and second copies of a receipt already "
            "counted, are refused"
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
    out.append("5. `challenge.sha256` equal to the open challenge (%s), and `challenge.nonce` equal to "
               "the one issued for that case. The challenge existed before the run, so a receipt copied "
               "out of `TEMPLATE.json` - or one that never opened the bundle - has no value to put here."
               % (challenge_sha256()[:16] or "missing"))
    out.append("6. One receipt per challenge per case. A second copy of a receipt already counted is "
               "refused; stacking copies does not add runs.")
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
