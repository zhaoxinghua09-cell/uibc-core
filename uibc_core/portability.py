"""Leaving: what the data looks like on the way out, and who else could run this.

Execution order 22 sets one bar above everything else in this repository: an
outsider must be able to take their data and go, and a third party must be able to
take over. That inverts the usual priority. Until now every module here answered
"does this hold up?"; this one has to answer "does this let go?".

Three choices shape it.

* The export is **one JSON document, embedded, not referenced**. A bundle that
  says "see governance/releases.json in the repository" is not portable: the day
  the repository is gone, so is the data. Files small enough to carry are carried
  verbatim; anything larger is named with its sha256 and explicitly marked
  `embedded: false`, so a reader can tell "not here" from "lost".

* History keeps its **first** verification and every later one separately. Section
  5 forbids presenting a re-check as though it were the original run. Each entry
  seals `{path, first_verified, verifier_version, rule_version}` under
  `seal_sha`; re-running a verifier appends to `revalidations` and never touches
  the seal. Editing the first-verified stamp breaks the seal, and `verify_bundle`
  reports P5 rather than accepting the newer, friendlier date.

* Substitutability is counted, not asserted. The claim "the official
  implementation is not the only viable one" needs a second implementation by a
  second organisation actually running the conformance suite. `independent_implementations`
  reads `governance/reproductions.json` and counts organisations other than ours.
  Today that count is zero, so the module says zero, and the component matrix
  reports NOT_MET with the reason attached. A gate that could only ever pass would
  not be a gate.
"""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile

from .canonical import hash_obj

# ---------------------------------------------------------------------------
# Section 2: eight things a customer must be able to take with them.

EXPORT_KINDS = {
    "IDENTITY": ("identities and identifier records",
                 ("governance/published-identities.json",)),
    "AUTHORIZATION": ("authorizations and revocations",
                      ("conformance/decisions/cases", "docs/assurance/REVOCATION-DEMO.md")),
    "TEST_VECTOR": ("test vectors", ("vectors",)),
    "VERIFICATION_REPORT": ("verification reports",
                            ("governance/verifier-network-report.json",)),
    # The transparency log is deliberately **not** an export source, although it is the
    # most evidence-like file here. It holds a leaf whose digest is this bundle's, and
    # a bundle that carried the log would carry the digest of the document containing
    # it -- two files that rewrite each other forever. Evidence is exported as its
    # index plus the incidents that shaped it; the completeness check for the log is
    # `transparency_gate.py --check`, which does not depend on this module.
    "EVIDENCE": ("evidence references and integrity information",
                 ("docs/EVIDENCE-INDEX.md", "governance/incidents.json")),
    "VERSION_RULE": ("versions and rule records",
                     ("governance/releases.json", "governance/protocol-versions.json")),
    "INTEROP": ("interoperability test results", ("governance/crossgen.json",)),
    "AUDIT_EVENT": ("audit events", ("governance/event-log.json",)),
}

# Files above this size travel by reference. 256 KiB keeps a bundle readable in a
# text editor while still carrying every governance record in full.
EMBED_LIMIT = 256 * 1024

SEAL_FIELDS = ("path", "first_verified", "verifier_version", "rule_version")


def _now():
    import datetime as dt
    return dt.datetime.now().replace(microsecond=0).isoformat()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _expand(root, entry):
    """Turn one declared path into files. A directory is walked, sorted, and every
    file under it is returned; a missing path returns nothing at all, so the caller
    can report ABSENT instead of an empty list that looks like a clean zero."""
    full = os.path.join(root, entry)
    if os.path.isfile(full):
        return [entry]
    if os.path.isdir(full):
        out = []
        for dirpath, dirnames, names in os.walk(full):
            dirnames[:] = sorted(d for d in dirnames
                                 if d not in ("__pycache__", ".pytest_cache"))
            for name in sorted(names):
                rel = os.path.relpath(os.path.join(dirpath, name), root)
                out.append(rel.replace(os.sep, "/"))
        return sorted(out)
    return []


def _entry(root, rel, verifier_version, rule_version, at):
    with open(os.path.join(root, rel), "rb") as fh:
        data = fh.read()
    embedded = len(data) <= EMBED_LIMIT
    ent = {
        "path": rel,
        "sha256": _sha(data),
        "bytes": len(data),
        "embedded": embedded,
        "first_verified": at,
        "verifier_version": verifier_version,
        "rule_version": rule_version,
        "revalidations": [],
    }
    ent["seal_sha"] = hash_obj({k: ent[k] for k in SEAL_FIELDS})
    if embedded:
        # Verbatim text, not a re-serialised object. `json.dumps(json.load(f))` can
        # reorder or re-space a file, and the sha256 is over bytes; a bundle whose
        # own content fails its own digest is the smallest possible version of the
        # problem this order is about. Consumers read `content` as text and parse it
        # when `content_type` says json.
        text = data.decode("utf-8", errors="replace")
        ent["content_type"] = "json" if rel.endswith(".json") else "text"
        ent["content"] = text
    return ent


