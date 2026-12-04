"""Does the attestation actually cover the bytes on the index?

tools/pypi_provenance.py answers "is there an attestation". That is a weak
question: a bundle can exist and name a different file. This one downloads the
artefact, hashes it, and compares that hash to the subject digest inside the
signed statement. Only then does the attestation say anything about this file.

    python3 tools/provenance_binds.py --project sigstore --file sigstore-4.6.0-py3-none-any.whl
    python3 tools/provenance_binds.py --from docs/provenance-binding-payload.json --write

Exit 0 every checked file binds, 1 any file does not bind or has no subject,
3 cannot judge (nothing checked).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import pathlib
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "docs" / "provenance-binding-payload.json"
READING = ROOT / "docs" / "provenance-binding.json"
PAGE = ROOT / "docs" / "PROVENANCE-BINDING.md"

BINDS = "binds"
DOES_NOT_BIND = "does not bind"
NO_SUBJECT = "no subject to compare"
UNCHECKED = "cannot judge"


def subject_digests(provenance: dict) -> list[str]:
    """Every sha256 named as a subject in every statement of every bundle."""
    out: list[str] = []
    for bundle in provenance.get("attestation_bundles") or []:
        for att in bundle.get("attestations") or []:
            env = att.get("envelope") or {}
            raw = env.get("statement")
            if not raw:
                continue
            try:
                stmt = json.loads(base64.b64decode(raw))
            except Exception:
                continue
            for s in stmt.get("subject") or []:
                d = (s.get("digest") or {}).get("sha256")
                if d:
                    out.append(d.lower())
    return sorted(set(out))


def judge(local_sha256: str | None, subjects: list[str]) -> dict:
    if local_sha256 is None:
        return {"verdict": UNCHECKED, "reason": "the file was never hashed"}
    if not subjects:
        return {"verdict": NO_SUBJECT, "reason": "the attestation names no sha256 subject"}
    if local_sha256.lower() in subjects:
        return {"verdict": BINDS, "reason": "the signed statement names this exact file"}
    return {"verdict": DOES_NOT_BIND,
            "reason": "the attestation names something else", "subjects": subjects}


def _get(url: str, timeout: int = 60) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "uibc-agent"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def check(project: str, filename: str) -> dict:
    code, meta_raw = _get("https://pypi.org/pypi/%s/json" % project)
    if code != 200:
        return {"project": project, "filename": filename, "verdict": UNCHECKED,
                "reason": "pypi json said %s" % code}
    meta = json.loads(meta_raw)
    version = meta["info"]["version"]
    entry = next((u for u in meta["urls"] if u["filename"] == filename), None)
    if entry is None:
        return {"project": project, "filename": filename, "verdict": UNCHECKED,
                "reason": "that file is not on the current release"}
    pcode, praw = _get("https://pypi.org/integrity/%s/%s/%s/provenance" % (project, version, filename))
    prov = json.loads(praw) if pcode == 200 and praw else {}
    subjects = subject_digests(prov)

    dcode, body = _get(entry["url"])
    local = hashlib.sha256(body).hexdigest() if dcode == 200 else None
    index_digest = (entry.get("digests") or {}).get("sha256")
    out = judge(local, subjects)
    out.update({
        "project": project,
        "version": version,
        "filename": filename,
        "bytes": len(body) if dcode == 200 else 0,
        "downloaded_sha256": local,
        "index_sha256_agrees": bool(local and index_digest and local == index_digest),
        "attestation_present": pcode == 200,
    })
    return out


def render(rows: list[dict], fetched_at: str | None) -> str:
    lines = ["# Does the attestation cover the bytes", ""]
    if fetched_at:
        lines += ["Read at `%s` UTC." % fetched_at, ""]
    lines += ["| project | file | downloaded | index agrees | attestation | verdict |",
              "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| %s | `%s` | %s | %s | %s | **%s** |" % (
            r["project"], r["filename"],
            ("%d B" % r["bytes"]) if r.get("bytes") else "-",
            "yes" if r.get("index_sha256_agrees") else "no",
            "present" if r.get("attestation_present") else "absent",
            r["verdict"]))
    lines += ["", "## Why this is a different question from last round", "",
              "Presence of a bundle is a claim that someone attested something. This compares the "
              "sha256 of the file as served to the sha256 named inside the signed statement. A "
              "bundle that names another file, another version, or nothing at all would pass the "
              "presence check and fail this one.", "",
              "## What this would miss", "",
              "It does not verify the signature chain: it reads the statement, not whether the "
              "certificate was valid at signing time. It also checks whatever file the caller "
              "asked for, so it says nothing about files nobody checked.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", default=None)
    ap.add_argument("--file", default=None)
    ap.add_argument("--from", dest="src", default=None)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.project and args.file:
        import datetime
        fetched_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = [check(args.project, args.file)]
        payload = {"schema": "uibc-provenance-binding/1", "fetched_at": fetched_at, "files": rows}
        PAYLOAD.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    else:
        src = pathlib.Path(args.src or PAYLOAD)
        if not src.is_file():
            print("no payload at %s - cannot judge (exit 3)" % src)
            return 3
        payload = json.loads(src.read_text(encoding="utf-8"))
        fetched_at = payload.get("fetched_at")
        rows = payload.get("files") or []

    if not rows or all(r.get("verdict") == UNCHECKED for r in rows):
        print("nothing checked - cannot judge (exit 3)")
        return 3

    print(json.dumps(rows, indent=2) if args.json else render(rows, fetched_at))
    if args.write:
        READING.write_text(json.dumps({"schema": "uibc-provenance-binding-reading/1",
                                       "fetched_at": fetched_at, "files": rows},
                                      indent=2) + "\n", encoding="utf-8")
        PAGE.write_text(render(rows, fetched_at), encoding="utf-8")
        print("written: %s, %s" % (READING.relative_to(ROOT), PAGE.relative_to(ROOT)))
    return 0 if all(r.get("verdict") == BINDS for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
