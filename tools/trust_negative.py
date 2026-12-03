"""Plant one inconsistency under each interpreter and see whether it is caught.

A grid of green cells says the chain does not crash. It does not say the chain can
still fail: an interpreter where every step returns 0 for its own reasons would look
identical. So this takes a throw-away copy of the tree, breaks one thing in it on
purpose, and records which step noticed - on each Python separately.

The broken thing is a number, not a file removed: `mail_channel` sums two channels and
compares the sum with accepted. Set `bracketed.runs` to 1 while accepted stays 0 and a
working `channels` step must go red. A step that only checks "the file parses" would
pass, which is exactly what this measures per version.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
READING = ROOT / "docs" / "trust-negative.json"
PAGE = ROOT / "docs" / "TRUST-NEGATIVE.md"
VERSIONS = ("3.10", "3.11", "3.12", "3.13")
SKIP = (".git", "__pycache__", ".ci-wheels", "build", ".pytest_cache")

# A machine that cannot run the steps at all is not a machine that ran them and saw
# them stay green. macOS measured this: 3.11 and 3.12 existed on PATH but the chain
# went red there for missing libraries, which was recorded as "caught but other steps
# also red" - the same shape as a real hole. Check the imports first and say "not run".
# (The preflight is a control run of the unbroken chain, below - not an import list.)

PLANT = {
    "what": "docs/mail-channel.json: channels.pull_request.runs set to 1 while totals.accepted stays 0",
    "must_be_caught_by": "channels",
}


def find_python(version: str, override: dict[str, str]) -> str | None:
    if version in override:
        return override[version]
    for name in ("python3." + version, "python" + version):
        exe = shutil.which(name)
        if exe:
            return exe
    # setup-python puts an interpreter on PATH as `python`, not as `python3.12`,
    # so a CI job found nothing and reported "not caught on " with an empty list -
    # measured in run 47114958311. The interpreter running this tool is a valid
    # answer when its version matches.
    me = "%d.%d" % (sys.version_info[0], sys.version_info[1])
    if me == version and sys.executable:
        return sys.executable
    return None


def control_run(exe: str) -> list[str]:
    """Run the unbroken chain first: a host where it is already red proves nothing."""
    with tempfile.TemporaryDirectory(prefix="trustctl-") as tmp:
        tree = Path(tmp) / "tree"
        copy_tree(tree)
        proc = subprocess.run([exe, "tools/trust_check.py", "--all", "--json"], cwd=tree,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        line = (proc.stdout.strip().splitlines() or [""])[-1]
        try:
            doc = json.loads(line)
        except ValueError:
            return ["the chain could not read a verdict"]
        return list(doc.get("failed", []))


def copy_tree(dst: Path) -> None:
    """Hard-link every file: 32 MB copied per interpreter would make this a disk test."""
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        rel = Path(dirpath).relative_to(ROOT)
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for name in filenames:
            src = Path(dirpath) / name
            try:
                os.link(src, dst / rel / name)
            except OSError:
                shutil.copy2(src, dst / rel / name)


def break_it(tree: Path) -> None:
    path = tree / "docs" / "mail-channel.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["channels"]["pull_request"]["runs"] = 1
    that = path
    that.unlink()
    that.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_one(exe: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="trustneg-") as tmp:
        tree = Path(tmp) / "tree"
        copy_tree(tree)
        break_it(tree)
        proc = subprocess.run([exe, "tools/trust_check.py", "--all", "--json"], cwd=tree,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        line = (proc.stdout.strip().splitlines() or [""])[-1]
        try:
            doc = json.loads(line)
        except ValueError:
            return {"caught": False, "failed": [], "why": "the chain could not read a verdict"}
        failed = doc.get("failed", [])
        return {"caught": bool(failed), "failed": failed,
                "pass_after_break": bool(doc.get("pass"))}


def verdict(ran_count: int, missed: list, collateral: list) -> str:
    if ran_count and not missed and not collateral:
        return "caught on %d of %d versions here" % (ran_count, len(VERSIONS))
    parts = []
    if missed:
        parts.append("missed on " + ", ".join(r["version"] for r in missed))
    if collateral:
        parts.append("caught but other steps also red on "
                     + ", ".join(r["version"] for r in collateral))
    return "; ".join(parts) if parts else "nothing ran"


def build(override: dict[str, str], run: bool = True) -> dict:
    rows = []
    for version in VERSIONS:
        exe = find_python(version, override)
        if not exe:
            rows.append({"version": version, "ran": False, "why_not": "not installed on this host"})
            continue
        if not run:
            rows.append({"version": version, "ran": True, "caught": None,
                         "why_not": "not re-run"})
            continue
        already = control_run(exe)
        if already:
            rows.append({"version": version, "ran": False, "control_failed": already,
                         "why_not": "the chain was already red before the plant: "
                                    + ", ".join(already)})
            continue
        r = run_one(exe)
        rows.append({"version": version, "ran": True, "caught": r["caught"],
                     "failed": r["failed"], "expected": PLANT["must_be_caught_by"],
                     "caught_the_planted_step": PLANT["must_be_caught_by"] in r["failed"],
                     "only_the_planted_step": r["failed"] == [PLANT["must_be_caught_by"]]})
    ran = [r for r in rows if r["ran"] and r.get("caught") is not None]
    all_caught = bool(ran) and all(r["caught_the_planted_step"] and r["only_the_planted_step"]
                                   for r in ran)
    return {
        "schema": "uibc-trust-negative/1",
        "plant": PLANT,
        "versions": list(VERSIONS),
        "environments": rows,
        "ran_count": len(ran),
        "all_caught": all_caught,
        "verdict": verdict(len(ran), [r for r in ran if not r["caught_the_planted_step"]],
                           [r for r in ran if r["caught_the_planted_step"] and not r["only_the_planted_step"]]),
        "what_this_is": ("one planted number, one throw-away hard-linked copy of the tree per "
                         "interpreter, and the step that must go red"),
        "limit": ("this shows the chain fails on a broken tree here. It does not show the chain "
                  "fails on a broken *claim*, and no stranger has run it"),
    }


def render_md(doc: dict) -> str:
    lines = ["# Planting a failure under each interpreter", ""]
    lines.append("A grid of green cells only says the chain does not crash. This breaks one thing "
                 "on purpose in a throw-away copy and records which step noticed.")
    lines.append("")
    lines.append("Planted: %s." % doc["plant"]["what"])
    lines.append("Must be caught by `%s`." % doc["plant"]["must_be_caught_by"])
    lines.append("")
    lines.append("| interpreter | ran | caught | step that went red |")
    lines.append("|---|---|---|---|")
    for r in doc["environments"]:
        if not r["ran"]:
            lines.append("| Python %s | no | - | not installed | - |" % r["version"])
            continue
        caught = r.get("caught")
        red = ", ".join(r.get("failed", [])) or "-"
        lines.append("| Python %s | yes | %s | `%s` | %s |" % (
            r["version"], "yes" if caught else ("-" if caught is None else "NO"), red,
            "yes" if r.get("only_the_planted_step") else "no"))
    lines.append("")
    lines.append("Verdict: **%s**." % doc["verdict"])
    lines.append("")
    lines.append(doc["what_this_is"] + ".")
    lines.append("")
    lines.append(doc["limit"] + ".")
    lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def parse_overrides(items: list[str] | None) -> dict[str, str]:
    out = {}
    for item in items or []:
        if "=" not in item:
            raise SystemExit("--python takes VERSION=PATH, got %r" % item)
        k, v = item.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--python", action="append", metavar="VERSION=PATH")
    args = ap.parse_args()
    overrides = parse_overrides(args.python)
    if not (args.all or args.write or args.check):
        print("usage: --all | --write | --check")
        return 2
    doc = build(overrides)
    if args.write:
        write_lf(READING, json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        write_lf(PAGE, render_md(doc))
        print("written: trust-negative.json, TRUST-NEGATIVE.md (%s)" % doc["verdict"])
        return 0 if doc["all_caught"] else 1
    if args.check:
        fresh = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ok = doc["all_caught"] and doc["ran_count"] >= 1
        ok = ok and READING.is_file() and READING.read_text(encoding="utf-8") == fresh
        ok = ok and PAGE.is_file() and PAGE.read_text(encoding="utf-8") == render_md(doc)
        print("NEGATIVE %s (%s)" % ("OK" if ok else "FAIL", doc["verdict"]))
        return 0 if ok else 1
    print("NEGATIVE %s (%s)" % ("OK" if doc["all_caught"] else "FAIL", doc["verdict"]))
    return 0 if doc["all_caught"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