def _as_of(root="."):
    """The date the bundle describes, read from the sources rather than the clock.

    A wall-clock stamp would make `--check` disagree with itself on every run and
    make the bundle differ between two people who exported the same commit. What a
    reader needs is "which tree is this", and the tree already dates itself."""
    cands = []
    for rel, keys in (("governance/releases.json", ("date", "published_at")),
                      ("governance/protocol-versions.json", ("date",)),
                      ("governance/crossgen.json", ("ran_at",))):
        try:
            with io.open(os.path.join(root, rel), encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            continue
        rows = doc.get("releases") if isinstance(doc, dict) else None
        if isinstance(rows, list):
            for r in rows:
                for k in keys:
                    if isinstance(r, dict) and isinstance(r.get(k), str):
                        cands.append(r[k][:10])
        for k in keys:
            if isinstance(doc.get(k), str):
                cands.append(doc[k][:10])
    cands = [c for c in cands if re.match(r"^\d{4}-\d{2}-\d{2}$", c)]
    return max(cands) if cands else "UNKNOWN"


def export_bundle(root=".", verifier_version="uibc_core.verify", rule_version=None,
                  at=None):
    """Build the export document. `rule_version` defaults to the newest tag in
    `governance/releases.json`, read rather than declared: a rule version typed by
    hand is a rule version that goes stale silently."""
    at = at or _as_of(root)
    if rule_version is None:
        rule_version = _newest_tag(root) or "UNKNOWN"
    kinds = {}
    for kind, (label, paths) in EXPORT_KINDS.items():
        files = []
        missing = []
        for p in paths:
            got = _expand(root, p)
            if not got:
                missing.append(p)
            files.extend(got)
        files = sorted(set(files))
        kinds[kind] = {
            "label": label,
            "format": "json" if all(f.endswith(".json") for f in files) else "json+markdown",
            "declared": list(paths),
            "absent": missing,
            "count": len(files),
            "entries": [_entry(root, f, verifier_version, rule_version, at) for f in files],
        }
    core = {
        "schema": "uibc-export-bundle/1",
        "note": ("One self-contained document. Every entry carries its sha256, its "
                 "first verification, and any later re-verifications kept apart "
                 "from it. Entries too large to embed say so; none of them say so "
                 "silently."),
        "generated_at": at,
        "note_at": ("the bundle is dated by its sources, not by the clock: two people "
                    "exporting the same commit get the same bytes"),
        "verifier_version": verifier_version,
        "rule_version": rule_version,
        "kinds": kinds,
    }
    core["bundle_digest"] = hash_obj(core)
    return core


def _newest_tag(root):
    path = os.path.join(root, "governance", "releases.json")
    try:
        with io.open(path, encoding="utf-8") as fh:
            rel = json.load(fh).get("releases") or []
    except (OSError, ValueError):
        return None
    tags = [r.get("tag") or r.get("version") for r in rel if isinstance(r, dict)]
    tags = [t for t in tags if t]
    return sorted(tags)[-1] if tags else None


def verify_bundle(bundle):
    """Return a list of violations. Empty means the document verifies.

    P1 unknown kind, P2 entry missing a field, P3 content disagrees with its
    sha256, P4 the bundle digest disagrees with its body, P5 a first-verified stamp
    was rewritten (the seal moved), P6 a revalidation is dated before the run it
    claims to confirm, P7 an entry is not embedded and does not say it is absent,
    P8 two entries claim the same path.

    P8 was added in v33 after the tamper corpus showed a bundle could list the same
    path twice with different content and still verify: a restore would then write
    one and lose the other, and which one survived would depend on iteration order.
    """
    errors = []
    if not isinstance(bundle, dict) or "kinds" not in bundle:
        return ["P0 not an export bundle"]
    body = {k: v for k, v in bundle.items() if k != "bundle_digest"}
    if "bundle_digest" not in bundle:
        errors.append("P4 bundle has no digest")
    elif hash_obj(body) != bundle["bundle_digest"]:
        errors.append("P4 bundle digest does not match its body")
    seen_paths = {}
    for kind, section in (bundle.get("kinds") or {}).items():
        if kind not in EXPORT_KINDS:
            errors.append(f"P1 unknown export kind {kind!r}")
            continue
        for i, ent in enumerate(section.get("entries") or []):
            missing = [f for f in SEAL_FIELDS if f not in ent]
            if missing:
                errors.append(f"P2 {kind}[{i}] missing {','.join(missing)}")
                continue
            first = seen_paths.get(ent["path"])
            if first:
                errors.append(f"P8 {kind}[{i}] {ent['path']}: path also claimed by "
                              f"{first}; a restore would lose one of them")
            else:
                seen_paths[ent["path"]] = f"{kind}[{i}]"
            if hash_obj({k: ent[k] for k in SEAL_FIELDS}) != ent.get("seal_sha"):
                errors.append(f"P5 {kind}[{i}] {ent['path']}: first-verified stamp "
                              f"was rewritten after sealing")
            if not ent.get("embedded") and ent.get("content") is not None:
                errors.append(f"P7 {kind}[{i}] {ent['path']}: marked not embedded "
                              f"but carries content")
            if ent.get("embedded"):
                data = _content_bytes(ent["content"])
                if _sha(data) != ent.get("sha256"):
                    errors.append(f"P3 {kind}[{i}] {ent['path']}: content does not "
                                  f"match its sha256")
            for j, rev in enumerate(ent.get("revalidations") or []):
                if not rev.get("revalidated_at") or not rev.get("verifier_version") \
                        or not rev.get("rule_version"):
                    errors.append(f"P6 {kind}[{i}] revalidation {j} lacks a date or a "
                                  f"verifier/rule version")
                    continue
                if rev["revalidated_at"] < ent["first_verified"]:
                    errors.append(f"P6 {kind}[{i}] revalidation {j} is dated before "
                                  f"the original run it claims to confirm")
    return errors


def _content_bytes(content):
    if isinstance(content, str):
        return content.encode("utf-8")
    return json.dumps(content, ensure_ascii=False, indent=2).encode("utf-8")


def revalidate(entry, at, verifier_version, rule_version, result="agrees"):
    """Append a re-verification. The original stamp and its seal are untouched:
    this is the only function that may add to `revalidations`, and it cannot
    rewrite history because it does not receive the sealed fields."""
    entry = dict(entry)
    entry["revalidations"] = list(entry.get("revalidations") or []) + [{
        "revalidated_at": at,
        "verifier_version": verifier_version,
        "rule_version": rule_version,
        "result": result,
    }]
    return entry


# ---------------------------------------------------------------------------
# Section 3: what a component must publish before anyone can replace it.

SUBSTITUTION_REQUIREMENTS = {
    "io_spec": "input and output specification",
    "data_format": "data format",
    "api": "API surface",
    "compatibility": "compatibility requirements",
    "alternative_implementation": "a second implementation by someone else",
    "conformance_tests": "conformance tests a stranger can run",
    "migration_method": "how to move data in and out",
}

COMPONENT_EVIDENCE = {
    "UIBC-Core": {
        "present": True,
        "io_spec": "docs/API-SCOPE.md", "data_format": "schemas",
        "api": "docs/api-scope.md", "compatibility": "docs/COMPATIBILITY.md",
        "conformance_tests": "conformance", "migration_method": "docs/MIGRATION-RESULTS.md"},
    "AITB": {
        "present": True,
        "io_spec": "docs/AITB-OPEN.md", "data_format": "benchmark",
        "api": "docs/AITB-OPEN.md", "compatibility": "docs/COMPATIBILITY.md",
        "conformance_tests": "benchmark", "migration_method": "docs/MIGRATION-RESULTS.md"},
    "Evidence-Engine": {
        "present": True,
        "io_spec": "docs/EVIDENCE-INDEX.md",
        "data_format": "governance/transparency-log.json",
        "api": "docs/TRANSPARENCY-LOG.md",
        "compatibility": "docs/COMPATIBILITY.md",
        "conformance_tests": "tests",
        "migration_method": "docs/MIGRATION-RESULTS.md"},
    "ORB": {
        # There is no ORB implementation in this repository. Its name appears in the
        # order and in prose; `Get-ChildItem -Recurse -Filter '*orb*'` returns
        # nothing. A component cannot be substitutable before it exists, and this
        # matrix says so rather than pointing at a document that describes a wish.
        "present": False,
        "io_spec": None, "data_format": None, "api": None,
        "compatibility": None, "conformance_tests": None, "migration_method": None},
    "Verifier-Network": {
        "present": True,
        "io_spec": "docs/VERIFIER-NETWORK.md",
        "data_format": "governance/verifier-network.json",
        "api": "docs/VERIFIER-NETWORK.md",
        "compatibility": "docs/COMPATIBILITY.md",
        "conformance_tests": "tests",
        "migration_method": "docs/MIGRATION-RESULTS.md"},
    "Registry-Server": {
        # The only artifact is source. A second party cannot reimplement a service
        # from a Python file, so these two requirements are reported as source-only.
        "present": True,
        "io_spec": "registry_server/server.py", "data_format": "registry",
        "api": "registry_server/server.py", "compatibility": "docs/COMPATIBILITY.md",
        "conformance_tests": "conformance",
        "migration_method": "docs/MIGRATION-RESULTS.md"},
    "LGD-Eval": {
        "present": True,
        "io_spec": "lgd-core", "data_format": "lgd-core",
        "api": "lgd-core", "compatibility": "docs/COMPATIBILITY.md",
        "conformance_tests": "conformance",
        "migration_method": "docs/MIGRATION-RESULTS.md"},
}

# Requirements whose only evidence is source code. Reported PARTIAL, not MET: a
# spec that must be reverse-engineered from a file is not an interface.
SOURCE_ONLY = {("Registry-Server", "io_spec"), ("Registry-Server", "api")}


def independent_implementations(root="."):
    """Second implementations, by organisation, that ran the conformance suite.

    Read from `governance/reproductions.json`. Ours counts zero: a reproduction we
    ran on a second machine is still us. This is the number section 3 lives or
    dies on, so it is computed rather than written into a page."""
    path = os.path.join(root, "governance", "reproductions.json")
    try:
        with io.open(path, encoding="utf-8") as fh:
            rows = json.load(fh).get("reproductions") or []
    except (OSError, ValueError):
        return {"count": 0, "organisations": [], "source": None}
    ours = {"uibc", "uibc project", "uibc-core", "ui bc"}
    orgs = sorted({(r.get("organisation") or "").strip() for r in rows
                   if (r.get("result") or "").lower() in ("success", "pass", "passed")})
    orgs = [o for o in orgs if o and o.lower() not in ours]
    return {"count": len(orgs), "organisations": orgs,
            "source": "governance/reproductions.json" if os.path.exists(path) else None}


def substitution_matrix(root="."):
    indep = independent_implementations(root)
    out = {}
    for comp, decl in COMPONENT_EVIDENCE.items():
        items = {}
        for req, label in SUBSTITUTION_REQUIREMENTS.items():
            if req == "alternative_implementation":
                items[req] = {
                    "requirement": label,
                    "state": "MET" if indep["count"] else "NOT_MET",
                    "evidence": indep["organisations"] or [],
                    "reason": (f"{indep['count']} independent organisation(s) ran the "
                               f"conformance suite") if indep["count"] else
                              "every recorded reproduction is ours; a second machine "
                              "of ours is not a second implementation",
                }
                continue
            path = decl.get(req)
            if not decl.get("present"):
                items[req] = {"requirement": label, "state": "ABSENT", "evidence": [],
                              "reason": "no implementation of this component exists in "
                                        "the repository, so it has nothing to specify"}
                continue
            present = bool(path) and os.path.exists(os.path.join(root, path))
            if (comp, req) in SOURCE_ONLY and present:
                items[req] = {"requirement": label, "state": "PARTIAL",
                              "evidence": [path],
                              "reason": "source only: the interface would have to be "
                                        "read out of the code"}
                continue
            items[req] = {"requirement": label,
                          "state": "MET" if present else "MISSING",
                          "evidence": [path] if present else [],
                          "reason": "" if present else f"{path} is not in the tree"}
        blocked = [k for k, v in items.items() if v["state"] != "MET"]
        out[comp] = {"requirements": items,
                     "state": "MET" if not blocked else "NOT_MET",
                     "blocked_by": blocked}
    return out


# ---------------------------------------------------------------------------
# Section 4: six ways to leave.

EXIT_SCENARIOS = {
    "PROVIDER_CHANGE": ("an enterprise changes UIBC service provider",
                        ["export the bundle from the outgoing provider",
                         "verify_bundle on the receiving side",
                         "re-sign new receipts; keep old ones"],
                        ["governance/export-bundle.json", "docs/COMPATIBILITY.md"]),
    "SELF_HOST": ("a user moves to their own deployment",
                  ["export", "restore into a local instance",
                   "run the conformance suite locally"],
                  ["docs/DEPLOY.md", "conformance"]),
    "OFFICIAL_VERIFIER_EOL": ("the official verifier stops being maintained",
                              ["point at a second verifier",
                               "re-run the vectors and compare"],
                              ["vectors", "independent_verifier"]),
    "THIRD_PARTY_TAKEOVER": ("a third party takes over maintenance",
                             ["fork", "run the suite", "publish the same vectors"],
                             ["conformance", "docs/CONTRIBUTING.md"]),
    "REPORT_MIGRATION": ("historical reports move to a new system",
                        ["carry first_verified with every entry",
                         "record the new run under revalidations"],
                        ["governance/export-bundle.json"]),
    "COMPONENT_RETIRED": ("a component is permanently retired",
                          ["publish a tombstone with the last bundle",
                           "name the replacement and its migration test"],
                          ["docs/DEPRECATION.md", "governance/components.json"]),
}


def exit_scenarios(root="."):
    out = {}
    for key, (label, steps, artifacts) in EXIT_SCENARIOS.items():
        present = [a for a in artifacts if os.path.exists(os.path.join(root, a))]
        absent = [a for a in artifacts if a not in present]
        out[key] = {
            "label": label,
            "steps": steps,
            "artifacts": {"present": present, "absent": absent},
            "state": "DOCUMENTED" if not absent else "INCOMPLETE",
            "rehearsed": False,
            "rehearsal": "not run yet",
        }
    return out


def rehearse_export(root=".", tmpdir=None):
    """Actually do it: export, write the bundle, read it back from a directory that
    holds nothing else, verify, and re-derive one entry's digest from the bundle
    alone. Returns a record of what happened.

    This is a dry run **by the same operator**. Section 7 asks for a third party to
    parse the export; this function cannot stand in for that, and the report must
    not let it."""
    import tempfile
    tmp = tmpdir or tempfile.mkdtemp(prefix="uibc-export-")
    bundle = export_bundle(root)
    path = os.path.join(tmp, "bundle.json")
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")
    with io.open(path, encoding="utf-8") as fh:
        back = json.load(fh)
    errors = verify_bundle(back)
    carried = {k: v["count"] for k, v in back["kinds"].items()}
    embedded = sum(1 for k in back["kinds"].values()
                   for e in k["entries"] if e.get("embedded"))
    total = sum(carried.values())
    return {
        # The path is a temp directory and differs on every run; a report that holds
        # it can never pass its own --check. What a reader needs is that the bundle
        # was re-read somewhere else, and how much of it travelled in full.
        "bundle": "<temp>/bundle.json",
        "bytes": os.path.getsize(path),
        "files": total,
        "embedded": embedded,
        "not_embedded": total - embedded,
        "errors": errors,
        "reparsed_without_the_repository": not errors,
        "operator": "same operator (UIBC); this is a dry run, not an outside read",
    }


# ---------------------------------------------------------------------------
# Section 6: seven things to settle before the door closes.

def exit_security(root="."):
    def have(path):
        return os.path.exists(os.path.join(root, path))

    return {
        "FULL_EXPORT": {
            "state": "MET" if have("governance/export-bundle.json") else "PENDING",
            "evidence": ["governance/export-bundle.json"],
            "note": "generated by tools/portability_gate.py from the tree itself"},
        "PERMISSION_REVOCATION": {
            "state": "UNKNOWN",
            "evidence": [],
            "note": ("no live tenants, so there is no permission to revoke here. The "
                     "revocation record format exists (conformance/decisions/cases) "
                     "but nothing has been revoked in production because nothing is "
                     "in production")},
        "KEY_HANDLING": {
            "state": "PARTIAL" if have("docs/assurance/REVOCATION-DEMO.md") else "UNKNOWN",
            "evidence": ["docs/assurance/REVOCATION-DEMO.md"],
            "note": ("keys are generated and revoked in a demonstration; no customer "
                     "key has ever been held by us")},
        "CREDENTIAL_INVALIDATION": {
            "state": "UNKNOWN", "evidence": [],
            "note": "no issued credential outside the demonstration corpus"},
        "SENSITIVE_DATA_CLEANUP": {
            "state": "PARTIAL" if have("governance/privacy-probes.json") else "UNKNOWN",
            "evidence": ["governance/privacy-probes.json"],
            "note": "probes cover what leaves an artifact, not what a host keeps"},
        "BACKUP_RETENTION": {
            "state": "PARTIAL" if have("docs/BACKUP-RESTORE.md") else "UNKNOWN",
            "evidence": ["docs/BACKUP-RESTORE.md"],
            "note": "restore is rehearsed; a retention schedule is written, not enforced"},
        "MIGRATION_INTEGRITY": {
            "state": "MET" if have("governance/export-bundle.json") else "PENDING",
            "evidence": ["governance/export-bundle.json"],
            "note": "verify_bundle recomputes every embedded digest after the move"},
    }


# ---------------------------------------------------------------------------
# Section 7: the six things that must be proved, plus the one they imply.

def archive_probe(root="."):
    """Can a customer leave without git, and without asking us?

    The old answer was "the files are JSON in a public repository", which is true
    and assumes the reader can run git. This builds the exit artefact - one zip,
    deterministic, carrying a plain-text README and a SHA256SUMS - opens it
    outside the repository, verifies the package from there, and checks that a
    single flipped byte is caught. Nothing here touches git.

    Every step goes through `python -m uibc_core.cli`, not through the library,
    because the criterion is about what a customer can do. The library being right
    while the command is wrong is not a state this probe may report as MET - and
    it did once: the zip landed in the caller's directory and `--check` looked for
    `x.zip.zip`, while this function stayed green because it called `build()`
    directly. The build runs from a directory that holds neither the package nor
    the archive, so a default that escapes the package's own folder fails here.
    """
    from . import access

    import shutil
    import zipfile

    tmp = tempfile.mkdtemp(prefix="uibc-exit-")
    result = {
        "deterministic": False,
        "self_describing": False,
        "verifies_outside_the_repository": False,
        "tamper_detected": False,
        "through_the_cli": False,
        "files": 0,
        "problems": [],
    }
    # The command has to be importable from wherever the rehearsal stands, so the
    # path points at the package's own directory - not at `root`, which is the
    # data under test and may be a copy somewhere else entirely.
    env = dict(os.environ,
               PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def cli(*args, cwd=None):
        return subprocess.run([sys.executable, "-m", "uibc_core.cli"] + list(args),
                              cwd=cwd or tmp, env=env, capture_output=True,
                              text=True)

    try:
        access.build_dataset(tmp)
        pkg = os.path.join(tmp, "case-1-sealed")
        # A directory that holds neither the package nor the archive: whoever runs
        # the command stands here, and the file must not land here.
        elsewhere = os.path.join(tmp, "elsewhere")
        os.makedirs(elsewhere)
        one = pkg + ".zip"

        first = cli("archive", pkg, cwd=elsewhere)
        if first.returncode != 0:
            result["problems"].append(
                "archive exited %d: %s" % (first.returncode,
                                           (first.stderr or first.stdout).strip()[:200]))
        result["through_the_cli"] = first.returncode == 0 and os.path.isfile(one)
        if first.returncode == 0 and not os.path.isfile(one):
            stray = [n for n in os.listdir(elsewhere) if n.endswith(".zip")]
            result["problems"].append(
                "the default archive did not land beside the package"
                + (" (found %s in the caller's directory)" % stray if stray else ""))

        def digest(path):
            h = hashlib.sha256()
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            return h.hexdigest()

        if os.path.isfile(one):
            first_digest = digest(one)
            os.unlink(one)
            second = cli("archive", pkg, cwd=elsewhere)
            if second.returncode == 0 and os.path.isfile(one):
                result["deterministic"] = digest(one) == first_digest
            else:
                result["problems"].append(
                    "rebuilding the archive failed (%d)" % second.returncode)
            with zipfile.ZipFile(one) as zf:
                names = zf.namelist()
            result["files"] = len([n for n in names
                                   if n not in ("README.txt", "SHA256SUMS")])

        if os.path.isfile(one):
            checked = cli("archive", one, "--check", cwd=elsewhere)
            result["self_describing"] = checked.returncode == 0
            if checked.returncode != 0:
                result["problems"].append(
                    "archive --check on the file itself failed: %s"
                    % (checked.stdout or checked.stderr).strip()[:200])
            # A hand-off is one file with no package beside it: check it there too.
            handed = os.path.join(elsewhere, "handoff.zip")
            shutil.copyfile(one, handed)
            rechecked = cli("archive", handed, "--check", cwd=elsewhere)
            if rechecked.returncode != 0:
                result["self_describing"] = False
                result["problems"].append(
                    "archive --check on a copied archive failed: %s"
                    % (rechecked.stdout or rechecked.stderr).strip()[:200])

        outside = os.path.join(tmp, "outside")
        os.makedirs(outside)
        root_name = os.path.basename(pkg)
        with zipfile.ZipFile(one) as zf:
            tops = {n.split("/")[0] for n in zf.namelist()
                    if n not in ("README.txt", "SHA256SUMS")}
            root_name = sorted(tops)[0] if len(tops) == 1 else root_name
            zf.extractall(outside)
        cmd = [sys.executable, "-m", "uibc_core.cli", "verify",
               os.path.join(outside, root_name)]
        run = subprocess.run(cmd, cwd=outside, env=env, capture_output=True,
                             text=True)
        result["verifies_outside_the_repository"] = run.returncode == 0
        if run.returncode != 0:
            result["problems"].append(
                "verify outside the repository exited %d" % run.returncode)

        # One byte in one evidence file, in the extracted copy only.
        for name in sorted(os.listdir(os.path.join(outside, root_name,
                                                   "evidence", "files"))):
            path = os.path.join(outside, root_name, "evidence", "files", name)
            with open(path, "rb") as fh:
                data = bytearray(fh.read())
            if not data:
                continue
            data[0] = data[0] ^ 0x01
            with open(path, "wb") as fh:
                fh.write(bytes(data))
            break
        after = subprocess.run(cmd, cwd=outside, env=env, capture_output=True,
                               text=True)
        result["tamper_detected"] = after.returncode != 0
        if after.returncode == 0:
            result["problems"].append(
                "a flipped byte still verified PASS after extraction")
    except (OSError, ValueError) as exc:
        result["problems"].append("could not complete the rehearsal: %s" % exc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return result


def lifecycle_probe(root="."):
    """Run the whole lifecycle from the command line, as a stranger would.

    The archive answers "can they leave". This answers "could they have stayed
    without us": create a package, name an owner, record an event, attach
    evidence, seal it with their own key, verify it, revoke it, and have the gate
    refuse it afterwards. No account, no ticket, no server of ours, and nothing
    that reads git.

    It is still our hands on the keyboard. That is written into the criterion's
    gap rather than papered over: what this proves is that the commands exist and
    work in sequence from an empty directory, not that an outsider chose to run
    them.
    """
    import shutil
    import zipfile  # noqa: F401  (kept parallel with archive_probe's imports)

    tmp = tempfile.mkdtemp(prefix="uibc-own-")
    env = dict(os.environ,
               PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    pkg = os.path.join(tmp, "agent")
    key = os.path.join(tmp, "seal.key")
    rev = os.path.join(tmp, "revocation.json")
    note = os.path.join(tmp, "note.txt")
    with open(note, "w", encoding="utf-8") as fh:
        fh.write("first note\n")

    result = {
        "no_account": False,
        "sealed_and_verified": False,
        "revocation_honoured": False,
        "package_untouched_by_revocation": False,
        "steps": [],
        "problems": [],
    }

    def cli(*args):
        run = subprocess.run([sys.executable, "-m", "uibc_core.cli"] + list(args),
                             cwd=tmp, env=env, capture_output=True, text=True)
        # Only the verb is recorded. Paths differ between runs (the temporary
        # directory is new each time), and a report that carries them is a report
        # whose own --check says STALE - which is how this was found.
        result["steps"].append({"cmd": args[0], "rc": run.returncode})
        return run

    try:
        setup = [
            ("init", pkg),
            ("keygen", "--out", key, "--ed25519"),
            ("register", "--agent-id", "own-lifecycle", "--owner",
             "ops@example.org", pkg),
            ("event", "--type", "ACTIVATE", pkg),
            ("evidence", "--file", note, "--type", "ACTION", pkg),
            ("submit", pkg, "--key", key),
        ]
        bad = []
        for step in setup:
            run = cli(*step)
            if run.returncode != 0:
                bad.append("%s exited %d: %s"
                           % (step[0], run.returncode,
                              (run.stdout or run.stderr).strip()[:160]))
        result["no_account"] = not bad
        result["problems"].extend(bad)

        verified = cli("verify", pkg)
        result["sealed_and_verified"] = verified.returncode == 0
        if verified.returncode != 0:
            result["problems"].append(
                "the package this operator sealed does not verify (%d)"
                % verified.returncode)

        revoked = cli("revoke", pkg, "--key", key, "--out", rev)
        if revoked.returncode != 0:
            result["problems"].append(
                "revoke exited %d: %s" % (revoked.returncode,
                                          (revoked.stdout or revoked.stderr).strip()[:160]))
        gated = cli("gate", pkg, "--revocation", rev)
        result["revocation_honoured"] = gated.returncode != 0
        if gated.returncode == 0:
            result["problems"].append(
                "the gate still allowed a package whose revocation is right there")
        # The revocation is a separate document: it must not have rewritten the
        # package it describes.
        after = cli("verify", pkg)
        result["package_untouched_by_revocation"] = after.returncode == 0
        if after.returncode != 0:
            result["problems"].append(
                "revoking changed the package's own verification")
    except (OSError, ValueError) as exc:
        result["problems"].append("could not complete the walk: %s" % exc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return result


def acceptance(root=".", bundle=None, subs=None, exits=None, sec=None, rehearsal=None,
               readers=None, exit_archive=None, own_lifecycle=None):
    bundle = bundle or export_bundle(root)
    subs = subs if subs is not None else substitution_matrix(root)
    exits = exits if exits is not None else exit_scenarios(root)
    sec = sec if sec is not None else exit_security(root)
    rehearsal = rehearsal or {}
    readers = readers or {}
    indep = independent_implementations(root)
    exit_archive = exit_archive if exit_archive is not None else archive_probe(root)
    own_lifecycle = (own_lifecycle if own_lifecycle is not None
                     else lifecycle_probe(root))
    leaving_clean = bool(exit_archive.get("deterministic")
                         and exit_archive.get("self_describing")
                         and exit_archive.get("verifies_outside_the_repository")
                         and exit_archive.get("tamper_detected"))

    full = all(v["count"] > 0 for v in bundle["kinds"].values())
    absent = {k: v["absent"] for k, v in bundle["kinds"].items() if v["absent"]}
    verified = not verify_bundle(bundle)

    return {
        "FULL_EXPORT": {
            "question": "the user can export their data in full",
            "state": "MET" if full and verified and not absent else
                     ("PARTIAL" if full else "NOT_MET"),
            "evidence": [f"{bundle['kinds'].__len__()} kinds, "
                         f"{sum(v['count'] for v in bundle['kinds'].values())} files"],
            "gap": (f"declared source missing: {absent}" if absent else
                    "export endpoint is a CLI and a JSON file, not a hosted service"),
        },
        "THIRD_PARTY_PARSE": {
            "question": "a third party can parse the export",
            "state": "PARTIAL" if rehearsal.get("reparsed_without_the_repository") else "NOT_MET",
            # `rehearse_export` returns the key `bundle`; v31 read `bundle_path` and
            # printed "no bundle" as its evidence for two rounds. Fixed here.
            "evidence": [rehearsal.get("bundle_path") or rehearsal.get("bundle")
                         or "no bundle"]
                        + ([f"standalone readers in two languages: {readers['agreement']}"]
                           if readers else []),
            "gap": ("the only parser that has read the bundle is ours, in the same "
                    "session that wrote it; section 7 wants someone unrelated, and "
                    "that has not happened"
                    + ("" if readers.get("agreement") == "AGREE" else
                       "; the standalone readers did not both pass, so even the "
                       "self-check is weaker than the Python one")),
        },
        "TAKEOVER": {
            "question": "an alternative implementation can take over the core",
            "state": "MET" if indep["count"] else "NOT_MET",
            "evidence": indep["organisations"] or ["0 independent organisations"],
            "gap": ("" if indep["count"] else
                    "no second implementation by a second organisation has run the "
                    "conformance suite; a receiving-side import path now exists and is "
                    "rehearsed, which makes a takeover possible to attempt, not done"),
        },
        "HISTORY_VERIFIABLE": {
            "question": "historical evidence still verifies, or is marked unverifiable",
            "state": "MET" if verified else "NOT_MET",
            "evidence": [f"{rehearsal.get('embedded', 0)} entries carried in full, "
                         f"{rehearsal.get('not_embedded', 0)} by reference"],
            "gap": ("every entry keeps first_verified apart from revalidations, so a "
                    "re-check cannot be relabelled as the original run; entries carried "
                    "by reference cannot be re-verified offline"),
        },
        "NO_LOCK_IN": {
            "question": "leaving does not require anyone's permission",
            "state": "MET" if leaving_clean else "PARTIAL",
            "evidence": [
                "formats are JSON and RFC 8785 canonical",
                "no DRM, no licence key",
                f"`uibc archive` writes one zip ({exit_archive.get('files', 0)} "
                f"file(s)) carrying a plain-text README and SHA256SUMS; "
                f"deterministic={exit_archive.get('deterministic')}, "
                f"verifies after extraction from outside the repository="
                f"{exit_archive.get('verifies_outside_the_repository')}, "
                f"one flipped byte caught={exit_archive.get('tamper_detected')}",
            ],
            "gap": ("" if leaving_clean else
                    "the exit archive did not complete: "
                    + "; ".join(exit_archive.get("problems") or ["unknown"]))
                   + ("the archive is a file, not a hosted export, and running the "
                      "verifier still wants Python 3.9+; the numbers inside can be "
                      "checked with sha256sum and nothing else"
                      if leaving_clean else ""),
        },
        "DEPRECATION_PATH": {
            "question": "a retired component has a replacement and a migration route",
            "state": "PARTIAL" if all(v["state"] == "DOCUMENTED" for v in exits.values())
                     else "NOT_MET",
            "evidence": [f"{sum(1 for v in exits.values() if v['state'] == 'DOCUMENTED')}"
                         f"/{len(exits)} scenarios documented"],
            "gap": "no component has actually been retired, so no retirement has been rehearsed",
        },
        "OWN_LIFECYCLE": {
            "question": ("an operator with no account from us can run a whole agent "
                         "lifecycle from the command line"),
            "state": ("MET" if all(own_lifecycle.get(k) for k in
                                   ("no_account", "sealed_and_verified",
                                    "revocation_honoured",
                                    "package_untouched_by_revocation"))
                      else "NOT_MET"),
            "evidence": [
                f"{sum(1 for s in own_lifecycle.get('steps') or [] if s.get('rc') == 0)}"
                f"/{len(own_lifecycle.get('steps') or [])} commands exited 0",
                "init, keygen (ed25519), register, event, evidence, submit, verify, "
                "revoke, gate --revocation - all as `python -m uibc_core.cli` from an "
                "empty directory",
                f"sealed package verifies={own_lifecycle.get('sealed_and_verified')}, "
                f"gate refuses the revocation it was handed="
                f"{own_lifecycle.get('revocation_honoured')}, "
                f"revoking left the package's own verification intact="
                f"{own_lifecycle.get('package_untouched_by_revocation')}",
            ],
            "gap": ("the run is ours: same operator, same machine, one session. Section "
                    "7 asks whether a stranger could stay without asking us, and only a "
                    "stranger can answer it; what is proved here is that no account, "
                    "ticket or hosted service stands between the commands"
                    + ("" if not own_lifecycle.get("problems") else
                       "; failures: " + "; ".join(own_lifecycle["problems"]))),
        },
    }


def verdict(acc, bundle, subs):
    """Four states and a list. No score: section 8 of order 21 and section 7 here
    both ask for problems to stay visible, and one number is how they stop being."""
    states = {k: v["state"] for k, v in acc.items()}
    blocked = sum(1 for c in subs.values() if c["state"] != "MET")
    if any(s == "NOT_MET" for s in states.values()):
        state = "NOT_MET"
    elif any(s == "PARTIAL" for s in states.values()):
        state = "PARTIAL"
    else:
        state = "MET"
    return {
        "state": state,
        "criteria": states,
        "components_not_substitutable": blocked,
        "note": ("No aggregate score. Section 7 lists six proofs and this reports six "
                 "answers plus one the section implies (OWN_LIFECYCLE: staying needs "
                 "no permission either); a percentage would let the NOT_MET ones "
                 "disappear."),
        "absent_sources": {k: v["absent"] for k, v in bundle["kinds"].items() if v["absent"]},
    }


def verify_seal_only(bundle):
    """Cheap path used by tests: only the history seals, no digest recomputation."""
    out = []
    for kind, section in (bundle.get("kinds") or {}).items():
        for i, ent in enumerate(section.get("entries") or []):
            if hash_obj({k: ent[k] for k in SEAL_FIELDS}) != ent.get("seal_sha"):
                out.append(f"{kind}[{i}] {ent.get('path')}")
    return out


# ---------------------------------------------------------------------------
# The receiving side. Order 22 section 7 asks whether someone else can take over;
# an export nobody can import answers that with "no". So: take a bundle written
# somewhere else, check it, and plan the restore without performing it.

def hygiene(bundle):
    """What must never travel in an export, following the one place that spells it
    out: the Italian wallet's migration-object rules (no private keys, no device-bound
    attestation, no wallet-instance or key attestation) and the general point behind
    them -- an export is a copy a stranger may hold.

    This scans rather than trusts. A bundle is generated by us today, but the reader
    that matters is the one that runs on someone else's bundle."""
    markers = {
        "private key block": ("-----BEGIN PRIVATE KEY", "-----BEGIN RSA PRIVATE KEY",
                              "-----BEGIN EC PRIVATE KEY", "-----BEGIN OPENSSH PRIVATE KEY"),
        "seed phrase field": ('"mnemonic"', '"seed_phrase"', '"recovery_phrase"'),
    }
    findings, scanned = [], 0
    for kind, section in (bundle.get("kinds") or {}).items():
        for ent in section.get("entries") or []:
            if not ent.get("embedded"):
                continue
            text = ent.get("content") or ""
            scanned += 1
            for label, needles in markers.items():
                for needle in needles:
                    if needle in text:
                        findings.append(f"{kind} {ent.get('path')}: {label}")
    return {
        "entries_scanned": scanned,
        "findings": findings,
        "state": "CLEAN" if not findings else "SUSPECT",
        "rule": ("no private key material, no seed phrase, no device-bound attestation "
                 "copy -- a bundle is a copy a stranger may hold"),
    }


def import_bundle(bundle, target_root=".", apply=False):
    """Plan (or, with apply=True, perform) a restore from a bundle.

    Three rules, all of them aimed at not losing the newer copy:

    * a file the bundle carries and the target does not -> create;
    * a file both have with the same digest -> identical, nothing to do;
    * a file both have with different digests -> conflict, and the bundle loses.
      Restoring an older bundle over newer work is how a takeover silently reverts
      a tree, so this refuses instead of choosing a side.

    Entries carried only by reference are listed as `unavailable`: a restore that
    quietly skips them reports success while the tree comes back incomplete.
    """
    errors = verify_bundle(bundle)
    plan, counts = [], {"create": 0, "identical": 0, "conflict": 0, "unavailable": 0}
    for kind, section in (bundle.get("kinds") or {}).items():
        for ent in section.get("entries") or []:
            rel = ent.get("path")
            if not ent.get("embedded"):
                plan.append({"kind": kind, "path": rel, "action": "unavailable"})
                counts["unavailable"] += 1
                continue
            data = ent.get("content", "").encode("utf-8")
            dest = os.path.join(target_root, rel)
            if not os.path.exists(dest):
                action = "create"
            else:
                with open(dest, "rb") as fh:
                    action = "identical" if _sha(fh.read()) == _sha(data) else "conflict"
            plan.append({"kind": kind, "path": rel, "action": action,
                         "sha256": ent.get("sha256")})
            counts[action] += 1
            if action == "create" and apply:
                os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
                with open(dest, "wb") as fh:
                    fh.write(data)
    return {
        "ok": not errors and counts["conflict"] == 0,
        "applied": bool(apply),
        "errors": errors,
        "counts": counts,
        "plan": plan,
        "note": ("conflicts are not resolved: a bundle may not overwrite a newer "
                 "tree, and silently skipping references would report a complete "
                 "restore of an incomplete one"),
    }


def independent_readers(bundle_path, root=".", timeout=120):
    """Run the two stdlib readers in this repository against a bundle and report
    whether they agree with each other.

    This is still **us** running them: two languages, one operator. It raises the
    floor on "third parties can parse it" -- the format no longer depends on our
    package being installed -- and it does not touch "an unrelated party read it",
    which stays NOT_MET until someone outside this repository does."""
    import shutil
    import subprocess
    import sys

    out = {"bundle": os.path.basename(bundle_path), "readers": {}, "agreement": "UNKNOWN"}
    commands = (
        ("python", [sys.executable, os.path.join(root, "tools", "read_bundle.py"),
                    bundle_path, "--json"]),
        ("node", [shutil.which("node") or "node",
                  os.path.join(root, "tools", "verify_bundle.mjs"), bundle_path, "--json"]),
    )
    for name, cmd in commands:
        if name == "node" and not shutil.which("node"):
            out["readers"][name] = {"ran": False, "ok": None,
                                    "detail": "node not installed on this machine"}
            continue
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            out["readers"][name] = {"ran": False, "ok": None, "detail": str(exc)[:200]}
            continue
        try:
            verdict_json = json.loads(proc.stdout[proc.stdout.index("{"):])
        except (ValueError, IndexError):
            out["readers"][name] = {"ran": True, "ok": False,
                                    "detail": (proc.stderr or proc.stdout)[:200]}
            continue
        out["readers"][name] = {"ran": True, "ok": bool(verdict_json.get("ok")),
                                "notes": verdict_json.get("notes", []),
                                "problems": verdict_json.get("problems", [])}
    ran = [r for r in out["readers"].values() if r["ran"]]
    if len(ran) < 2:
        out["agreement"] = "UNKNOWN"
    elif all(r["ok"] for r in ran):
        out["agreement"] = "AGREE"
    else:
        out["agreement"] = "DISAGREE"
    out["operator"] = "same operator (UIBC); two languages, not two organisations"
    return out


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")