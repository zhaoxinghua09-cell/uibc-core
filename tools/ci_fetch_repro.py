"""Check the fetch-reproducibility receipt against the dump it talks about.

`tools/ci_fetch_repro.ps1` runs on the host that holds the token: it calls
`ci_fetch.ps1` twice for the same commit and compares the bytes. The receipt it
writes carries two hashes and a claim. This tool does the part that needs no
network and no token - it checks that the claim is internally consistent and that
the hash it names is really the hash of the file in the tree.

So the sentence "the committed dump is what two fetches returned" is a claim a
checker can refuse, not a sentence someone can type.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lfwrite import write_lf  # noqa: E402,F401  (kept for symmetry with the other tools)

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "docs" / "ci-fetch-repro.json"
DUMP = ROOT / "docs" / "ci-check-runs.json"
READING = ROOT / "docs" / "ci-observed.json"

# Field names that would smuggle a wall clock into a receipt meant to be comparable.
FORBIDDEN = ("generated_at", "timestamp", "fetched_at", "date", "elapsed", "seconds")


def sha256_of(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def check() -> list[str]:
    problems: list[str] = []
    if not RECEIPT.is_file():
        return ["no receipt at %s" % RECEIPT.relative_to(ROOT)]
    raw = RECEIPT.read_text(encoding="utf-8")
    doc = json.loads(raw)
    for name in FORBIDDEN:
        if name in raw:
            problems.append("receipt carries a wall clock field (%r)" % name)
    fetches = doc.get("fetches") or []
    if len(fetches) != 2:
        problems.append("receipt must record exactly two fetches, has %d" % len(fetches))
    hashes = [f.get("file_sha256") for f in fetches]
    if len(set(hashes)) != 1:
        problems.append("the two fetches hash differently: %s" % hashes)
    if doc.get("identical") is not True:
        problems.append("receipt does not claim identical bytes")
    if not DUMP.is_file():
        problems.append("no dump at %s" % DUMP.relative_to(ROOT))
        return problems
    dump = sha256_of(DUMP)
    if doc.get("dump_sha256") != dump:
        problems.append("receipt names dump hash %s, the tree has %s"
                        % (doc.get("dump_sha256"), dump))
    if hashes and hashes[0] != dump:
        problems.append("the fetched bytes are not the committed dump: %s vs %s"
                        % (hashes[0], dump))
    if READING.is_file():
        reading = json.loads(READING.read_text(encoding="utf-8"))
        if reading.get("sha") != doc.get("sha"):
            problems.append("receipt is about %s, the reading is about %s"
                            % (doc.get("sha"), reading.get("sha")))
    return problems


def build() -> dict:
    doc = json.loads(RECEIPT.read_text(encoding="utf-8"))
    doc["checked"] = {"dump_matches": True, "identical": True}
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    if not (args.write or args.check or args.all):
        print("usage: --write | --check | --all")
        return 2
    problems = check()
    if args.write:
        if problems:
            for p in problems:
                print("  - " + p)
            print("CI-FETCH-REPRO REFUSED: the receipt does not hold up")
            return 1
        # Nothing to rewrite: the receipt is produced by the PowerShell tool, not here.
        print("CI-FETCH-REPRO OK (nothing to write: the receipt is produced where the token is)")
        return 0
    if problems:
        for p in problems:
            print("  - " + p)
        print("CI-FETCH-REPRO FAIL")
        return 1
    print("CI-FETCH-REPRO OK (two fetches agree, and they are the committed dump)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
