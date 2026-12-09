"""Software supply chain evidence (order 18, v26).

The order's own sentence sets the bar: *a green CI run is not a claim that the
supply chain is trustworthy*. So this module judges records, and the records are
only accepted when they point at something that exists -- a lock entry with a
hash, a build environment that names its toolchain, a release that links its
commit and its artefact digest, an attack simulation that was executed against a
fixture rather than described.

Three decisions worth stating, because the alternative in each case is a
green light that means nothing:

1. **An unpinned dependency is a finding, not a footnote.** A version floor
   without a hash is recorded as MEDIUM risk and must carry a written
   disposition (replace it, or accept it and say why). Silence is a gap.
2. **A reproducible-build attempt that differs is a result.** ``DIFFERS`` is
   allowed and must carry a differences report; ``REPRODUCED`` needs two
   independent digests that match. ``UNATTEMPTED`` is allowed but is counted,
   never rendered as success.
3. **Acceptance criteria may be NOT_MET.** The gate passes on a well-formed,
   honestly filled record; it does not require the project to pretend. What it
   forbids is marking something DONE without an evidence path that exists.

Separation of duties is checked as a graph: if component A produces the
evidence that component B verifies, and B produces what A verifies, the pair is
circular proof and is refused.
"""
from __future__ import annotations

import json
import os
import re

__all__ = [
    "SupplyError", "RISK", "REPRO_STATES", "ATTACKS", "COMPONENT_FIELDS",
    "CRITERIA", "dependency_gaps", "build_gaps", "release_gaps",
    "component_gaps", "attack_gaps", "separation_gaps", "acceptance_gaps",
    "summarise",
]

RISK = ("LOW", "MEDIUM", "HIGH")
REPRO_STATES = ("REPRODUCED", "DIFFERS", "UNATTEMPTED")

ATTACKS = (
    "malicious-dependency-injection",
    "dependency-version-hijack",
    "build-environment-contamination",
    "release-artifact-substitution",
    "signature-forgery",
    "repository-permission-abuse",
    "ci-workflow-injection",
    "third-party-adapter-malice",
)

COMPONENT_FIELDS = (
    "origin", "license", "permissions", "malice_scan",
    "compat_test", "independent_verification", "revocation_path",
)

CRITERIA = (
    "dependency-inventory-complete",
    "high-risk-dependencies-disposed",
    "build-environment-traceable",
    "release-artifacts-verifiable",
    "key-versions-have-provenance",
    "independent-reproduction-recorded",
    "attack-tests-have-real-results",
    "external-verifier-can-recheck",
)

_STATUS = ("DONE", "NOT_MET", "UNKNOWN")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class SupplyError(ValueError):
    """A record that cannot be judged at all."""


def _exists(root: str, rel: object) -> bool:
    return isinstance(rel, str) and rel != "" and os.path.exists(
        os.path.join(root, rel))


def dependency_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        return [{"code": "DEPENDENCIES_MISSING", "detail": "no dependencies array"}]
    seen = set()
    for index, dep in enumerate(data["dependencies"]):
        if not isinstance(dep, dict):
            gaps.append({"code": "DEPENDENCY_NOT_AN_OBJECT", "detail": str(index)})
            continue
        name = dep.get("name")
        if not isinstance(name, str) or not name:
            gaps.append({"code": "DEPENDENCY_UNNAMED", "detail": str(index)})
            continue
        if name in seen:
            gaps.append({"code": "DUPLICATE_DEPENDENCY", "detail": name})
        seen.add(name)
        for field in ("version", "source", "license", "scope"):
            if not dep.get(field):
                gaps.append({"code": "DEPENDENCY_FIELD_EMPTY",
                             "detail": "%s.%s" % (name, field)})
        risk = dep.get("risk")
        if risk not in RISK:
            gaps.append({"code": "DEPENDENCY_RISK_UNKNOWN",
                         "detail": "%s -> %r" % (name, risk)})
        digest = dep.get("sha256")
        if digest is not None and not (isinstance(digest, str)
                                       and _SHA256.match(digest)):
            gaps.append({"code": "DEPENDENCY_HASH_MALFORMED",
                         "detail": name})
        if risk in ("MEDIUM", "HIGH") and not digest:
            if not dep.get("disposition"):
                gaps.append({"code": "UNPINNED_DEPENDENCY_WITHOUT_DISPOSITION",
                             "detail": name})
        if risk == "HIGH":
            disposition = dep.get("disposition") or {}
            if not isinstance(disposition, dict) or \
                    disposition.get("action") not in ("REPLACED", "ACCEPTED", "ISOLATED"):
                gaps.append({"code": "HIGH_RISK_DEPENDENCY_UNDISPOSED",
                             "detail": name})
            elif disposition.get("action") == "ACCEPTED" and \
                    not disposition.get("reason"):
                gaps.append({"code": "HIGH_RISK_ACCEPTED_WITHOUT_REASON",
                             "detail": name})
    return gaps


