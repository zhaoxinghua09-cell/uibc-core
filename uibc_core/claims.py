"""Claims, grades and falsifiers.

A technical claim that cannot be falsified is not a result, so every claim here
carries the six answers that make it falsifiable, and a grade that is computed
from the evidence actually present rather than declared.

Grading follows the order's C0-C5 ladder and is per claim, never per project:

  C0  an idea, nothing else
  C1  a design or a document exists
  C2  the maintainers tested it themselves
  C3  somebody outside the project reproduced it
  C4  a second implementation agrees on the same vectors
  C5  several organisations ran it over time

The gate's job is to refuse a grade that the evidence does not carry. A claim
written as C4 with one implementation and no outside reviewer is the failure
mode this module exists to catch.
"""

from __future__ import annotations

import os
from datetime import date

GRADES = ("C0", "C1", "C2", "C3", "C4", "C5")

STATES = (
    "VERIFIED",
    "PARTIALLY_VERIFIED",
    "SELF_TESTED",
    "NOT_VERIFIED",
    "DISPUTED",
    "REJECTED",
    "DEPRECATED",
)

CLAIM_FIELDS = (
    "id",
    "text",
    "scope",
    "preconditions",
    "basis",
    "test_method",
    "falsifier",
    "evidence",
    "reviewers",
    "last_verified",
)

FALSIFIER_KEYS = (
    "breaks_when",
    "counterexample",
    "reproduce",
    "blame_rule",
    "revision",
    "reverify",
)

COUNTEREXAMPLE_KINDS = (
    "counterexample",
    "boundary",
    "test_gap",
    "implementation_difference",
    "evidence_defect",
    "spec_ambiguity",
    "unsupported_security_claim",
)

COUNTEREXAMPLE_STEPS = ("registered", "reproduced", "analyzed", "disposed")

COUNTEREXAMPLE_DISPOSITIONS = ("accepted", "rejected", "spec_fixed", "impl_fixed", "open")

REPRO_RESULTS = ("success", "failure", "unreproducible")


def _rank(grade: str) -> int:
    return GRADES.index(grade) if grade in GRADES else -1


def _exists(root: str, path: str) -> bool:
    return os.path.exists(os.path.join(root, path))


def ceiling(claim: dict, root: str = ".") -> str:
    """The highest grade this claim's evidence actually supports."""
    evidence = claim.get("evidence") or {}
    docs = evidence.get("docs") or []
    tests = evidence.get("tests") or []
    external = evidence.get("external_reproductions") or []
    impls = evidence.get("implementations") or []
    orgs = evidence.get("organisations") or []

    level = 0
    if docs and all(_exists(root, doc) for doc in docs):
        level = 1
    if level >= 1 and tests and all(_exists(root, test) for test in tests):
        level = 2
    if level >= 2 and external and all(item.get("receipt") and _exists(root, item["receipt"]) for item in external):
        if all(item.get("independent") is True for item in external):
            level = 3
    if level >= 3 and len(set(impls)) >= 2:
        level = 4
    if level >= 4 and len(set(orgs)) >= 2 and (evidence.get("months_observed") or 0) >= 12:
        level = 5
    return GRADES[level]


def claim_gaps(claim: dict, root: str = ".") -> list[str]:
    """Everything the order requires a claim to carry, missing or inconsistent."""
    gaps: list[str] = []
    cid = claim.get("id", "<no id>")

    for field in CLAIM_FIELDS:
        if not claim.get(field):
            gaps.append(f"{cid}: missing {field}")

    if claim.get("status") not in STATES:
        gaps.append(f"{cid}: status {claim.get('status')!r} is not one of the seven")
    if claim.get("grade") not in GRADES:
        gaps.append(f"{cid}: grade {claim.get('grade')!r} is not C0-C5")

    falsifier = claim.get("falsifier") or {}
    for key in FALSIFIER_KEYS:
        if not falsifier.get(key):
            gaps.append(f"{cid}: falsifier missing {key}")

    declared = claim.get("grade")
    supported = ceiling(claim, root)
    if declared in GRADES and _rank(declared) > _rank(supported):
        gaps.append(f"{cid}: claims {declared} but the evidence supports only {supported}")

    if claim.get("status") == "VERIFIED" and _rank(supported) < 2:
        gaps.append(f"{cid}: marked VERIFIED with no test evidence at all")

    return gaps


