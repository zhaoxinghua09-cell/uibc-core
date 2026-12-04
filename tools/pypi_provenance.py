"""Does PyPI say where the bytes came from?

PEP 740 puts a signed attestation next to an uploaded file, and PyPI serves it at
/integrity/<project>/<version>/<file>/provenance. A reader who downloads a wheel
can ask that endpoint two things: was this built by a workflow, and which
repository was it built from.

Same answer shape as the rest of the repository: a verdict, an exit code, and a
refusal to call "not looked at" a pass.

    python3 tools/pypi_provenance.py --fetch --project uibc-core=zhaoxinghua09-cell/uibc-core --write
    python3 tools/pypi_provenance.py --from docs/pypi-provenance-payload.json --check

Exit 0 attested, 1 not attested (or partially), 3 cannot judge.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "docs" / "pypi-provenance-payload.json"
READING = ROOT / "docs" / "pypi-provenance.json"
PAGE = ROOT / "docs" / "PYPI-PROVENANCE.md"

ATTESTED = "attested"
PARTIAL = "partially attested"
ABSENT = "not attested"


def judge(project: dict) -> dict:
    files = project.get("files") or []
    present = [f for f in files if f.get("present")]
    named = [f for f in present if f.get("names_source")]
    if not files:
        verdict = "cannot judge"
    elif len(present) == len(files):
        verdict = ATTESTED
    elif present:
        verdict = PARTIAL
    else:
        verdict = ABSENT
    return {
        "project": project.get("project"),
        "version": project.get("version"),
        "expected_repo": project.get("expected_repo"),
        "files": len(files),
        "attested_files": len(present),
        "attested_and_naming_the_repo": len(named),
        "repositories_named": sorted({f["repo"] for f in present if f.get("repo")}),
        "workflows": sorted({f["workflow"] for f in present if f.get("workflow")}),
        "verdict": verdict,
    }


def _get(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": "uibc-agent"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


def fetch(project: str, expected_repo: str) -> dict:
    status, meta = _get("https://pypi.org/pypi/%s/json" % project)
    if status != 200 or not meta:
        return {"project": project, "version": None, "expected_repo": expected_repo,
                "files": [], "error": "pypi said %s" % status}
    version = meta["info"]["version"]
    files = []
    for u in meta.get("urls") or []:
        code, prov = _get("https://pypi.org/integrity/%s/%s/%s/provenance" % (project, version, u["filename"]))
        entry = {"filename": u["filename"], "present": code == 200}
        if code == 200 and prov:
            bundles = prov.get("attestation_bundles") or []
            pub = (bundles[0].get("publisher") or {}) if bundles else {}
            entry["repo"] = pub.get("repository")
            entry["workflow"] = pub.get("workflow")
            entry["names_source"] = (entry.get("repo") or "").lower() == expected_repo.lower()
            entry["provenance_bytes"] = len(json.dumps(prov))
        files.append(entry)
    out = {"project": project, "version": version, "expected_repo": expected_repo, "files": files}
    return out


def render(readings: list[dict], fetched_at: str | None) -> str:
    lines = ["# PyPI provenance", ""]
    if fetched_at:
        lines += ["Read at `%s` UTC. Source: `https://pypi.org/integrity/<project>/<version>/<file>/provenance`." % fetched_at, ""]
    lines += ["| project | version | files | attested | names the repo | verdict |",
              "|---|---|---|---|---|---|"]
    for r in readings:
        lines.append("| %s | %s | %d | %d | %d | **%s** |" % (
            r["project"], r["version"], r["files"], r["attested_files"],
            r["attested_and_naming_the_repo"], r["verdict"]))
    lines += ["", "## What a reader can do with this", ""]
    lines += ["A file that is attested can be traced to a workflow and a repository before it is "
              "installed, without trusting this page. A file that is not attested can still be "
              "installed, and that is the whole point of the column: absence of an attestation is "
              "not evidence of tampering, it is evidence that nobody can check the origin from "
              "the index alone.", ""]
    lines += ["## What this would miss", "",
              "An attestation that exists but lies is not caught here: this reads the publisher "
              "and the workflow a bundle names, not whether the workflow did what it claims. It "
              "also says nothing about the sdist building into the same wheel, or about a file "
              "uploaded by someone whose key was stolen.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", default=None)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--project", action="append", default=[], help="pkg=owner/repo")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    fetched_at = None
    if args.fetch:
        if not args.project:
            print("--fetch needs at least one --project pkg=owner/repo")
            return 3
        projects = []
        for spec in args.project:
            pkg, _, repo = spec.partition("=")
            projects.append(fetch(pkg.strip(), repo.strip()))
        import datetime
        fetched_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload = {"schema": "uibc-pypi-provenance/1", "fetched_at": fetched_at, "projects": projects}
        PAYLOAD.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print("written: %s" % PAYLOAD.relative_to(ROOT))
    else:
        src = pathlib.Path(args.src or PAYLOAD)
        if not src.is_file():
            print("no payload at %s - cannot judge (exit 3)" % src)
            return 3
        payload = json.loads(src.read_text(encoding="utf-8"))
        fetched_at = payload.get("fetched_at")

    readings = [judge(p) for p in payload.get("projects") or []]
    if not readings:
        print("the payload names no projects - cannot judge (exit 3)")
        return 3
    if any(r["files"] == 0 for r in readings):
        print("at least one project reported no files - cannot judge that one (exit 3)")
        return 3
    text = render(readings, fetched_at)
    print(json.dumps(readings, indent=2) if args.json else text)
    if args.write:
        READING.write_text(json.dumps({"schema": "uibc-pypi-provenance-reading/1",
                                       "fetched_at": fetched_at, "readings": readings},
                                      indent=2) + "\n", encoding="utf-8")
        PAGE.write_text(text, encoding="utf-8")
        print("written: %s, %s" % (READING.relative_to(ROOT), PAGE.relative_to(ROOT)))
    if args.check:
        if not READING.is_file():
            print("FAIL no committed reading")
            return 1
        if json.loads(READING.read_text(encoding="utf-8"))["readings"] != readings:
            print("FAIL the committed reading describes different files")
            return 1
        print("CHECK OK")
    return 0 if all(r["verdict"] == ATTESTED for r in readings) else 1


if __name__ == "__main__":
    sys.exit(main())
