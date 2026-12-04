"""Can somebody who only sees the release page install this?

Why this exists
---------------
Measured on 2026-12-04: sigstore, c2pa-python and in-toto each ship a wheel and
an sdist on their GitHub release page. Our v0.5.8 ships nine assets - anchors,
corpus digests, a conformance zip, a lab bundle - and not one of them is
something pip can install. The tarball on PyPI is real, but a reader who lands
on the release page (which is where the provenance story lives) cannot get from
there to a working install.

This tool answers that one question and separates it from everything else on the
release: is there a wheel, is there an sdist, and are there attestations.

    python3 tools/release_assets.py --from release.json --write
    python3 tools/release_assets.py --dist /tmp/dist59        # a local build

Exit codes follow the rest of the repository: 0 installable, 1 not, 3 could not
judge (no payload / no assets), and 3 is never a shade of green.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "docs" / "release-assets-payload.json"
READING = ROOT / "docs" / "release-assets.json"
PAGE = ROOT / "docs" / "RELEASE-ASSETS.md"

INSTALLABLE = "installable from the release page"
NOT_INSTALLABLE = "not installable from the release page"


def judge(names: list[str]) -> dict:
    """The whole judgement, pure. Names only: a size cannot make a file installable."""
    wheels = sorted(n for n in names if n.endswith(".whl"))
    sdists = sorted(n for n in names if n.endswith(".tar.gz"))
    attestations = sorted(n for n in names if ".attestation" in n or n.endswith(".sigstore"))
    others = sorted(set(names) - set(wheels) - set(sdists) - set(attestations))
    verdict = INSTALLABLE if (wheels and sdists) else NOT_INSTALLABLE
    missing = []
    if not wheels:
        missing.append("wheel")
    if not sdists:
        missing.append("sdist")
    return {
        "schema": "uibc-release-assets/1",
        "assets": len(names),
        "wheels": wheels,
        "sdists": sdists,
        "attestations": attestations,
        "others": others,
        "missing": missing,
        "verdict": verdict,
        "what_this_is": ("whether the release page alone carries something pip can install; "
                         "it says nothing about whether that install works, which needs a "
                         "second machine and a stranger"),
        "what_this_would_miss": ("a wheel that imports but misbehaves, a release page whose "
                                 "assets are stale relative to PyPI, and provenance that lives "
                                 "on PyPI rather than on the release"),
    }


def from_dir(path: pathlib.Path) -> dict:
    assets = []
    for p in sorted(path.iterdir()):
        if p.is_file():
            assets.append({"name": p.name, "size": p.stat().st_size,
                           "digest": "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()})
    return {"tag": "(local build)", "assets": assets}


def render(r: dict, tag: str) -> str:
    lines = [
        "# Release assets",
        "",
        "**%s** - %s." % (tag, r["verdict"]),
        "",
        "| field | value |",
        "|---|---|",
        "| assets on the release | %d |" % r["assets"],
        "| wheels | %d |" % len(r["wheels"]),
        "| sdists | %d |" % len(r["sdists"]),
        "| attestations | %d |" % len(r["attestations"]),
        "| missing for an install | %s |" % (", ".join(r["missing"]) or "nothing"),
        "",
    ]
    if r["others"]:
        lines += ["Shipped, but not installable:", ""]
        for n in r["others"]:
            lines.append("- `%s`" % n)
        lines.append("")
    lines += [
        "## What this is, and is not",
        "",
        r["what_this_is"] + ".",
        "",
        "**Would miss:** " + r["what_this_would_miss"] + ".",
        "",
        "An attestation count of 0 does not mean the release is unattested: PEP 740 "
        "attestations are published to PyPI, not to the release page. It means the "
        "release page carries none.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", default=str(PAYLOAD))
    ap.add_argument("--dist", default=None, help="judge a local build directory instead")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    if args.dist:
        payload = from_dir(pathlib.Path(args.dist))
    else:
        src = pathlib.Path(args.src)
        if not src.is_file():
            print("no payload at %s - fetch it with tools/release_assets.ps1" % src)
            return 3
        payload = json.loads(src.read_text(encoding="utf-8"))

    names = [a["name"] for a in payload.get("assets") or []]
    if not names:
        print("the payload names no assets - cannot judge (exit 3, not a pass)")
        return 3
    reading = judge(names)
    tag = payload.get("tag", "(unnamed)")
    reading["tag"] = tag

    print(json.dumps(reading, indent=2) if args.json else render(reading, tag))
    if args.write:
        READING.write_text(json.dumps(reading, indent=2) + "\n", encoding="utf-8")
        PAGE.write_text(render(reading, tag).rstrip() + "\n", encoding="utf-8")
        print("written: %s, %s" % (READING.relative_to(ROOT), PAGE.relative_to(ROOT)))
    if args.check:
        if not READING.is_file():
            print("FAIL no committed reading to check")
            return 1
        if json.loads(READING.read_text(encoding="utf-8")) != reading:
            print("FAIL the committed reading describes a different set of assets")
            return 1
        print("CHECK OK: the committed reading matches this payload")
    return 0 if reading["verdict"] == INSTALLABLE else 1


if __name__ == "__main__":
    sys.exit(main())