def build_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict):
        return [{"code": "BUILD_MISSING", "detail": "no build object"}]
    build = data if "environment" in data else data.get("build")
    if not isinstance(build, dict):
        return [{"code": "BUILD_MISSING", "detail": "no build object"}]
    environment = build.get("environment") or {}
    for field in ("python", "platform", "backend", "backend_version"):
        if not environment.get(field):
            gaps.append({"code": "BUILD_ENV_INCOMPLETE", "detail": field})
    if not build.get("workflow"):
        gaps.append({"code": "BUILD_WORKFLOW_UNKNOWN", "detail": "no workflow"})
    if not _exists(root, build.get("sbom")):
        gaps.append({"code": "SBOM_MISSING", "detail": str(build.get("sbom"))})
    if not _exists(root, build.get("log")):
        gaps.append({"code": "BUILD_LOG_MISSING", "detail": str(build.get("log"))})
    digest = build.get("artifact_sha256")
    if not (isinstance(digest, str) and _SHA256.match(digest)):
        gaps.append({"code": "ARTIFACT_DIGEST_MALFORMED", "detail": str(digest)})
    repro = build.get("reproducibility") or {}
    state = repro.get("state")
    if state not in REPRO_STATES:
        gaps.append({"code": "REPRODUCIBILITY_UNKNOWN", "detail": str(state)})
    elif state == "DIFFERS":
        if not _exists(root, repro.get("report")):
            gaps.append({"code": "DIFFERENCE_WITHOUT_REPORT",
                         "detail": str(repro.get("report"))})
        if not repro.get("cause"):
            gaps.append({"code": "DIFFERENCE_WITHOUT_CAUSE", "detail": "no cause"})
    elif state == "REPRODUCED":
        digests = repro.get("digests")
        if not isinstance(digests, list) or len(digests) < 2:
            gaps.append({"code": "REPRODUCED_WITH_ONE_DIGEST", "detail": "needs two"})
        elif len(set(digests)) != 1:
            gaps.append({"code": "REPRODUCED_WITH_MISMATCHING_DIGESTS",
                         "detail": str(digests)})
    return gaps


def release_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("releases"), list):
        return [{"code": "RELEASES_MISSING", "detail": "no releases array"}]
    for index, rel in enumerate(data["releases"]):
        if not isinstance(rel, dict):
            gaps.append({"code": "RELEASE_NOT_AN_OBJECT", "detail": str(index)})
            continue
        tag = rel.get("tag") or "#%d" % index
        required = ("commit", "tests", "dependencies", "build", "artifact",
                    "provenance", "changelog", "security_review")
        for field in required:
            if not rel.get(field):
                gaps.append({"code": "RELEASE_LINK_MISSING",
                             "detail": "%s.%s" % (tag, field)})
        artifact = rel.get("artifact") or {}
        if artifact and not (isinstance(artifact.get("sha256"), str)
                             and _SHA256.match(artifact["sha256"])):
            gaps.append({"code": "RELEASE_ARTIFACT_HASH_MALFORMED", "detail": tag})
        provenance = rel.get("provenance") or {}
        if provenance:
            status = provenance.get("status")
            if status not in ("SIGNED", "ABSENT"):
                gaps.append({"code": "RELEASE_PROVENANCE_UNKNOWN",
                             "detail": "%s -> %r" % (tag, status)})
            elif status == "SIGNED" and not provenance.get("receipt"):
                gaps.append({"code": "PROVENANCE_SIGNED_WITHOUT_RECEIPT",
                             "detail": tag})
            elif status == "ABSENT" and not provenance.get("note"):
                gaps.append({"code": "PROVENANCE_ABSENT_WITHOUT_A_STATEMENT",
                             "detail": tag})
    return gaps


