"""What would have to happen for the release page to become installable, in order.

This tool does not publish. It exists so that the gap measured by
tools/release_assets.py stops being a paragraph and becomes an ordered,
checkable list that a human can approve or refuse. Everything it needs to know
it reads off disk: the built wheel, the built sdist, the version in
pyproject.toml.

    python3 tools/publish_plan.py --dist /tmp/dist59 --tag v0.5.9 --write

Exit codes: 0 ready, 1 blocked (something is missing or disagrees), 3 cannot
judge (no dist directory). It never says "published" - it has no network and no
credentials, and that is the point.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "PUBLISH-PLAN.md"


def project_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit("pyproject.toml carries no version")
    return m.group(1)


def plan(dist: pathlib.Path, tag: str, version: str, require_canonical: bool = False) -> dict:
    names = sorted(p.name for p in dist.iterdir() if p.is_file()) if dist.is_dir() else []
    wheels = [n for n in names if n.endswith(".whl")]
    sdists = [n for n in names if n.endswith(".tar.gz")]
    blockers = []
    if not wheels:
        blockers.append("no wheel in the dist directory")
    if not sdists:
        blockers.append("no sdist in the dist directory")
    for n in wheels + sdists:
        if version not in n:
            blockers.append("%s does not carry version %s" % (n, version))
    if tag != "v" + version:
        blockers.append("tag %s is not v%s" % (tag, version))
    if require_canonical:
        try:
            import canonicalise
            reading = canonicalise.canonicalise(dist, write=False)
        except Exception as exc:  # noqa: BLE001 - any failure here is a blocker, not a crash
            blockers.append("could not canonicalise-check the dist: %s" % exc)
        else:
            for row in reading["rows"]:
                if not row["idempotent"]:
                    blockers.append("%s changes again on a second pass - not idempotent" % row["artefact"])
                if row["changed"]:
                    blockers.append("%s is not canonical yet (sha %s -> %s); run "
                                    "tools/canonicalise.py --write" % (
                                        row["artefact"], row["sha256_before"][:16],
                                        row["sha256_after"][:16]))
    return {
        "schema": "uibc-publish-plan/1",
        "version": version,
        "tag": tag,
        "wheels": wheels,
        "sdists": sdists,
        "blockers": blockers,
        "ready": not blockers,
        "steps": [
            "1. build: python -m build --outdir <dist>  (both files must appear above)",
            "1b. canonicalise: python3 tools/canonicalise.py --dist <dist> --write  "
            "(pins CRs, zip create_system/permissions, member timestamps, gzip header; "
            "running it twice changes nothing - see docs/CANONICALISE.md)",
            "2. judge locally: python3 tools/release_assets.py --dist <dist>  -> must say installable",
            "3. sign: generate a PEP 740 attestation for each uploaded file (needs the signing identity). Measured 2026-12-04: sigstore and c2pa-python attest every file on PyPI; we and in-toto attest none - see docs/PYPI-PROVENANCE.md",
            "4. publish to PyPI: twine upload <dist>/*  (this is the step that makes pip honest)",
            "5. create the GitHub release for the tag and attach the same wheel, sdist and attestations",
            "6. re-fetch the release: python3 tools/release_assets.ps1 -Tag <tag> -Out <payload>, "
            "then python3 tools/release_assets.py --from <payload> --check  -> must say installable",
            "7. install from the release asset URL, not the path, into a fresh venv, then run: "
            "uibc demo  (8 steps, last one FAIL as designed, exit 0)",
            "8. record the reading and the install transcript next to this plan",
        ],
        "requires_approval": ("steps 4 and 5 are irreversible and public; they are not run by any tool "
                             "in this repository and need a person to say yes"),
        "what_this_would_miss": ("whether the wheel misbehaves on macOS or Windows, whether the "
                                 "attestation is accepted by anyone else, and whether a stranger "
                                 "can reproduce the install"),
    }


def render(p: dict) -> str:
    head = ("**ready** - the dist directory carries what the release needs" if p["ready"]
            else "**blocked** - %d reason(s)" % len(p["blockers"]))
    lines = ["# Publish plan: %s" % p["tag"], "", head, ""]
    if p["blockers"]:
        lines += ["## Blockers", ""] + ["- %s" % b for b in p["blockers"]] + [""]
    lines += ["## Files it would publish", ""]
    for n in p["wheels"] + p["sdists"]:
        lines.append("- `%s`" % n)
    lines += ["", "## Order", ""] + ["%s" % s for s in p["steps"]] + [
        "",
        "## Why a person has to say yes",
        "",
        p["requires_approval"] + ".",
        "",
        "**Would miss:** " + p["what_this_would_miss"] + ".",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dist", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--require-canonical", action="store_true",
                    help="block unless every artefact is canonical and the step is idempotent")
    args = ap.parse_args(argv)
    dist = pathlib.Path(args.dist)
    if not dist.is_dir():
        print("no dist directory at %s - cannot judge (exit 3)" % dist)
        return 3
    p = plan(dist, args.tag, project_version(), args.require_canonical)
    text = render(p)
    print(text)
    if args.write:
        PAGE.write_text(text, encoding="utf-8")
        print("written: %s" % PAGE.relative_to(ROOT))
    return 0 if p["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
