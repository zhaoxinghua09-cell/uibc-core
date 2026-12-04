"""Ask the ecosystem's own verifier, not our own reading of the JSON.

tools/provenance_binds.py compares a hash to a statement. That is our code
judging our reading of a bundle. This asks `pypi-attestations` - the library
PyPI's own tooling uses - to verify the sigstore bundle against the Sigstore
trust root and the transparency log, with the publisher taken from the bundle.

That is the difference between "the statement names this file" and "a verifier
that is not ours accepts this file as built by that workflow".

    python3 tools/ecosystem_verify.py --project sigstore --file sigstore-4.6.0-py3-none-any.whl
    python3 tools/ecosystem_verify.py --from docs/ecosystem-verify-payload.json --write

Exit 0 verified, 1 failed or nothing to verify, 3 cannot judge (the verifier is
not installed here, or the network said no).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "docs" / "ecosystem-verify-payload.json"
READING = ROOT / "docs" / "ecosystem-verify.json"
PAGE = ROOT / "docs" / "ECOSYSTEM-VERIFY.md"

VERIFIED = "verified by the ecosystem's verifier"
FAILED = "the verifier rejected it"
NO_ATTESTATION = "nothing to verify"
CANNOT = "cannot judge"


def judge(status: str | None, error: str | None = None) -> dict:
    if status == "verified":
        return {"verdict": VERIFIED, "reason": "sigstore bundle accepted against the trust root"}
    if status == "rejected":
        return {"verdict": FAILED, "reason": error or "the verifier raised"}
    if status == "absent":
        return {"verdict": NO_ATTESTATION, "reason": "the index serves no attestation for this file"}
    return {"verdict": CANNOT, "reason": error or "the verifier could not run"}


def _get(url: str, timeout: int = 120) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "uibc-agent"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def run(project: str, filename: str) -> dict:
    try:
        from pypi_attestations import Distribution, Provenance  # noqa: PLC0415
        import pypi_attestations  # noqa: PLC0415
    except Exception:
        out = judge(None, "pypi-attestations is not installed in this interpreter")
        out.update({"project": project, "filename": filename})
        return out

    code, meta_raw = _get("https://pypi.org/pypi/%s/json" % project)
    if code != 200:
        out = judge(None, "pypi json said %s" % code)
        out.update({"project": project, "filename": filename})
        return out
    meta = json.loads(meta_raw)
    version = meta["info"]["version"]
    entry = next((u for u in meta["urls"] if u["filename"] == filename), None)
    if entry is None:
        out = judge(None, "that file is not on the current release")
        out.update({"project": project, "filename": filename})
        return out

    pcode, praw = _get("https://pypi.org/integrity/%s/%s/%s/provenance" % (project, version, filename))
    if pcode != 200 or not praw:
        out = judge("absent")
        out.update({"project": project, "version": version, "filename": filename})
        return out
    prov = json.loads(praw)

    dcode, body = _get(entry["url"])
    if dcode != 200:
        out = judge(None, "could not download the file (%s)" % dcode)
        out.update({"project": project, "version": version, "filename": filename})
        return out

    workdir = pathlib.Path(tempfile.mkdtemp(prefix="vfy-"))
    path = workdir / filename
    path.write_bytes(body)

    status, error, identity = None, None, None
    try:
        p = Provenance.model_validate(prov)
        dist = Distribution.from_file(path)
        for bundle in p.attestation_bundles:
            publisher = bundle.publisher
            for att in bundle.attestations:
                identity, _claims = att.verify(publisher, dist)
                status = "verified"
    except Exception as e:  # the verifier's own failure is a result, not a crash
        status, error = "rejected", "%s: %s" % (type(e).__name__, str(e)[:200])

    out = judge(status, error)
    out.update({"project": project, "version": version, "filename": filename,
                "bytes": len(body), "publisher": str(prov["attestation_bundles"][0].get("publisher")),
                "identity": identity, "verifier": "pypi-attestations %s" % getattr(pypi_attestations, "__version__", "?")})
    return out


def render(rows: list[dict], fetched_at: str | None) -> str:
    lines = ["# The ecosystem's verifier, not ours", ""]
    if fetched_at:
        lines += ["Read at `%s` UTC. Verifier: `pypi-attestations`." % fetched_at, ""]
    lines += ["| project | file | publisher | verdict |", "|---|---|---|---|"]
    for r in rows:
        lines.append("| %s | `%s` | %s | **%s** |" % (
            r["project"], r["filename"], r.get("publisher") or "-", r["verdict"]))
    lines += ["", "## What makes this different from the last two rounds", "",
              "Round one asked whether a bundle exists. Round two compared a hash to the statement. "
              "This asks a verifier written by someone else to accept the file against the Sigstore "
              "trust root and the transparency log. Our code does not decide the outcome; it only "
              "records what another implementation said.", "",
              "## What this would miss", "",
              "It trusts the same Sigstore root everybody trusts, so a compromise of that root is "
              "invisible here. It checks the files listed and no others. And it says nothing about "
              "the source: a workflow can be genuine and still build something nobody wants.", ""]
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
        rows = [run(args.project, args.file)]
        PAYLOAD.write_text(json.dumps({"schema": "uibc-ecosystem-verify/1",
                                       "fetched_at": fetched_at, "files": rows}, indent=2) + "\n",
                           encoding="utf-8")
    else:
        src = pathlib.Path(args.src or PAYLOAD)
        if not src.is_file():
            print("no payload at %s - cannot judge (exit 3)" % src)
            return 3
        payload = json.loads(src.read_text(encoding="utf-8"))
        fetched_at = payload.get("fetched_at")
        rows = payload.get("files") or []

    if not rows or all(r["verdict"] == CANNOT for r in rows):
        print("the verifier never ran - cannot judge (exit 3)")
        return 3
    print(json.dumps(rows, indent=2) if args.json else render(rows, fetched_at))
    if args.write:
        READING.write_text(json.dumps({"schema": "uibc-ecosystem-verify-reading/1",
                                       "fetched_at": fetched_at, "files": rows}, indent=2) + "\n",
                           encoding="utf-8")
        PAGE.write_text(render(rows, fetched_at), encoding="utf-8")
        print("written: %s, %s" % (READING.relative_to(ROOT), PAGE.relative_to(ROOT)))
    return 0 if all(r["verdict"] == VERIFIED for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