def component_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("components"), list):
        return [{"code": "COMPONENTS_MISSING", "detail": "no components array"}]
    names = set()
    for index, comp in enumerate(data["components"]):
        if not isinstance(comp, dict):
            gaps.append({"code": "COMPONENT_NOT_AN_OBJECT", "detail": str(index)})
            continue
        name = comp.get("name")
        if not isinstance(name, str) or not name:
            gaps.append({"code": "COMPONENT_UNNAMED", "detail": str(index)})
            continue
        if name in names:
            gaps.append({"code": "DUPLICATE_COMPONENT", "detail": name})
        names.add(name)
        for field in COMPONENT_FIELDS:
            if not comp.get(field):
                gaps.append({"code": "COMPONENT_FIELD_EMPTY",
                             "detail": "%s.%s" % (name, field)})
        scan = comp.get("malice_scan") or {}
        if isinstance(scan, dict) and scan.get("status") == "CLEAN" and \
                not scan.get("tool"):
            gaps.append({"code": "CLEAN_SCAN_WITHOUT_TOOL", "detail": name})
    return gaps


def attack_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("attacks"), list):
        return [{"code": "ATTACKS_MISSING", "detail": "no attacks array"}]
    seen = set()
    for index, row in enumerate(data["attacks"]):
        if not isinstance(row, dict):
            gaps.append({"code": "ATTACK_NOT_AN_OBJECT", "detail": str(index)})
            continue
        name = row.get("attack")
        if name not in ATTACKS:
            gaps.append({"code": "ATTACK_UNKNOWN", "detail": str(name)})
            continue
        if name in seen:
            gaps.append({"code": "DUPLICATE_ATTACK", "detail": name})
        seen.add(name)
        result = row.get("result")
        if result not in ("PASS", "FAIL", "UNKNOWN"):
            gaps.append({"code": "ATTACK_RESULT_UNKNOWN",
                         "detail": "%s -> %r" % (name, result)})
            continue
        if not row.get("detail"):
            gaps.append({"code": "ATTACK_WITHOUT_DETAIL", "detail": name})
        if result == "PASS":
            # A detection claim needs both directions: the attack was caught and
            # the benign control was not.
            if row.get("attack_fixture") is not True:
                gaps.append({"code": "ATTACK_PASS_WITHOUT_FIXTURE", "detail": name})
            if row.get("benign_control") is not True:
                gaps.append({"code": "ATTACK_PASS_WITHOUT_CONTROL", "detail": name})
    for name in ATTACKS:
        if name not in seen:
            gaps.append({"code": "ATTACK_NOT_RUN", "detail": name})
    return gaps


def separation_gaps(data: object) -> list[dict]:
    """No component may verify evidence that it produced, directly or by cycle."""
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("components"), list):
        return [{"code": "SEPARATION_MISSING", "detail": "no components array"}]
    edges: dict[str, set[str]] = {}
    for comp in data["components"]:
        if not isinstance(comp, dict) or not comp.get("name"):
            continue
        edges[comp["name"]] = set(comp.get("verifies") or [])
    for producer, verified in edges.items():
        if producer in verified:
            gaps.append({"code": "COMPONENT_VERIFIES_ITSELF", "detail": producer})
    # depth-first cycle detection
    state: dict[str, int] = {}

    def walk(node: str, path: list[str]) -> None:
        state[node] = 1
        path = path + [node]
        for nxt in sorted(edges.get(node, ())):
            if nxt not in edges:
                continue
            if state.get(nxt) == 1:
                cycle = " -> ".join(path[path.index(nxt):] + [nxt])
                gaps.append({"code": "CIRCULAR_PROOF", "detail": cycle})
            elif state.get(nxt, 0) == 0:
                walk(nxt, path)
        state[node] = 2

    for node in sorted(edges):
        if state.get(node, 0) == 0:
            walk(node, [])
    return gaps


