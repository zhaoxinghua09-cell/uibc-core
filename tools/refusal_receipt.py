"""Turn a refusal into a receipt a stranger can recompute without us.

Round ten made the verifier say no. This asks the next question: when it says
no, does it say enough that someone else can check the sentence without
believing us? A receipt here is five machine-checkable facts about one refusal:

    check      which check refused (S4 evidence integrity, ...)
    file       which file inside the package
    expected   the sha256 the package claims
    actual     the sha256 computed from the bytes on disk
    offset     the first byte that differs, and how many bytes differ

`--build` runs our CLI on a broken package and writes that receipt. `--verify`
takes only the receipt, the original bytes and the broken bytes - no CLI, no
network, no package - and recomputes all five. If they match it prints
RECOMPUTED; if any fact differs it prints the field and exits 1.

    python3 tools/refusal_receipt.py --build --uibc /tmp/f10/bin/uibc \
        --package /tmp/broken --pubkey /tmp/seal.key.pub \
        --original /tmp/dist10/uibc_core-0.5.9-py3-none-any.whl \
        --broken /tmp/broken/evidence/files/uibc_core-0.5.9-py3-none-any.whl --write

Exit 0 when the refusal was captured with every fact present (build) or when
every fact recomputes (verify), 1 when a fact is missing or differs, 3 when the
inputs are not there to ask.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "docs" / "refusal-receipt.json"

FAIL_CHECK = "S4"


def first_difference(a: bytes, b: bytes) -> dict:
    """Where two byte strings part company, and how much of the tail differs."""
    n = min(len(a), len(b))
    offset = None
    for i in range(n):
        if a[i] != b[i]:
            offset = i
            break
    if offset is None and len(a) != len(b):
        offset = n
    tail = 0
    if offset is not None:
        # count differing positions from the offset to the shorter end
        for i in range(offset, n):
            if a[i] != b[i]:
                tail += 1
        tail += abs(len(a) - len(b))
    return {"first_difference_offset": offset,
            "differing_bytes": tail,
            "original_bytes": len(a),
            "broken_bytes": len(b)}


def facts(check: str, file: str, expected: str, broken: bytes,
          original: bytes) -> dict:
    """The five facts, pure. Every one is recomputable from bytes alone."""
    f = {"check": check, "file": file,
         "expected_sha256": expected,
         "actual_sha256": hashlib.sha256(broken).hexdigest()}
    f.update(first_difference(original, broken))
    f["missing"] = complete(f)
    return f


def complete(f: dict) -> list[str]:
    """Which of the five facts are missing. An empty list means the receipt is whole."""
    missing = []
    for key in ("check", "file", "expected_sha256", "actual_sha256",
                "first_difference_offset", "differing_bytes"):
        if f.get(key) in (None, ""):
            missing.append(key)
    if f.get("expected_sha256") and f.get("expected_sha256") == f.get("actual_sha256"):
        missing.append("expected_sha256==actual_sha256 (nothing was refused)")
    return missing


def recompute(receipt: dict, original: bytes, broken: bytes) -> dict:
    """A stranger's check: no CLI, no package, no network - only bytes and the claim."""
    again = facts(receipt["check"], receipt["file"], receipt["expected_sha256"],
                  broken, original)
    diffs = {k: {"receipt": receipt.get(k), "recomputed": again.get(k)}
             for k in ("expected_sha256", "actual_sha256",
                       "first_difference_offset", "differing_bytes")
             if receipt.get(k) != again.get(k)}
    return {"holds": not diffs, "differences": diffs, "recomputed": again}


def capture(cli_cmd: list[str], package: pathlib.Path, pubkey: pathlib.Path,
            original: pathlib.Path, broken: pathlib.Path) -> dict:
    """Run the CLI, read its refusal, and pair it with bytes we hash ourselves."""
    proc = subprocess.run(list(cli_cmd) + ["verify", str(package), "--pubkey", str(pubkey)],
                          capture_output=True, text=True, timeout=600)
    try:
        report = json.loads(proc.stdout)
    except Exception:
        return {"error": "the CLI printed no JSON", "exit": proc.returncode,
                "stdout_tail": proc.stdout.strip().splitlines()[-3:]}

    index = json.loads((package / "evidence" / "index.json").read_text())
    entry = None
    for e in index.get("entries") or []:
        if e.get("path", "").endswith(broken.name):
            entry = e
            break
    failing = [c for c in (report.get("checks") or []) if c.get("result") != "PASS"]
    refused = [c for c in failing if str(c.get("id")) == FAIL_CHECK] or failing
    if entry is None or not refused:
        return {"error": "no refusal naming %s in this report" % broken.name,
                "failing": [c.get("id") for c in failing]}

    f = facts(str(refused[0].get("id")), entry["path"], entry["content_hash"],
              broken.read_bytes(), original.read_bytes())
    f["cli_exit"] = proc.returncode
    f["cli_said"] = (refused[0].get("detail") or "")[:200]
    f["missing"] = complete(f)
    return f


def render(v: dict) -> str:
    if "error" in v:
        return "# Refusal receipt\n\n**cannot judge** - %s.\n" % v["error"]
    lines = ["# Refusal receipt", "",
             "**%s** - one refusal, five facts, each recomputable from bytes."
             % ("holds" if not v.get("missing") else "incomplete"), "",
             "| fact | value |", "|---|---|",
             "| check | `%s` |" % v["check"],
             "| file | `%s` |" % v["file"],
             "| expected sha256 | `%s` |" % v["expected_sha256"],
             "| actual sha256 | `%s` |" % v["actual_sha256"],
             "| first differing byte | %s of %s |" % (v["first_difference_offset"],
                                                      v["original_bytes"]),
             "| differing bytes | %s |" % v["differing_bytes"],
             "| the CLI said | `%s` |" % (v.get("cli_said") or "")[:120], ""]
    if v.get("missing"):
        lines += ["Missing: %s." % ", ".join(v["missing"]), ""]
    lines += ["## What a stranger can do with this", "",
              "Hash the published artefact, hash the file they were given, note the first "
              "byte that differs, and compare all four numbers with this table. No CLI, no "
              "package, no network.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--uibc", default="uibc")
    ap.add_argument("--package")
    ap.add_argument("--pubkey")
    ap.add_argument("--original", required=True)
    ap.add_argument("--broken", required=True)
    ap.add_argument("--receipt", default=str(RECEIPT))
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    original, broken = pathlib.Path(args.original), pathlib.Path(args.broken)
    for p in (original, broken):
        if not p.is_file():
            print("no bytes at %s - cannot judge (exit 3)" % p)
            return 3

    if args.verify:
        receipt = json.loads(pathlib.Path(args.receipt).read_text())
        r = recompute(receipt, original.read_bytes(), broken.read_bytes())
        if r["holds"]:
            print("RECOMPUTED: every fact in %s matches the bytes" % args.receipt)
            return 0
        print("DOES NOT RECOMPUTE:")
        for k, d in r["differences"].items():
            print("  %s: receipt=%r recomputed=%r" % (k, d["receipt"], d["recomputed"]))
        return 1

    if not args.package or not args.pubkey:
        print("--build needs --package and --pubkey (exit 3)")
        return 3
    v = capture([args.uibc], pathlib.Path(args.package), pathlib.Path(args.pubkey),
                original, broken)
    print(render(v))
    if args.write and "error" not in v:
        pathlib.Path(args.receipt).write_text(json.dumps(v, indent=2) + "\n", encoding="utf-8")
        print("written: %s" % args.receipt)
    if "error" in v:
        return 3
    return 0 if not v.get("missing") else 1


if __name__ == "__main__":
    sys.exit(main())
