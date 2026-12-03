"""Close the loop: a stranger's one command has to produce a file the slot counts.

Two halves were each tested on their own - the bundle produces a receipt, the slot
judges one - and nothing checked that the second half accepts what the first half
writes. This runs the shipped zip end to end: it unpacks it into a temporary
directory, runs `verify.py` as a subprocess exactly as the invite says, takes the
receipt that comes out, and puts it through the slot validator.

It also runs the case that matters for our own discipline: the same run, relabelled
`same_operator_dry_run`, must be refused. If that ever passes, a machine of ours
could fill the chair by editing a string, and the zero on the standing page would
stop meaning anything.

The reading records exit codes and verdicts only - no wall-clock, no machine name -
so `--check` can reproduce it byte for byte. What it cannot record is a real
stranger: this is us running our own bundle, and the reading says so.

Run: python tools/outsider_loop.py [--write|--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "docs" / "outsider-bundle.zip"
JSON_OUT = ROOT / "docs" / "outsider-loop.json"
MD_OUT = ROOT / "docs" / "OUTSIDER-LOOP.md"

sys.path.insert(0, str(ROOT / "tools"))

from lfwrite import write_lf  # noqa: E402
import independent_run_slot as slot  # noqa: E402


def _run_verify(work: Path, case: str, out: str, name: str) -> dict:
    proc = subprocess.run(
        [sys.executable, "verify.py", "--case", "cases/%s" % case, "--out", out,
         "--runner-name", name, "--runner-org", "(this repository)"],
        cwd=str(work), capture_output=True, text=True, timeout=120,
        env={**os.environ, "PYTHONPATH": "", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    receipt = json.loads((work / out).read_text(encoding="utf-8"))
    return {"case": case, "exit_code": proc.returncode, "verdict": receipt["result"]["verdict"],
            "agrees_with_expected": receipt["agrees_with_expected"], "path": out,
            "stdout_tail": proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""}


def build() -> dict:
    tmp = Path(tempfile.mkdtemp())
    try:
        with zipfile.ZipFile(ZIP) as z:
            z.extractall(tmp)
        inner = tmp / "outsider-bundle"
        work = inner if inner.is_dir() else tmp
        runs = [
            _run_verify(work, "01-allow", "allow-receipt.json", "Loop Check (us)"),
            _run_verify(work, "04-tampered", "tampered-receipt.json", "Loop Check (us)"),
        ]
        # what the slot does with the file that actually came out of the bundle
        judged = [slot._validate(work / r["path"]) for r in runs]
        # and with the same file relabelled as our own dry run - must be refused
        relabelled = json.loads((work / runs[0]["path"]).read_text(encoding="utf-8"))
        relabelled["runner"]["attestation"] = "same_operator_dry_run"
        (work / "ours.json").write_text(json.dumps(relabelled), encoding="utf-8")
        ours = slot._validate(work / "ours.json")
        # and with a receipt nobody signed a name onto
        unnamed = json.loads((work / runs[0]["path"]).read_text(encoding="utf-8"))
        unnamed["runner"]["name"] = "unidentified"
        unnamed["runner"]["attestation"] = "unidentified"
        (work / "anon.json").write_text(json.dumps(unnamed), encoding="utf-8")
        anon = slot._validate(work / "anon.json")
        # and what a receipt typed out by hand, without running anything, gets
        fabricated = {
            "schema": slot.SCHEMA, "case": "01-allow",
            "runner": {"name": "Nobody In Particular", "attestation": "self-declared"},
            "expected": "valid", "agrees_with_expected": True,
            "bundle": {"manifest_sha256": slot._manifest_sha256()},
            "result": {"verdict": "valid", "checks": {}},
        }
        (work / "fabricated.json").write_text(json.dumps(fabricated), encoding="utf-8")
        fake = slot._validate(work / "fabricated.json")
        # the same fabrication, this time reading the challenge out of the unpacked bundle
        challenge = (work / "CHALLENGE.json").read_bytes()
        challenged = dict(fabricated)
        challenged["challenge"] = {
            "file": "CHALLENGE.json",
            "sha256": hashlib.sha256(challenge).hexdigest(),
            "nonce": hashlib.sha256(challenge + b"|01-allow").hexdigest()[:32],
        }
        (work / "fabricated-with-challenge.json").write_text(json.dumps(challenged), encoding="utf-8")
        fake2 = slot._validate(work / "fabricated-with-challenge.json")
        # and a second copy of a receipt that was already counted
        replay_dir = Path(tempfile.mkdtemp())
        try:
            shutil.copyfile(work / runs[0]["path"], replay_dir / "a-first.json")
            shutil.copyfile(work / runs[0]["path"], replay_dir / "b-second-copy.json")
            replayed = slot.build(replay_dir)
        finally:
            shutil.rmtree(replay_dir, ignore_errors=True)
        return {
            "bundle": "docs/outsider-bundle.zip",
            "runs": runs,
            "slot_verdicts": [
                {"case": j["case"], "accepted": j["accepted"],
                 "status": j.get("status"), "verified_by_us": j.get("verified_by_us")}
                for j in judged
            ],
            "our_own_dry_run": {"accepted": ours["accepted"], "why": ours.get("why")},
            "unnamed_run": {"accepted": anon["accepted"], "why": anon.get("why")},
            "fabrication_probe": {
                "attempted": "the receipt's fields copied out by hand, nothing run",
                "accepted": fake["accepted"],
                "why": fake.get("why"),
                "meaning": ("a copy that never opened the bundle has no challenge to echo, so it is "
                            "refused; acceptance is still a shape judgement, not proof that a command "
                            "executed"),
            },
            "challenge_probe": {
                "attempted": ("the same hand-typed receipt, this time reading CHALLENGE.json out of the "
                              "unpacked bundle and echoing the nonce it derives"),
                "accepted": fake2["accepted"],
                "meaning": ("the challenge is public, so a fabricator who reads the bundle can still "
                            "satisfy it. This is the boundary that remains, measured rather than "
                            "argued away"),
            },
            "replay_probe": {
                "attempted": "the same accepted receipt written into the slot twice",
                "receipts_accepted": replayed["receipts_accepted"],
                "refused": [r["why"] for r in replayed["receipts_refused"]],
                "meaning": ("one challenge buys one counted run per case; a second copy is refused "
                            "instead of being stacked on the first"),
            },
            "loop_closed": (
                all(r["agrees_with_expected"] for r in runs)
                and all(j["accepted"] for j in judged)
                and ours["accepted"] is False
                and anon["accepted"] is False
                and fake["accepted"] is False
                and replayed["receipts_accepted"] == 1
            ),
            "what_this_is": (
                "The bundle's own output fed to the slot, run by us. It shows the two halves fit "
                "together; it is not a stranger's run and does not move independent_party_runs."
            ),
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def render_md(doc: dict) -> str:
    out = ["# Does the bundle's receipt actually reach the chair?", ""]
    out.append("Unpack the shipped zip, run `verify.py` as the invite says, take the file that comes "
               "out, hand it to the slot validator. That is the whole experiment, and it is run here "
               "as a subprocess rather than argued.")
    out.append("")
    out.append("| case | exit code | verdict | agrees | slot |")
    out.append("|---|---|---|---|---|")
    for run, verdict in zip(doc["runs"], doc["slot_verdicts"]):
        out.append("| `%s` | %d | `%s` | %s | %s |" % (
            run["case"], run["exit_code"], run["verdict"],
            "yes" if run["agrees_with_expected"] else "no",
            verdict["status"] if verdict["accepted"] else "refused"))
    out.append("")
    out.append("## The two refusals that keep the chair honest")
    out.append("")
    out.append("- The same valid receipt relabelled `same_operator_dry_run`: **%s** - %s" % (
        "accepted" if doc["our_own_dry_run"]["accepted"] else "refused",
        doc["our_own_dry_run"]["why"] or "it was counted, which would break the zero"))
    out.append("- The same receipt with nobody's name on it: **%s** - %s" % (
        "accepted" if doc["unnamed_run"]["accepted"] else "refused",
        doc["unnamed_run"]["why"] or "it was counted, which would break the zero"))
    out.append("")
    out.append("## The hole we measured instead of asserting")
    out.append("")
    probe = doc["fabrication_probe"]
    out.append("- %s -> **%s**." % (probe["attempted"], "accepted" if probe["accepted"] else "refused"))
    if probe.get("why"):
        out.append("  - refused because: %s." % probe["why"])
    out.append("- %s." % probe["meaning"])
    out.append("")
    chal = doc["challenge_probe"]
    out.append("- %s -> **%s**. %s." % (
        chal["attempted"], "accepted" if chal["accepted"] else "refused", chal["meaning"]))
    out.append("")
    replay = doc["replay_probe"]
    out.append("- %s -> **%d counted**, %s." % (
        replay["attempted"], replay["receipts_accepted"],
        "the second copy refused" if replay["refused"] else "nothing refused"))
    out.append("")
    out.append("## What this does and does not establish")
    out.append("")
    out.append(doc["what_this_is"])
    out.append("")
    out.append("Either refusal turning into an acceptance is the failure this page exists to catch: "
               "a machine of ours could then fill the chair by editing one string, and the zero on the "
               "standing page would stop meaning anything.")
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
        print("LOOP %s (closed=%s)" % ("OK" if ok else "FAIL", doc["loop_closed"]))
        return 0 if ok else 1
    print("LOOP closed=%s" % doc["loop_closed"])
    return 0 if doc["loop_closed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
