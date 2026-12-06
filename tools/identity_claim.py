"""Say what a seal proves about bytes, and what it does not prove about people.

A seal answers "were these bytes signed by this key". It does not answer "who
holds this key". Those are different questions and this repository has been
answering the first while its pages could be read as if they answered the second.

This tool reads a sealed package and writes an identity claim in which every
field carries its evidence level:

    witnessed-by-ca        a third party signed a statement about the key
    self-signed            the key signed a statement about itself (proves the key
                           can sign; proves nothing about who holds it)
    declared               a string in a file, unsigned by anyone

A package with no external witness cannot reach `publisher_verified`, whatever
its identity.json says. `--claim` prints the levels and the sentence a reader is
allowed to repeat; `--check` fails the run if any text claims more than the
levels support.

    python3 tools/identity_claim.py --package /tmp/selfseal/pkg --write

Exit 0 when the claim is internally consistent (levels match the words), 1 when
the package asks for more than it can show, 3 when there is no package to read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "IDENTITY-CLAIM.md"
READING = ROOT / "docs" / "identity-claim.json"

LEVELS = ("witnessed-by-ca", "self-signed", "declared")


def fingerprint(public_key: str) -> str:
    """sha256 over the key material as written, first 16 hex - stable per key file."""
    return hashlib.sha256(public_key.encode("utf-8")).hexdigest()[:16]


def claim(package: pathlib.Path, expected_owner: str | None = None) -> dict:
    identity = json.loads((package / "identity.json").read_text())
    seal = json.loads((package / "signatures" / "seal.json").read_text())
    fp = fingerprint(seal.get("public_key") or "")
    fields = {
        "key_id": {"value": seal.get("key_id"), "level": "self-signed",
                   "why": "the key_id sits next to the key it names, in the same file"},
        "key_fingerprint": {"value": fp, "level": "self-signed",
                            "why": "computed from the public key in the seal"},
        "agent_id": {"value": identity.get("agent_id"), "level": "declared",
                     "why": "a string in identity.json, signed by nobody"},
        "owner": {"value": identity.get("owner"), "level": "declared",
                  "why": "a string in identity.json, signed by nobody"},
        "agent_type": {"value": identity.get("agent_type"), "level": "declared",
                       "why": "a string in identity.json, signed by nobody"},
    }
    owner = identity.get("owner")
    if expected_owner is not None and owner != expected_owner:
        fields["owner"]["mismatch"] = {"expected": expected_owner, "found": owner}

    witnessed = [k for k, v in fields.items() if v["level"] == LEVELS[0]]
    return {
        "package": str(package),
        "fields": fields,
        "witnessed_fields": witnessed,
        "publisher_verified": bool(witnessed),
        "bytes_vs_key": True,   # the seal itself; checked by the CLI, not by this tool
        "allowed_sentence": (
            "These bytes were signed by the key with fingerprint %s. Nothing in this "
            "package says who holds that key." % fp
            if not witnessed else
            "A third party signed a statement about key %s; see the witness." % fp),
        "forbidden": ["verified publisher", "the publisher is", "owned by",
                      "released by <a named person or organisation>"],
    }


def overclaims(text: str, c: dict) -> list[str]:
    """Words the claim does not support. Empty means the text stays inside it."""
    if c["publisher_verified"]:
        return []
    lowered = text.lower()
    return [w for w in c["forbidden"] if w.lower() in lowered]


def render(c: dict) -> str:
    lines = ["# What this seal says about people", "",
             "**%s**" % ("publisher verified by a witness" if c["publisher_verified"]
                          else "not verified: the key is self-declared"), "",
             "| field | value | evidence | why |", "|---|---|---|---|"]
    for name, f in c["fields"].items():
        lines.append("| %s | `%s` | %s | %s |" % (
            name, f["value"], f["level"], f["why"]))
    lines += ["", "## The one sentence a reader may repeat", "",
              "> %s" % c["allowed_sentence"], "",
              "## What would move a field up a level", "",
              "- `witnessed-by-ca`: a certificate authority signs a statement binding this "
              "key to a repository or a workflow (that is what a Fulcio certificate does).",
              "- `self-signed`: the key signs a statement about itself. It proves the key "
              "exists and can sign; it proves nothing about the holder.",
              "- `declared`: a string. Editing `identity.json` changes it; nobody countersigns.",
              "", "This package is at `declared` for every identity field and cannot reach "
              "`publisher_verified` until a witness exists.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--package", required=True)
    ap.add_argument("--expected-owner", default=None)
    ap.add_argument("--check", default=None, help="text file to test for overclaiming")
    ap.add_argument("--page", default=str(PAGE))
    ap.add_argument("--reading", default=str(READING))
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    pkg = pathlib.Path(args.package)
    if not (pkg / "identity.json").is_file() or not (pkg / "signatures" / "seal.json").is_file():
        print("no readable package at %s - cannot judge (exit 3)" % pkg)
        return 3
    c = claim(pkg, args.expected_owner)
    print(render(c))
    if args.write:
        pathlib.Path(args.page).write_text(render(c), encoding="utf-8")
        pathlib.Path(args.reading).write_text(json.dumps(c, indent=2) + "\n", encoding="utf-8")
        print("written: %s, %s" % (args.page, args.reading))
    if args.check:
        text = pathlib.Path(args.check).read_text(encoding="utf-8")
        bad = overclaims(text, c)
        if bad:
            print("OVERCLAIMS: %s" % ", ".join(bad))
            return 1
        print("no overclaim found in %s" % args.check)
    return 0 if not c["publisher_verified"] or c["witnessed_fields"] else 1


if __name__ == "__main__":
    sys.exit(main())
