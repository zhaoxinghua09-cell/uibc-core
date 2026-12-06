"""Break a sealed artefact six ways and see whether the verifier kills each one.

The rest of this repository checks whether a seal *passes* on good input. That
is the easy half: a verifier that returns 0 on everything also passes. This tool
asks the other question - does the check actually reject bytes that changed? - by
building a fixed, deterministic set of mutants of one real artefact and running
the same verifier on each.

    python3 tools/tamper_matrix.py --subject "uibc-core 0.5.9 under our own seal" \
        --artifact /tmp/dist10/uibc_core-0.5.9-py3-none-any.whl \
        --pkg /tmp/selfseal/pkg --evidence-name uibc_core-0.5.9-py3-none-any.whl \
        --verify "/tmp/f10/bin/uibc verify {pkg} --pubkey /tmp/selfseal/seal.key.pub" \
        --fail-marker FAIL --write

Two modes. Without --pkg the verifier is handed a path to the mutant file
(`{artifact}`); with --pkg it is handed a fresh copy of that package directory
whose evidence file has the mutant bytes (`{pkg}`), which is how a seal that
names a file by digest is asked.

Exit 0 when the clean control passes and every mutant is rejected, 1 when any
mutant survives, 3 when the clean control itself fails - in that case nothing
about the check follows from the run, so it is reported as cannot-judge rather
than as a pass.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "TAMPER-MATRIX.md"
READING = ROOT / "docs" / "tamper-matrix.json"


def mutate(kind: str, body: bytes) -> bytes:
    """One named mutant of `body`. Pure, deterministic, no randomness."""
    if kind == "flip_first_byte":
        b = bytearray(body)
        b[0] ^= 0x01
        return bytes(b)
    if kind == "flip_middle_byte":
        b = bytearray(body)
        b[len(b) // 2] ^= 0xFF
        return bytes(b)
    if kind == "flip_last_byte":
        b = bytearray(body)
        b[-1] ^= 0x80
        return bytes(b)
    if kind == "truncate_one_byte":
        return body[:-1]
    if kind == "append_one_byte":
        return body + b"\x00"
    if kind == "swap_first_two_bytes":
        if len(body) < 2:
            raise ValueError("body too short to swap the first two bytes")
        return body[1:2] + body[0:1] + body[2:]
    raise ValueError("unknown mutation %r" % kind)


MUTATIONS = (
    "flip_first_byte",
    "flip_middle_byte",
    "flip_last_byte",
    "truncate_one_byte",
    "append_one_byte",
    "swap_first_two_bytes",
)


def judge(clean: dict, runs: list[dict]) -> dict:
    """Pure judgement over the control run and the per-mutant runs.

    A mutant counts as killed only when the verifier exits non-zero *and*, if a
    fail marker was supplied, says that marker. Non-zero exit with the wrong
    words is kept in its own bucket: the check reacted, but not for the reason
    claimed in the write-up.
    """
    if clean.get("exit") != 0:
        return {"verdict": "CANNOT_JUDGE", "exit": 3,
                "reason": "the control run did not pass on the untouched artefact, "
                          "so nothing here says anything about the check",
                "killed": 0, "survived": 0, "unclear": 0,
                "clean": clean, "mutants": []}
    killed, survived, unclear = [], [], []
    skipped = [r["mutation"] for r in runs if r.get("skipped")]
    runs = [r for r in runs if not r.get("skipped")]
    for r in runs:
        if r["exit"] == 0:
            survived.append(r["mutation"])
        elif r.get("marker_required") and not r.get("marker_seen"):
            unclear.append(r["mutation"])
        else:
            killed.append(r["mutation"])
    if survived:
        verdict, code = "MUTANTS_SURVIVED", 1
        reason = ("%d of %d mutants still verified - for those bytes the check is "
                  "decoration" % (len(survived), len(runs)))
    elif unclear:
        verdict, code = "ALL_REJECTED_SOME_UNCLEAR", 0
        reason = ("every mutant was rejected, but %d of them without the expected "
                  "failure words" % len(unclear))
    else:
        verdict, code = "ALL_MUTANTS_KILLED", 0
        reason = ("every one of %d mutants was rejected by the same verifier that "
                  "passed the control" % len(runs))
    return {"verdict": verdict, "exit": code, "reason": reason,
            "killed": len(killed), "survived": len(survived), "unclear": len(unclear),
            "skipped": skipped, "clean": clean, "mutants": runs}


def _run(argv: list[str], timeout: int) -> dict:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return {"exit": r.returncode, "output": (r.stdout or "") + (r.stderr or "")}
    except FileNotFoundError as exc:
        return {"exit": 127, "output": "verifier not found: %s" % exc}
    except subprocess.TimeoutExpired:
        return {"exit": 124, "output": "verifier timed out"}


WHY = ("hash mismatch", "does not match", "mismatch", "digest", "invalid",
       "missing", "not found", "FAIL", "Error", "error")


def _tail(output: str, keep: int = 2) -> list[str]:
    """The lines a reader can quote: the reason, not the closing brace."""
    lines = [l for l in output.strip().splitlines()
             if l.strip() not in ("", "{", "}", "},", "]", "},")]
    for word in ("hash mismatch", "does not match", "mismatch", "digest"):
        hits = [l for l in lines if word in l]
        if hits:
            return [hits[-1]]
    reasons = [l for l in lines if any(w in l for w in WHY)]
    if reasons:
        return [reasons[-1]]
    return lines[-keep:]


def _argv(template: str, **subs: str) -> list[str]:
    return [part.format(**subs) for part in shlex.split(template)]


def measure(artifact: pathlib.Path, verify: str, pkg: pathlib.Path | None,
            evidence_name: str | None, fail_marker: str | None,
            timeout: int) -> dict:
    body = artifact.read_bytes()
    started = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with tempfile.TemporaryDirectory(prefix="tamper-") as tmp:
        work = pathlib.Path(tmp)
        control_path = work / artifact.name
        control_path.write_bytes(body)
        if pkg is None:
            clean_run = _run(_argv(verify, artifact=str(control_path)), timeout)
        else:
            clean_pkg = work / "pkg-control"
            shutil.copytree(pkg, clean_pkg)
            clean_run = _run(_argv(verify, pkg=str(clean_pkg), artifact=str(control_path)), timeout)
        marker_required = bool(fail_marker)
        clean = {"exit": clean_run["exit"],
                 "marker_required": marker_required,
                 "marker_seen": (fail_marker in clean_run["output"]) if fail_marker else None,
                 "output_tail": _tail(clean_run["output"])}

        runs = []
        for i, kind in enumerate(MUTATIONS):
            mutant = mutate(kind, body)
            if mutant == body:
                # e.g. swapping two identical leading bytes: not an edit at all.
                runs.append({"mutation": kind, "skipped": "mutation left every byte unchanged"})
                continue
            # Keep the artefact's own file name: a verifier that keys off the
            # name would otherwise reject for the name and never look at bytes.
            mut_dir = work / ("m%02d" % i)
            mut_dir.mkdir()
            mut_path = mut_dir / artifact.name
            mut_path.write_bytes(mutant)
            if pkg is None:
                target = str(mut_path)
                argv = _argv(verify, artifact=target)
            else:
                pkg_copy = work / ("pkg-%02d" % i)
                shutil.copytree(pkg, pkg_copy)
                hits = sorted(pkg_copy.rglob(evidence_name or artifact.name))
                if not hits:
                    raise AssertionError("package copy carries no %r to break"
                                         % (evidence_name or artifact.name))
                hits[0].write_bytes(mutant)
                argv = _argv(verify, pkg=str(pkg_copy), artifact=str(mut_path))
            res = _run(argv, timeout)
            runs.append({
                "mutation": kind,
                "exit": res["exit"],
                "marker_required": marker_required,
                "marker_seen": (fail_marker in res["output"]) if fail_marker else None,
                "output_tail": _tail(res["output"]),
            })

    judged = judge(clean, runs)
    judged.update({
        "artefact": artifact.name,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "mode": "package" if pkg else "file",
        "verify": verify,
        "fail_marker": fail_marker,
        "started_utc": started,
    })
    return judged


def compare(readings: list[dict]) -> dict:
    """Line up several matrices. Scored rows only; a cannot-judge row is shown but not counted."""
    rows, scored = [], []
    for r in readings:
        row = {"subject": r.get("subject", r["artefact"]), "artefact": r["artefact"],
               "bytes": r["bytes"], "mode": r["mode"], "verdict": r["verdict"],
               "control_exit": r["clean"].get("exit"),
               "killed": r["killed"], "tested": len(r["mutants"]),
               "survived": r["survived"], "unclear": r["unclear"],
               "read_at": r["started_utc"]}
        rows.append(row)
        if r["verdict"] != "CANNOT_JUDGE":
            scored.append(row)
    return {"rows": rows,
            "scored": len(scored),
            "all_killed": [r["subject"] for r in scored if r["verdict"] == "ALL_MUTANTS_KILLED"],
            "with_survivors": [r["subject"] for r in scored if r["survived"]],
            "not_scored": [r["subject"] for r in rows if r["verdict"] == "CANNOT_JUDGE"]}


def render_compare(c: dict) -> str:
    lines = ["# The same six mutants, four artefacts", "",
             "One tool (`tools/tamper_matrix.py`), one fixed set of six single-point edits, "
             "each artefact verified by the check its own ecosystem ships. A row is scored "
             "only if its control run passed on the untouched bytes.", "",
             "| artefact | bytes | verifier | control | mutants rejected | verdict |",
             "|---|---|---|---|---|---|"]
    for r in c["rows"]:
        verdict = {"ALL_MUTANTS_KILLED": "all rejected",
                   "MUTANTS_SURVIVED": "**%d survived**" % r["survived"],
                   "ALL_REJECTED_SOME_UNCLEAR": "rejected, words unclear",
                   "CANNOT_JUDGE": "not scored"}[r["verdict"]]
        lines.append("| %s | %d | %s | %s | %s / %s | %s |" % (
            r["subject"], r["bytes"], r["mode"],
            "exit %s" % r["control_exit"],
            r["killed"], r["tested"], verdict))
    lines += ["", "## How to read this", "",
              "- **%d of %d** rows could be scored; %d could not, because the untouched "
              "artefact did not pass its own check, so there was nothing for a mutant to fail."
              % (c["scored"], len(c["rows"]), len(c["not_scored"])), ""]
    if c["all_killed"]:
        lines += ["- Every mutant was rejected for: %s." % ", ".join(c["all_killed"]), ""]
    if c["with_survivors"]:
        lines += ["- Survivors found in: %s." % ", ".join(c["with_survivors"]), ""]
    lines += ["Ties are ties. This axis does not separate the leaders - it only shows who can "
              "demonstrate rejection of a changed artefact at all. What differs is the sentence "
              "each verifier prints when it refuses, and that is in each row's own page.", ""]
    return "\n".join(lines)


def render(v: dict) -> str:
    lines = [
        "# Breaking the artefact on purpose",
        "",
        "**%s** - %s." % ("cannot judge" if v["verdict"] == "CANNOT_JUDGE"
                          else ("holds" if v["exit"] == 0 else "does not hold"), v["reason"]),
        "",
        "| | |",
        "|---|---|",
        "| artefact | `%s` (%d B, `%s…`) |" % (v["artefact"], v["bytes"], v["sha256"][:16]),
        "| mode | %s |" % v["mode"],
        "| verifier | `%s` |" % v["verify"],
        "| fail marker | %s |" % ("`%s`" % v["fail_marker"] if v["fail_marker"] else "none required"),
        "| read at | %s |" % v["started_utc"],
        "",
    ]
    if v["verdict"] == "CANNOT_JUDGE":
        lines += ["The control run exited %s, so the rest of the matrix was not run. "
                  "A matrix on a broken control measures the harness, not the check."
                  % v["clean"].get("exit"), ""]
        return "\n".join(lines)
    lines += ["| mutant | verifier exit | said the marker | verifier said |", "|---|---|---|---|"]
    for r in v["mutants"]:
        said = (r.get("output_tail") or [""])[-1][:70].replace("|", "\\|")
        lines.append("| `%s` | %d | %s | `%s` |" % (
            r["mutation"], r["exit"],
            "yes" if r["marker_seen"] else ("no" if r["marker_required"] else "not required"),
            said))
    lines += ["", "## Verdict", "",
              "- killed: **%d** / %d" % (v["killed"], len(v["mutants"])),
              "- survived: **%d**" % v["survived"],
              "- rejected without the expected words: **%d**" % v["unclear"], ""]
    if v.get("skipped"):
        lines += ["Not counted as mutants (the edit left the bytes identical): %s."
                  % ", ".join("`%s`" % m for m in v["skipped"]), ""]
    lines += ["## What this establishes, and what it does not", ""]
    if v["verdict"] == "ALL_MUTANTS_KILLED":
        lines += ["It establishes that the verifier rejects this artefact when any one of six "
                  "single-point changes is made to it, while the same verifier passes the "
                  "untouched bytes. Those six are the mutants tested; a different edit elsewhere "
                  "in the file is not covered by this table.", ""]
    elif v["verdict"] == "MUTANTS_SURVIVED":
        lines += ["At least one mutant still verified. For the mutations listed above as "
                  "survivors the check does not cover the bytes it claims to cover.", ""]
    lines += ["It does not establish that the verifier is correct, only that it is not constant: "
              "a check that rejects everything would fail the control run, and a check that "
              "accepts everything would show six survivors.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--subject", default="our own seal")
    ap.add_argument("--artifact", default=None)
    ap.add_argument("--verify", default=None,
                    help="verifier command; {artifact} and, in package mode, {pkg} are substituted")
    ap.add_argument("--pkg", default=None, help="package directory to copy per mutant")
    ap.add_argument("--evidence-name", default=None)
    ap.add_argument("--fail-marker", default=None,
                    help="word the verifier must print when it rejects a mutant")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--page", default=str(PAGE))
    ap.add_argument("--reading", default=str(READING))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--compare", nargs="+", default=None,
                    help="reading files to line up; writes the comparison page and exits")
    ap.add_argument("--compare-page", default=str(ROOT / "docs" / "TAMPER-ACROSS-ECOSYSTEMS.md"))
    ap.add_argument("--compare-reading", default=str(ROOT / "docs" / "tamper-across-ecosystems.json"))
    args = ap.parse_args(argv)

    if args.compare:
        readings = [json.loads(pathlib.Path(f).read_text()) for f in args.compare]
        c = compare(readings)
        print(render_compare(c))
        if args.write:
            pathlib.Path(args.compare_page).write_text(render_compare(c), encoding="utf-8")
            pathlib.Path(args.compare_reading).write_text(json.dumps(c, indent=2) + "\n", encoding="utf-8")
            print("written: %s, %s" % (args.compare_page, args.compare_reading))
        return 1 if c["with_survivors"] else 0

    if not args.artifact or not args.verify:
        ap.error("--artifact and --verify are required unless --compare is given")
    artifact = pathlib.Path(args.artifact)
    if not artifact.is_file():
        print("no artefact at %s - cannot judge (exit 3)" % artifact)
        return 3
    v = measure(artifact, args.verify, pathlib.Path(args.pkg) if args.pkg else None,
                args.evidence_name, args.fail_marker, args.timeout)
    v["subject"] = args.subject
    print(render(v))
    if args.write:
        page, reading = pathlib.Path(args.page), pathlib.Path(args.reading)
        page.write_text(render(v), encoding="utf-8")
        reading.write_text(json.dumps(v, indent=2) + "\n", encoding="utf-8")
        print("written: %s, %s" % (page, reading))
    return v["exit"]


if __name__ == "__main__":
    sys.exit(main())
