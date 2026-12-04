"""One question a stranger actually asks, assembled from five readings.

    Can I install this, and can I check where it came from?

Each half was measured separately over the last four rounds. This joins them for
one version, reads only committed files, and refuses to answer when the readings
describe a different version than the one asked about.

    python3 tools/release_answer.py --version 0.5.8 --write

Exit 0 both halves yes, 1 either half no, 3 cannot judge.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
INDEX = DOCS / "index-install.json"
PAGE = DOCS / "RELEASE-ANSWER.md"


def _load(name: str):
    p = DOCS / name
    if not p.is_file():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def answer(version: str) -> dict:
    index = _load("index-install.json") or {}
    assets = _load("release-assets.json") or {}
    prov = _load("pypi-provenance.json") or {}
    binds = _load("provenance-binding.json") or {}
    ecosys = _load("ecosystem-verify.json") or {}

    from_index = (index.get("version") == version and index.get("installed") is True
                  and index.get("demo_exit_code") == 0)
    page_version = (assets.get("tag") or "").lstrip("v")
    from_page = page_version == version and assets.get("verdict") == "installable from the release page"

    def ours(readings, key):
        for r in readings or []:
            if r.get("project") == "uibc-core" and (r.get("version") or "") == version:
                return r.get(key)
        return None

    origin = ours(prov.get("readings"), "verdict")
    binding = ours(binds.get("files"), "verdict")
    verified = ours(ecosys.get("files"), "verdict")

    unread = [name for name, v in
              [("index install", index.get("version")), ("release page", page_version),
               ("provenance", origin), ("binding", binding), ("verifier", verified)]
              if not v]
    if len(unread) >= 2:
        return {"verdict": "cannot judge", "unread": unread,
                "reason": "readings for this version are missing: %s" % ", ".join(unread)}

    install = from_index or from_page
    check = (origin == "attested") and (binding == "binds") and (verified or "").startswith("verified")
    if not install:
        sentence = "no one can install this version"
    elif check:
        sentence = "a stranger can install it and can check where it came from"
    else:
        sentence = "a stranger can install it but cannot check where it came from"
    return {
        "schema": "uibc-release-answer/1",
        "version": version,
        "install_from_index": from_index,
        "install_from_release_page": from_page,
        "origin_attested": origin,
        "bytes_bind_to_statement": binding,
        "third_party_verifier": verified,
        "verdict": sentence,
        "install": "yes" if install else "no",
        "check": "yes" if check else "no",
        "unread": unread,
    }


def render(a: dict) -> str:
    if a.get("verdict") == "cannot judge":
        return ("# Release answer\n\n**cannot judge** - %s.\n" % a["reason"])
    lines = [
        "# Release answer: %s" % a["version"],
        "",
        "**%s.**" % a["verdict"],
        "",
        "| half | question | answer |",
        "|---|---|---|",
        "| install | does `pip install` work from the index? | %s |" % ("yes" if a["install_from_index"] else "no"),
        "| install | is it installable from the release page? | %s |" % ("yes" if a["install_from_release_page"] else "no"),
        "| check | does the index carry an attestation? | %s |" % (a["origin_attested"] or "-"),
        "| check | do the bytes match the signed statement? | %s |" % (a["bytes_bind_to_statement"] or "-"),
        "| check | does an outside verifier accept it? | %s |" % (a["third_party_verifier"] or "-"),
        "",
        "## What the second column means",
        "",
        "Installing is a fact about the artefact. Checking is a fact about the chain "
        "that produced it. A project can have the first without the second, and most do.",
        "",
        "## What this would miss",
        "",
        "It does not say the software is any good, that the tests pass on the reader's "
        "machine, or that anyone independent has tried it. It also does not cover a "
        "version other than the one named above.",
        "",
    ]
    if a.get("unread"):
        lines += ["Not read for this version: %s." % ", ".join(a["unread"]), ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", required=True)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    a = answer(args.version.lstrip("v"))
    text = render(a)
    print(text)
    if args.write:
        PAGE.write_text(text, encoding="utf-8")
        print("written: %s" % PAGE.relative_to(ROOT))
    if a.get("verdict") == "cannot judge":
        return 3
    return 0 if a["install"] == "yes" and a["check"] == "yes" else 1


if __name__ == "__main__":
    sys.exit(main())