def history_gaps(claim: dict) -> list[str]:
    """A status may change, but every change leaves a dated line behind."""
    gaps: list[str] = []
    cid = claim.get("id", "<no id>")
    history = claim.get("history") or []
    if not history:
        return [f"{cid}: no history at all"]

    previous = None
    for row in history:
        if not row.get("date") or not row.get("reason") or not row.get("status"):
            gaps.append(f"{cid}: history row without date, reason or status")
        if row.get("status") not in STATES:
            gaps.append(f"{cid}: history row has unknown status {row.get('status')!r}")
        previous = row.get("status")
    if previous and previous != claim.get("status"):
        gaps.append(f"{cid}: current status {claim.get('status')!r} is not the last history row {previous!r}")
    return gaps


def counterexample_gaps(items: list[dict], claim_ids: set[str]) -> list[str]:
    """Every challenge is registered, reproduced, analysed and disposed of."""
    gaps: list[str] = []
    for item in items:
        xid = item.get("id", "<no id>")
        if item.get("kind") not in COUNTEREXAMPLE_KINDS:
            gaps.append(f"{xid}: kind {item.get('kind')!r} is not one of the seven")
        if not item.get("claim"):
            gaps.append(f"{xid}: names no claim")
        elif item["claim"] not in claim_ids:
            gaps.append(f"{xid}: names unknown claim {item['claim']!r}")
        if not item.get("submitted_by"):
            gaps.append(f"{xid}: no submitter")
        for step in COUNTEREXAMPLE_STEPS:
            if not item.get(step):
                gaps.append(f"{xid}: step {step} not answered")
        if item.get("disposed"):
            if item.get("disposition") not in COUNTEREXAMPLE_DISPOSITIONS:
                gaps.append(f"{xid}: disposed without a valid disposition")
            if not item.get("analysis"):
                gaps.append(f"{xid}: disposed without an analysis")
    return gaps


def reproduction_gaps(items: list[dict], claim_ids: set[str]) -> list[str]:
    """Reproduction attempts name their platform, language, verifier, org and env."""
    gaps: list[str] = []
    for item in items:
        rid = item.get("id", "<no id>")
        if item.get("claim") not in claim_ids:
            gaps.append(f"{rid}: names unknown claim {item.get('claim')!r}")
        for key in ("os", "language", "verifier", "organisation", "environment"):
            if not item.get(key):
                gaps.append(f"{rid}: missing {key}")
        if item.get("result") not in REPRO_RESULTS:
            gaps.append(f"{rid}: result {item.get('result')!r} is not success/failure/unreproducible")
        if not item.get("date"):
            gaps.append(f"{rid}: no date")
    return gaps


def grade_counts(claims: list[dict]) -> dict[str, int]:
    counts = {grade: 0 for grade in GRADES}
    for claim in claims:
        grade = claim.get("grade")
        if grade in counts:
            counts[grade] += 1
    return counts


def state_counts(claims: list[dict]) -> dict[str, int]:
    counts = {state: 0 for state in STATES}
    for claim in claims:
        state = claim.get("status")
        if state in counts:
            counts[state] += 1
    return counts


def overturned(claims: list[dict]) -> list[dict]:
    return [c for c in claims if c.get("status") == "REJECTED"]


def stale(claims: list[dict], today: date, days: int = 180) -> list[str]:
    """A claim nobody has looked at in half a year is not evidence of anything."""
    out = []
    for claim in claims:
        raw = claim.get("last_verified")
        if not raw:
            continue
        try:
            when = date.fromisoformat(raw)
        except ValueError:
            out.append(f"{claim.get('id')}: last_verified {raw!r} is not a date")
            continue
        if (today - when).days > days:
            out.append(f"{claim.get('id')}: last verified {(today - when).days} days ago")
    return out