def acceptance_gaps(data: object, root: str) -> list[dict]:
    gaps: list[dict] = []
    if not isinstance(data, dict) or not isinstance(data.get("criteria"), list):
        return [{"code": "ACCEPTANCE_MISSING", "detail": "no criteria array"}]
    seen = set()
    for row in data["criteria"]:
        if not isinstance(row, dict):
            gaps.append({"code": "CRITERION_NOT_AN_OBJECT", "detail": repr(row)})
            continue
        name = row.get("criterion")
        if name not in CRITERIA:
            gaps.append({"code": "CRITERION_UNKNOWN", "detail": str(name)})
            continue
        if name in seen:
            gaps.append({"code": "DUPLICATE_CRITERION", "detail": name})
        seen.add(name)
        status = row.get("status")
        if status not in _STATUS:
            gaps.append({"code": "CRITERION_STATUS_UNKNOWN",
                         "detail": "%s -> %r" % (name, status)})
            continue
        if status == "DONE" and not _exists(root, row.get("evidence")):
            gaps.append({"code": "DONE_WITHOUT_EVIDENCE",
                         "detail": "%s -> %r" % (name, row.get("evidence"))})
        if status in ("NOT_MET", "UNKNOWN") and not row.get("note"):
            gaps.append({"code": "UNMET_WITHOUT_A_NOTE", "detail": name})
    for name in CRITERIA:
        if name not in seen:
            gaps.append({"code": "CRITERION_ABSENT", "detail": name})
    return gaps


def cross_check_gaps(data: dict) -> list[dict]:
    """The release record and the build record must name the same artefact."""
    gaps: list[dict] = []
    build = (data.get("build") or {}).get("artifact_sha256")
    for rel in (data.get("releases") or {}).get("releases") or []:
        digest = (rel.get("artifact") or {}).get("sha256")
        if build and digest and digest != build:
            gaps.append({"code": "RELEASE_ARTIFACT_DIFFERS_FROM_BUILD",
                         "detail": "%s: release %s vs build %s"
                                   % (rel.get("tag"), digest[:12], build[:12])})
    return gaps


def summarise(data: dict) -> dict:
    root = data.get("root") or "."
    gaps = (dependency_gaps(data.get("dependencies"), root)
            + build_gaps(data.get("build"), root)
            + release_gaps(data.get("releases"), root)
            + component_gaps(data.get("components"), root)
            + attack_gaps(data.get("attacks"), root)
            + separation_gaps(data.get("components"))
            + acceptance_gaps(data.get("acceptance"), root)
            + cross_check_gaps(data))
    attacks = (data.get("attacks") or {}).get("attacks") or []
    criteria = (data.get("acceptance") or {}).get("criteria") or []
    counts: dict[str, int] = {}
    for name in CRITERIA:
        row = next((r for r in criteria if r.get("criterion") == name), None)
        counts[(row or {}).get("status", "MISSING")] = \
            counts.get((row or {}).get("status", "MISSING"), 0) + 1
    return {
        "gaps": gaps,
        "ok": not gaps,
        "attacks": {
            "total": len(attacks),
            "pass": sum(1 for a in attacks if a.get("result") == "PASS"),
            "fail": sum(1 for a in attacks if a.get("result") == "FAIL"),
            "unknown": sum(1 for a in attacks if a.get("result") == "UNKNOWN"),
        },
        "acceptance": counts,
        "reproducibility": ((data.get("build") or {}).get("reproducibility") or {}
                            ).get("state"),
    }


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)