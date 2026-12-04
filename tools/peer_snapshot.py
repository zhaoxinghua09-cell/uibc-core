"""Read the peer from its own bytes, and keep those bytes so the read can be repeated.

Every competitor number elsewhere in this repository came from a page read once,
in prose. This keeps the three sources it reads - INTEROP.md, IMPLEMENTATIONS.md and
the PyPI metadata - byte-for-byte in `docs/peer-snapshots/`, then derives the counts
from the snapshot rather than from memory. `--check` works offline and fails if a
snapshot is edited without the reading being rebuilt.

It also records what changed since the last dated reading, and what contradicted it:
our 2026-12-03 reading counted nine rows with a public record; recounting the table
gives eight, because the legend row was counted as an entry. The correction is
written down here rather than quietly fixed.

Run: python tools/peer_snapshot.py [--fetch|--write|--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "docs" / "peer-snapshots" / "aac-20261203"
PREVIOUS = ROOT / "docs" / "competitor-readings" / "aac-20261203.json"
JSON_OUT = ROOT / "docs" / "peer-reading-20261203.json"
MD_OUT = ROOT / "docs" / "PEER-READING-20261203.md"

SOURCES = {
    "INTEROP.md": "https://raw.githubusercontent.com/action-state-group/agent-action-capsule/main/INTEROP.md",
    "IMPLEMENTATIONS.md": "https://raw.githubusercontent.com/action-state-group/agent-action-capsule/main/IMPLEMENTATIONS.md",
    "PYPI.json": "https://pypi.org/pypi/agent-action-capsule/json",
}


def fetch() -> dict:
    written = {}
    for name, url in SOURCES.items():
        request = urllib.request.Request(url, headers={"User-Agent": "uibc-peer-snapshot"})
        with urllib.request.urlopen(request, timeout=45) as response:
            data = response.read()
        (SNAP / name).write_bytes(data)
        written[name] = hashlib.sha256(data).hexdigest()
    return written


def _digests() -> dict:
    return {name: hashlib.sha256((SNAP / name).read_bytes()).hexdigest() for name in SOURCES}


def _interop_rows(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 5 or cells[0] in {"Symbol", "Counterparty"} or "&" in cells[2] and "`" in cells[2]:
            continue
        if "ran" not in cells[2]:
            continue
        rows.append({"party": cells[0], "status": cells[2],
                     "has_public_record": "http" in cells[4]})
    return rows


def _implementations(text: str) -> list[dict]:
    """Every row of the implementations table, whoever ships it."""
    found = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 5 or cells[0] in {"Name", "Implementation"} or set(cells[0]) <= set("-:"):
            continue
        match = re.match(r"agent-action-capsule \((\w+)\)", cells[0])
        found.append({
            "row": "agent-action-capsule" if match else cells[0],
            "language": match.group(1) if match else cells[1],
            "released": cells[2],
            "own_vectors": ("own" in cells[5].lower()) if len(cells) > 5 else False,
        })
    return found


def build() -> dict:
    interop = (SNAP / "INTEROP.md").read_text(encoding="utf-8")
    impls = (SNAP / "IMPLEMENTATIONS.md").read_text(encoding="utf-8")
    pypi = json.loads((SNAP / "PYPI.json").read_text(encoding="utf-8"))
    info = pypi["info"]
    releases = pypi.get("releases", {})
    uploads = sorted((file["upload_time_iso_8601"], version)
                     for version, files in releases.items() for file in files if file.get("upload_time_iso_8601"))
    rows = _interop_rows(interop)
    verified = [r for r in rows if r["status"] == "ran & verified"]
    with_record = [r for r in verified if r["has_public_record"]]
    impl_rows = _implementations(impls)
    own = [r for r in impl_rows if r["row"] == "agent-action-capsule"]
    third_party = [r for r in impl_rows if r["row"] != "agent-action-capsule"]
    previous = json.loads(PREVIOUS.read_text(encoding="utf-8")) if PREVIOUS.is_file() else {}

    corrections = []
    if previous:
        recorded = previous.get("interop_registry", {}).get("corrected", {})
        if recorded:
            corrections.append({
                "field": "interop_registry.rows_with_public_record",
                "previous": recorded.get("previous"),
                "now": len(with_record),
                "why": recorded.get("why"),
            })
        old_version = previous.get("pypi", {}).get("version")
        if old_version and old_version != info["version"]:
            corrections.append({"field": "pypi.version", "previous": old_version, "now": info["version"],
                                "why": "the package released again"})

    return {
        "subject": "agent-action-capsule (AAC), Action State Group",
        "snapshot": "docs/peer-snapshots/aac-20261203",
        "sources": {name: SOURCES[name] for name in SOURCES},
        "snapshot_sha256": _digests(),
        "pypi": {
            "version": info["version"],
            "releases": len(releases),
            "latest_upload": uploads[-1][0] if uploads else None,
            "declared_draft": ((info.get("project_urls") or {}).get("Draft", "").rstrip("/")
                               .rsplit("/", 1)[-1] or None),
        },
        "interop": {
            "rows": len(rows),
            "ran_and_verified": len(verified),
            "with_public_record": len(with_record),
            "statuses": sorted({r["status"] for r in rows}),
            "parties": [r["party"] for r in with_record],
            "artifact_pending": [r["party"] for r in rows if "artifact pending" in r["status"]],
        },
        "implementations": {
            "own_languages": sorted(r["language"] for r in own),
            "own_releases": {r["language"]: r["released"] for r in own},
            "third_party_rows": len(third_party),
            "third_party_with_own_vectors": sum(1 for r in third_party if r["own_vectors"]),
        },
        "corrections_to_our_earlier_reading": corrections,
        "ours_for_comparison": {
            "independent_third_party_runs": 0,
            "verifier_languages": ["python", "javascript", "go"],
            "note": "our Go checker runs on the two shipped bundle cases only; theirs ships four released languages",
        },
        "not_read_here": [
            "their vectors/ directory (GitHub API answered 403 from this host)",
            "their test counts and nesting ceilings, as measured on 2026-11-18 and not re-probed",
        ],
        "limit": ("Counts come from two markdown tables and one metadata document. A row saying 'ran & "
                  "verified' is their statement about their own counterparty; we record it as a statement, "
                  "not as a fact we verified."),
    }


def render_md(doc: dict) -> str:
    out = ["# The peer, read from its own bytes", ""]
    out.append("Snapshot `%s`, kept in the repository so this read can be repeated offline." % doc["snapshot"])
    out.append("")
    out.append("| what | value |")
    out.append("|---|---|")
    out.append("| PyPI version | `%s` (%d releases, newest %s) |" % (
        doc["pypi"]["version"], doc["pypi"]["releases"], doc["pypi"]["latest_upload"]))
    out.append("| draft it answers to, in its metadata | `%s` |" % doc["pypi"]["declared_draft"])
    out.append("| interop rows with a public record | %d of %d rows |" % (
        doc["interop"]["with_public_record"], doc["interop"]["rows"]))
    out.append("| its own released languages | %s |" % ", ".join(
        "%s (%s)" % (lang, doc["implementations"]["own_releases"].get(lang, "?"))
        for lang in doc["implementations"]["own_languages"]))
    out.append("| third-party implementations listed | %d, of which %d ship their own vectors |" % (
        doc["implementations"]["third_party_rows"], doc["implementations"]["third_party_with_own_vectors"]))
    out.append("")
    if doc["corrections_to_our_earlier_reading"]:
        out.append("## Corrections to our own earlier reading")
        out.append("")
        for item in doc["corrections_to_our_earlier_reading"]:
            out.append("- `%s`: we said %s, the table says %s - %s." % (
                item["field"], item["previous"], item["now"], item["why"]))
        out.append("")
    out.append("## Where we stand against it")
    out.append("")
    out.append("- independent third-party runs: **%d** for us, **%d** for it." % (
        doc["ours_for_comparison"]["independent_third_party_runs"], doc["interop"]["with_public_record"]))
    out.append("- verifier languages: **%d** for us (%s), **%d** released by it." % (
        len(doc["ours_for_comparison"]["verifier_languages"]),
        ", ".join(doc["ours_for_comparison"]["verifier_languages"]),
        len(doc["implementations"]["own_languages"])))
    out.append("")
    out.append("## What this does not read")
    out.append("")
    for line in doc["not_read_here"]:
        out.append("- %s" % line)
    out.append("")
    out.append(doc["limit"])
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.fetch:
        print("fetched: %s" % fetch())
    doc = build()
    if args.write:
        JSON_OUT.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        MD_OUT.write_text(render_md(doc), encoding="utf-8")
        print("written: %s, %s" % (JSON_OUT.name, MD_OUT.name))
    if args.check:
        ok = json.loads(JSON_OUT.read_text(encoding="utf-8")) == doc
        ok = ok and MD_OUT.read_text(encoding="utf-8") == render_md(doc)
        print("PEER %s (rows=%d, languages=%d)" % ("OK" if ok else "FAIL",
                                                   doc["interop"]["with_public_record"],
                                                   len(doc["implementations"]["own_languages"])))
        return 0 if ok else 1
    print("PEER rows=%d languages=%d" % (doc["interop"]["with_public_record"],
                                         len(doc["implementations"]["own_languages"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
