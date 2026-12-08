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
import re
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
INVITE_CHALLENGE = ROOT / "docs" / "independent-runs" / "CHALLENGE-invite-1.json"

sys.path.insert(0, str(ROOT / "tools"))

from lfwrite import write_lf  # noqa: E402
import independent_run_slot as slot  # noqa: E402

UTF8_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


def _redact(text) -> str:
    """The reading records the refusal, not the clock. Times live in the ledger; a message
    copied here would put a wall clock into a file whose whole point is `--check`."""
    return UTF8_STAMP.sub("<utc>", text) if isinstance(text, str) else text


def _run_verify(work: Path, case: str, out: str, name: str, challenge: str | None = None) -> dict:
    cmd = [sys.executable, "verify.py", "--case", "cases/%s" % case, "--out", out,
           "--runner-name", name, "--runner-org", "(this repository)"]
    if challenge:
        cmd += ["--challenge", challenge]
    proc = subprocess.run(
        cmd,
        cwd=str(work), capture_output=True, text=True, timeout=120,
        env={**os.environ, "PYTHONPATH": "", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    receipt = json.loads((work / out).read_text(encoding="utf-8"))
    return {"case": case, "exit_code": proc.returncode, "verdict": receipt["result"]["verdict"],
            "agrees_with_expected": receipt["agrees_with_expected"], "path": out,
            "challenge_file": (receipt.get("challenge") or {}).get("file"),
            "stdout_tail": proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""}


def _arrivals(*paths: Path) -> dict:
    """What a merge would have written for these files: they landed when they were made."""
    out = {}
    for path in paths:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        ran = (receipt.get("runner") or {}).get("run_at_utc")
        out[path.name] = {"arrived_utc": ran, "run_at_utc": ran, "commit": "probe"}
    return out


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
        landed = _arrivals(*[work / r["path"] for r in runs])
        # what the slot does with the file that actually came out of the bundle
        judged = [slot._validate(work / r["path"], landed) for r in runs]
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
        challenged["runner"] = dict(fabricated["runner"], run_at_utc="2026-12-03T00:00:01Z")
        challenged["challenge"] = {
            "file": "CHALLENGE.json",
            "sha256": hashlib.sha256(challenge).hexdigest(),
            "nonce": hashlib.sha256(challenge + b"|01-allow").hexdigest()[:32],
        }
        (work / "fabricated-with-challenge.json").write_text(json.dumps(challenged), encoding="utf-8")
        fake2 = slot._validate(work / "fabricated-with-challenge.json",
                               _arrivals(work / "fabricated-with-challenge.json"))
        # a real receipt, backdated to before the challenge existed
        backdated = json.loads((work / runs[0]["path"]).read_text(encoding="utf-8"))
        backdated["runner"]["run_at_utc"] = "2020-01-01T00:00:00Z"
        (work / "backdated.json").write_text(json.dumps(backdated), encoding="utf-8")
        back = slot._validate(work / "backdated.json")
        # and a second copy of a receipt that was already counted
        replay_dir = Path(tempfile.mkdtemp())
        try:
            first = replay_dir / "a-first.json"
            second = replay_dir / "b-second-copy.json"
            shutil.copyfile(work / runs[0]["path"], first)
            shutil.copyfile(work / runs[0]["path"], second)
            replayed = slot.build(replay_dir, _arrivals(first) | _arrivals(second))
        finally:
            shutil.rmtree(replay_dir, ignore_errors=True)
        # a challenge nobody issued: a well-formed file with a digest that is not in the ledger
        unissued_doc = dict(fabricated)
        unissued_doc["challenge"] = {
            "file": "CHALLENGE-made-up.json",
            "sha256": hashlib.sha256(b"a challenge that was never issued").hexdigest(),
            "nonce": hashlib.sha256(b"a challenge that was never issued" + b"|01-allow").hexdigest()[:32],
        }
        (work / "fabricated-unissued.json").write_text(json.dumps(unissued_doc), encoding="utf-8")
        unissued = slot._validate(work / "fabricated-unissued.json")
        # an invitation challenge, passed with --challenge, on the same case
        invite_run = None
        invite = None
        if INVITE_CHALLENGE.is_file():
            shutil.copyfile(INVITE_CHALLENGE, work / INVITE_CHALLENGE.name)
            invite_run = _run_verify(work, "01-allow", "invite-receipt.json", "Invited (us)",
                                     challenge=INVITE_CHALLENGE.name)
            invite = slot._validate(work / invite_run["path"], _arrivals(work / invite_run["path"]))
        # both challenges counted side by side: one bundle challenge, one invitation
        parallel_dir = Path(tempfile.mkdtemp())
        try:
            left = parallel_dir / "bundle-challenge.json"
            shutil.copyfile(work / runs[0]["path"], left)
            if invite_run:
                right = parallel_dir / "invite-challenge.json"
                shutil.copyfile(work / invite_run["path"], right)
            parallel = slot.build(parallel_dir, _arrivals(left) | (
                _arrivals(right) if invite_run else {}))
        finally:
            shutil.rmtree(parallel_dir, ignore_errors=True)
        # and a second copy of the invitation's run
        invite_replay = None
        if invite_run:
            inj_dir = Path(tempfile.mkdtemp())
            try:
                one = inj_dir / "a-first.json"
                two = inj_dir / "b-second-copy.json"
                shutil.copyfile(work / invite_run["path"], one)
                shutil.copyfile(work / invite_run["path"], two)
                invite_replay = slot.build(inj_dir, _arrivals(one) | _arrivals(two))
            finally:
                shutil.rmtree(inj_dir, ignore_errors=True)
        # the same accepted receipt, once bracketed by a pull request window and once not
        # still open, so the upper bound is "last updated" rather than a merge time
        events = {"pull_requests": {"9101": {"created_at": "2026-12-02T00:00:00Z",
                                             "updated_at": "2027-01-01T00:00:00Z",
                                             "merged_at": None}}}
        bracket_dir = Path(tempfile.mkdtemp())
        try:
            key = "bracketed.json"
            shutil.copyfile(work / runs[0]["path"], bracket_dir / key)
            receipt = json.loads((bracket_dir / key).read_text(encoding="utf-8"))
            ran = receipt["runner"]["run_at_utc"]
            inside = slot.build(bracket_dir, {key: {"arrived_utc": ran, "run_at_utc": ran,
                                                    "commit": "probe", "pr": 9101}}, events)
            outside = slot.build(bracket_dir, {key: {"arrived_utc": ran, "run_at_utc": ran,
                                                     "commit": "probe"}}, events)
        finally:
            shutil.rmtree(bracket_dir, ignore_errors=True)
        # a receipt whose recorded arrival is earlier than the run it claims
        late_dir = Path(tempfile.mkdtemp())
        try:
            late = late_dir / "claims-a-late-run.json"
            shutil.copyfile(work / runs[0]["path"], late)
            late_arrivals = {late.name: {"arrived_utc": "2020-01-01T00:00:00Z",
                                         "run_at_utc": "2020-01-01T00:00:00Z",
                                         "commit": "probe"}}
            late_built = slot.build(late_dir, late_arrivals)
        finally:
            shutil.rmtree(late_dir, ignore_errors=True)
        blocked_runs = [r["case"] for r in runs
                        if r.get("verdict") == "blocked_missing_dependency"]
        return {
            "bundle": "docs/outsider-bundle.zip",
            "runs": runs,
            # A case that could not be read here is not a case that failed. The bundle
            # step already refuses to call a missing library a verdict; the loop used
            # to fold the same state into closed=False, so an interpreter without
            # `cryptography` was printed as a red loop rather than a blind one.
            "blocked": bool(blocked_runs),
            "blocked_runs": blocked_runs,
            "slot_verdicts": [
                {"case": j.get("case"), "accepted": j["accepted"],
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
                              "unpacked bundle, echoing the nonce it derives, and claiming a time one "
                              "second after the issue"),
                "accepted": fake2["accepted"],
                "meaning": ("the challenge and its date are public, so a fabricator who reads the bundle "
                            "can satisfy both. This is the boundary that remains, measured rather than "
                            "argued away: the time rule stops a receipt dated before the issue, not one "
                            "dated right after it"),
            },
            "backdating_probe": {
                "attempted": "the bundle's own accepted receipt, with its run time moved to before the issue",
                "accepted": back["accepted"],
                "why": _redact(back.get("why")),
                "meaning": ("a run cannot precede the value it echoes; a receipt that says it ran before "
                            "the challenge existed is refused, which is the one thing a timestamp can "
                            "settle by itself"),
            },
            "replay_probe": {
                "attempted": "the same accepted receipt written into the slot twice",
                "receipts_accepted": replayed["receipts_accepted"],
                "refused": [r["why"] for r in replayed["receipts_refused"]],
                "meaning": ("one challenge buys one counted run per case; a second copy is refused "
                            "instead of being stacked on the first"),
            },
            "unissued_challenge_probe": {
                "attempted": ("the same hand-typed receipt carrying a well-formed challenge whose "
                              "digest was never issued"),
                "accepted": unissued["accepted"],
                "why": unissued.get("why"),
                "meaning": ("the value has to appear in the ledger of issued challenges; a shape that "
                            "looks right is not enough"),
            },
            "bracket_probe": {
                "attempted": ("the same accepted receipt, its arrival recorded once inside the pull "
                              "request window and once with no pull request at all"),
                "bracketed": (inside["accepted"][0].get("bracketed") if inside["accepted"] else None),
                "counted_as_independent": (inside["accepted"][0].get("counted_as_independent")
                                           if inside["accepted"] else None),
                "unbracketed": (outside["accepted"][0].get("bracketed")
                                if outside["accepted"] else None),
                "meaning": ("a run counts when something outside this repository places it in time; "
                            "a receipt with no window is accepted as a claim and recorded as "
                            "unbracketed rather than added to the count"),
            },
            "arrival_probe": {
                "attempted": ("a correct receipt, recorded as having landed before the run it claims"),
                "accepted": bool(late_built["receipts_accepted"]),
                "why": _redact(late_built["receipts_refused"][0]["why"]) if late_built["receipts_refused"] else "",
                "meaning": ("the merge is the second clock: a receipt cannot claim a run later than the "
                            "date it was recorded as arriving, which is the one lie a runner cannot fix "
                            "by editing their own file"),
            },
            "invitation_probe": {
                "attempted": ("the same case, once with the challenge inside the bundle and once with "
                              "CHALLENGE-invite-1.json passed by --challenge"),
                "invite_accepted": None if invite is None else invite["accepted"],
                "invite_challenge_file": None if invite_run is None else invite_run["challenge_file"],
                "both_counted": parallel["receipts_accepted"],
                "meaning": ("two people can be invited at once without sharing a value: each challenge "
                            "buys its own counted run, and the ledger says which ones were spent"),
            },
            "invitation_replay": {
                "attempted": "the invitation's run written into the slot twice",
                "receipts_accepted": None if invite_replay is None else invite_replay["receipts_accepted"],
                "refused": [] if invite_replay is None else [r["why"] for r in invite_replay["receipts_refused"]],
            },
            "challenge_ledger": {
                "issued": len(slot.ledger_entries()),
                "spent_by_this_run": sorted({j["challenge_id"] for j in judged if j["accepted"]}),
                "unissued_challenge_refused": unissued["accepted"] is False,
                "two_challenges_two_runs": parallel["receipts_accepted"] == 2,
                "meaning": ("how many values were issued before this run, which this run spent, and "
                            "whether a value that was never issued is refused"),
            },
            "loop_closed": (
                all(r["agrees_with_expected"] for r in runs)
                and all(j["accepted"] for j in judged)
                and ours["accepted"] is False
                and anon["accepted"] is False
                and fake["accepted"] is False
                and fake2["accepted"] is True
                and back["accepted"] is False
                and replayed["receipts_accepted"] == 1
                and unissued["accepted"] is False
                and late_built["receipts_accepted"] == 0
                and bool(inside["accepted"]) and inside["accepted"][0]["bracketed"] is True
                and bool(outside["accepted"]) and outside["accepted"][0]["bracketed"] is False
                and (invite is None or (invite["accepted"] is True
                                        and parallel["receipts_accepted"] == 2
                                        and invite_replay["receipts_accepted"] == 1))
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
    back = doc["backdating_probe"]
    out.append("- %s -> **%s**." % (back["attempted"],
                                    "accepted" if back["accepted"] else "refused"))
    if back.get("why"):
        out.append("  - refused because: %s." % back["why"])
    out.append("  - %s." % back["meaning"])
    out.append("")
    replay = doc["replay_probe"]
    out.append("- %s -> **%d counted**, %s." % (
        replay["attempted"], replay["receipts_accepted"],
        "the second copy refused" if replay["refused"] else "nothing refused"))
    out.append("")
    unissued = doc["unissued_challenge_probe"]
    out.append("- %s -> **%s**. %s." % (
        unissued["attempted"], "accepted" if unissued["accepted"] else "refused", unissued["meaning"]))
    out.append("")
    bracket = doc["bracket_probe"]
    out.append("- %s -> bracketed **%s**, counted as independent **%s**; without a window **%s**. %s." % (
        bracket["attempted"], bracket["bracketed"], bracket["counted_as_independent"],
        bracket["unbracketed"], bracket["meaning"]))
    out.append("")
    arrival = doc["arrival_probe"]
    out.append("- %s -> **%s**." % (arrival["attempted"],
                                    "accepted" if arrival["accepted"] else "refused"))
    if arrival.get("why"):
        out.append("  - refused because: %s." % arrival["why"])
    out.append("  - %s." % arrival["meaning"])
    out.append("")
    invitation = doc["invitation_probe"]
    if invitation["invite_accepted"] is not None:
        out.append("- %s -> invitation **%s** (`%s`), both side by side **%d counted**. %s." % (
            invitation["attempted"],
            "accepted" if invitation["invite_accepted"] else "refused",
            invitation["invite_challenge_file"],
            invitation["both_counted"], invitation["meaning"]))
        rep = doc["invitation_replay"]
        out.append("- %s -> **%s counted**." % (
            rep["attempted"], rep["receipts_accepted"]))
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
    if doc.get("blocked"):
        print("LOOP BLOCKED: %s could not be read here (missing library); the loop is neither "
              "closed nor broken on this interpreter" % ", ".join(doc["blocked_runs"]))
        return 3
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("LOOP %s (closed=%s)" % ("OK" if ok else "FAIL", doc["loop_closed"]))
        return 0 if ok else 1
    print("LOOP closed=%s" % doc["loop_closed"])
    return 0 if doc["loop_closed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
