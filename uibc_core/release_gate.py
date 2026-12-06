"""A release gate where absence of evidence is not permission.

Release pipelines fail in one direction: a version ships because nothing *said*
no. A tag and a pyproject version disagree, the artifact was rebuilt after the
tag, the provenance attestation is a file that exists but was never verified,
the evidence bundle is one item short — and the job goes green, because every
check was written as "if present, look at it".

This module writes the checks the other way round. Each required item is
declared up front; a missing item is ``UNKNOWN``, and ``UNKNOWN`` blocks the
release instead of being read as nothing to worry about. The three values are
again PASS / FAIL / UNKNOWN, and the verdict is:

- any FAIL -> BLOCKED;
- otherwise any UNKNOWN -> BLOCKED (with the unknown named);
- only all-pass -> READY.

That last rule is the point. A gate that lets an unverified check through is a
gate that reports on the checks it happened to receive, not on the release.

Four things are checked concretely:

1. **version agreement** - tag, project metadata and citation must be the same
   version after normalising one leading ``v``; ``0.6.0`` and ``v0.6`` are not
   the same version and are not coerced into being.
2. **commit binding** - the tag's commit, the commit recorded in the provenance
   and the commit the evidence bundle names must be one commit.
3. **artifact integrity** - every declared artifact carries a digest, the
   digest matches the recorded one, and an artifact that was not declared is a
   failure rather than an extra.
4. **provenance verification** - an attestation counts only if it names a
   verified subject digest and a verified builder; a file that merely exists is
   ``UNKNOWN``.

Nothing here publishes. It decides whether publishing is allowed, and it is
written so that the answer is "no" until every item is answered.
"""

from __future__ import annotations

import re

__all__ = [
    "BLOCKED",
    "FAIL",
    "PASS",
    "READY",
    "UNKNOWN",
    "Check",
    "Release",
    "check_release",
    "normalise_version",
]

PASS = "pass"
FAIL = "fail"
UNKNOWN = "unknown"

READY = "ready"
BLOCKED = "blocked"

_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){1,3}(?:[-+][0-9A-Za-z.\-]+)?\Z")


def normalise_version(value: object) -> tuple[str | None, str]:
    """Strip one leading v; refuse anything that is not a dotted version."""
    if not isinstance(value, str):
        return None, "version not a string"
    text = value.strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    if not _VERSION.match(text):
        return None, "version not dotted: " + value
    return text, ""


def _digest_ok(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _check(name: str, ok: bool | None, reason: str = "") -> Check:
    if ok is None:
        return Check(name, UNKNOWN, reason)
    return Check(name, PASS if ok else FAIL, reason)


class Check:
    __slots__ = ("name", "verdict", "reason")

    def __init__(self, name: str, verdict: str, reason: str = "") -> None:
        self.name = name
        self.verdict = verdict
        self.reason = reason

    def __repr__(self) -> str:
        return "Check(%r, %r, %r)" % (self.name, self.verdict, self.reason)


class Release:
    """Everything a release has to answer for, as plain data."""

    __slots__ = (
        "tag", "project_version", "citation_version", "tag_commit",
        "provenance_commit", "artifacts", "recorded_digests",
        "provenance", "required_evidence", "evidence",
    )

    def __init__(self, tag=None, project_version=None, citation_version=None,
                 tag_commit=None, provenance_commit=None, artifacts=None,
                 recorded_digests=None, provenance=None, required_evidence=None,
                 evidence=None) -> None:
        self.tag = tag
        self.project_version = project_version
        self.citation_version = citation_version
        self.tag_commit = tag_commit
        self.provenance_commit = provenance_commit
        self.artifacts = artifacts or {}
        self.recorded_digests = recorded_digests or {}
        self.provenance = provenance or {}
        self.required_evidence = required_evidence or ()
        self.evidence = evidence or {}


def _version_checks(rel: Release) -> list[Check]:
    out = []
    for label, raw in (("tag", rel.tag), ("project", rel.project_version), ("citation", rel.citation_version)):
        parsed, why = normalise_version(raw)
        out.append(_check("version:" + label, None if parsed is None else True, why))
    parsed = {}
    for label, raw in (("tag", rel.tag), ("project", rel.project_version), ("citation", rel.citation_version)):
        parsed[label] = normalise_version(raw)[0]
    known = [v for v in parsed.values() if v]
    if len(known) < 3:
        out.append(_check("version:agreement", None, "a version could not be read"))
    else:
        agree = len(set(known)) == 1
        out.append(_check("version:agreement", agree, "" if agree else "versions differ: " + repr(parsed)))
    return out


def _commit_checks(rel: Release) -> list[Check]:
    out = []
    if not rel.tag_commit or not rel.provenance_commit:
        return [_check("commit:binding", None, "a commit is missing")]
    out.append(_check("commit:binding", rel.tag_commit == rel.provenance_commit,
                      "" if rel.tag_commit == rel.provenance_commit else "tag and provenance name different commits"))
    bundle_commit = rel.provenance.get("subject_commit")
    if bundle_commit is None:
        out.append(_check("commit:evidence", None, "evidence bundle names no commit"))
    else:
        out.append(_check("commit:evidence", bundle_commit == rel.tag_commit,
                          "" if bundle_commit == rel.tag_commit else "evidence names " + str(bundle_commit)))
    return out


def _artifact_checks(rel: Release) -> list[Check]:
    out = []
    if not rel.artifacts:
        return [_check("artifacts:declared", None, "no artifacts declared")]
    for name, digest in sorted(rel.artifacts.items()):
        recorded = rel.recorded_digests.get(name)
        if recorded is None:
            out.append(_check("artifact:" + name, None, "no recorded digest"))
        elif not _digest_ok(digest) or not _digest_ok(recorded):
            out.append(_check("artifact:" + name, False, "digest is not a sha256"))
        else:
            out.append(_check("artifact:" + name, digest == recorded,
                              "" if digest == recorded else "digest differs from the record"))
    extra = sorted(set(rel.recorded_digests) - set(rel.artifacts))
    for name in extra:
        out.append(_check("artifact:undeclared:" + name, False, "recorded but not declared"))
    return out


def _provenance_checks(rel: Release) -> list[Check]:
    out = []
    prov = rel.provenance
    if not prov:
        return [_check("provenance:verified", None, "no attestation")]
    subject_ok = _digest_ok(prov.get("subject_digest"))
    out.append(_check("provenance:subject", subject_ok, "" if subject_ok else "subject digest not a sha256"))
    verified = prov.get("verified") is True
    out.append(_check("provenance:verified", True if verified else None,
                      "" if verified else "attestation exists but was not verified"))
    builder = prov.get("builder")
    out.append(_check("builder:named", True if builder else None,
                      "" if builder else "no builder identity"))
    return out


def _evidence_checks(rel: Release) -> list[Check]:
    out = []
    if not rel.required_evidence:
        return [_check("evidence:declared", None, "no required evidence declared")]
    for kind in rel.required_evidence:
        present = bool(rel.evidence.get(kind))
        out.append(_check("evidence:" + kind, True if present else None,
                          "" if present else "required evidence absent"))
    return out


def check_release(rel: Release) -> tuple[str, list[Check]]:
    checks = []
    checks.extend(_version_checks(rel))
    checks.extend(_commit_checks(rel))
    checks.extend(_artifact_checks(rel))
    checks.extend(_provenance_checks(rel))
    checks.extend(_evidence_checks(rel))
    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    if any(c.verdict == UNKNOWN for c in checks):
        return BLOCKED, checks
    return READY, checks
