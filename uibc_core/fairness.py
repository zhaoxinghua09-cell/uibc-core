"""Fair evaluation, anti-manipulation and conflicts, as checks that can fail.

The fifteenth order asks for six things a leaderboard could quietly cheat on:
undisclosed rule changes, mixed test versions in one ranking, the same evidence
submitted twice as two independent samples, money that buys a place, a maintainer
grading their own product, and a dispute closed by the person who caused it.

This module makes each of those a function returning problems rather than a
promise. Nothing here decides whether a score is right; it decides whether the
score was produced in a way that can be examined, which is the only thing a
technical repository can honestly check.

Deliberately absent: a ranking of implementations. There is one implementation
here, so a ranking would be a list of one plus forty-one third parties measured
on keyword counts, which is not a ranking and must not be presented as one.
"""

from __future__ import annotations


RULE_FIELDS = (
    "test_version",
    "dimensions",
    "scoring_rule",
    "data_source",
    "scope",
    "history",
    "funding",
    "maintainers",
)

DISPUTE_STEPS = (
    "original_result_saved",
    "test_version_pinned",
    "environment_checked",
    "case_reproduced",
    "reviewed_by_other",
    "explanation_published",
    "rule_revised_if_needed",
)

WEIGHT_TOLERANCE = 0.001


def _blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict)):
        return len(value) == 0
    return False


def rule_gaps(board: dict) -> list[str]:
    """Every way one board's published rules fall short. Empty is good."""
    gaps: list[str] = []
    name = board.get("id", "<unnamed>")
    for field in RULE_FIELDS:
        if _blank(board.get(field)):
            gaps.append(f"{name}.{field}: not published")
    dims = board.get("dimensions") or []
    if dims:
        total = 0.0
        for dim in dims:
            if not isinstance(dim, dict) or _blank(dim.get("name")) or _blank(dim.get("rule")):
                gaps.append(f"{name}.dimensions: an entry has no name or no rule")
                continue
            weight = dim.get("weight")
            if not isinstance(weight, (int, float)):
                gaps.append(f"{name}.dimensions[{dim.get('name')}]: weight is not a number")
                continue
            total += float(weight)
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            gaps.append(f"{name}.dimensions: weights sum to {total:.4f}, not 1.0")
    for entry in board.get("history") or []:
        if not isinstance(entry, dict):
            gaps.append(f"{name}.history: an entry is not an object")
            continue
        if _blank(entry.get("version")) or _blank(entry.get("date")) or _blank(entry.get("reason")):
            gaps.append(f"{name}.history: an entry lacks version, date or reason")
        if entry.get("kind") == "paid":
            gaps.append(f"{name}.history: a paid rule change is refused outright")
    funding = board.get("funding")
    if isinstance(funding, list):
        for funder in funding:
            if funder.get("influence", "none") != "none":
                gaps.append(f"{name}.funding: {funder.get('funder')} is said to influence the score")
    return gaps


def duplicate_evidence(rows: list[dict], key: str) -> list[dict]:
    """Rows that cite the same evidence under different names.

    Two submissions carrying the same digest are one submission. Counting them
    as two independent samples is the cheapest way to move an average, so this
    returns every digest used more than once.
    """
    seen: dict[str, list[str]] = {}
    for row in rows:
        value = str(row.get(key, "")).strip().lower()
        if not value:
            continue
        name = str(row.get("name") or row.get("repo") or row.get("id") or "?")
        seen.setdefault(value, []).append(name)
    return [
        {"evidence": digest, "submissions": names}
        for digest, names in seen.items()
        if len(names) > 1
    ]


def mixed_groups(rows: list[dict], version_key: str = "test_version", group_key: str = "board") -> list[dict]:
    """A ranking that mixes test versions or environments is not a ranking."""
    groups: dict[str, set[str]] = {}
    for row in rows:
        group = str(row.get(group_key, "default"))
        groups.setdefault(group, set()).add(str(row.get(version_key, "")))
    return [
        {"board": group, "versions": sorted(versions)}
        for group, versions in groups.items()
        if len(versions) > 1
    ]


def conflict_gaps(board_ids: list[str], maintainers: list[dict]) -> tuple[list[str], list[str]]:
    """Return (gaps, findings).

    A gap is a disclosure that is missing. A finding is a disclosed conflict
    with no independent review: it is allowed to exist, but it must be printed,
    because a ranking graded only by its own maintainer is a claim about that
    maintainer, not about the field.
    """
    gaps: list[str] = []
    findings: list[str] = []
    if not maintainers:
        return ["maintainers: nobody is listed, so nobody discloses anything"], findings
    for person in maintainers:
        who = person.get("name") or "<unnamed>"
        if _blank(person.get("role")):
            gaps.append(f"maintainers[{who}].role: not stated")
        if _blank(person.get("disclosures")):
            gaps.append(f"maintainers[{who}].disclosures: empty; 'nothing to disclose' must be written as such")
        for board in person.get("evaluates") or []:
            if board not in board_ids:
                gaps.append(f"maintainers[{who}].evaluates: unknown board {board!r}")
        owns = set(person.get("owns") or []) & set(person.get("evaluates") or [])
        if owns:
            review = person.get("independent_review", "ABSENT")
            if review == "ABSENT":
                findings.append(
                    f"{who} evaluates a board they own ({', '.join(sorted(owns))}) with no independent review"
                )
    return gaps, findings


def dispute_gaps(disputes: list[dict], maintainers: list[dict]) -> tuple[list[str], list[str], int]:
    """Return (gaps, findings, closed_count).

    A dispute may not be closed by the person whose result is contested, and a
    closed dispute must carry a reproduction and a published explanation.
    """
    gaps: list[str] = []
    findings: list[str] = []
    closed = 0
    names = {person.get("name") for person in maintainers}
    for index, dispute in enumerate(disputes):
        label = dispute.get("id") or f"#{index}"
        for step in DISPUTE_STEPS:
            if not isinstance(dispute.get(step), bool):
                gaps.append(f"{label}.{step}: not answered yes or no")
        executor = dispute.get("executor")
        reviewer = dispute.get("reviewer")
        if not executor or not reviewer:
            gaps.append(f"{label}: executor and reviewer must both be named")
            continue
        if executor == reviewer:
            findings.append(f"{label}: the reviewer is the original executor")
        if reviewer not in names:
            gaps.append(f"{label}.reviewer: {reviewer!r} is not a listed maintainer or reviewer")
        status = dispute.get("status")
        if status not in ("open", "closed"):
            gaps.append(f"{label}.status: {status!r} is neither open nor closed")
        if status == "closed":
            closed += 1
            if not dispute.get("case_reproduced"):
                findings.append(f"{label}: closed without reproducing the contested case")
            if not dispute.get("explanation_published"):
                findings.append(f"{label}: closed without publishing an explanation")
    return gaps, findings, closed


def errata_count(errata: list[dict]) -> int:
    """Corrections are a metric, not an embarrassment."""
    return sum(1 for entry in errata if entry.get("corrected"))


def neutrality_hits(pyproject_text: str) -> dict:
    """Vendor SDKs in the dependency set, split into required and optional.

    A required vendor SDK means the specification cannot be evaluated without
    that vendor. An optional extra does not: `interop` pulls an agent framework
    so the interop tests can run, and a deployment that never installs it still
    verifies. The distinction is the whole question, so it is measured rather
    than argued.
    """
    vendor_tokens = (
        "openai",
        "anthropic",
        "boto3",
        "google-cloud",
        "azure-",
        "aliyun",
        "tencentcloud",
        "dashscope",
        "volcengine",
        "huggingface",
        "langchain",
    )
    core: list[str] = []
    extras: list[str] = []
    section = ""
    in_core_array = False
    in_extras = False
    for raw in pyproject_text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            section = line.strip("[]")
            in_core_array = False
            in_extras = "optional-dependencies" in section
            continue
        if section == "project" and line.startswith("dependencies"):
            in_core_array = True
            continue
        if section == "project" and in_core_array and line.startswith("]"):
            in_core_array = False
            continue
        candidate = line.strip().strip('",')
        if not candidate or candidate.startswith("#"):
            continue
        lowered = candidate.lower()
        matched = [token for token in vendor_tokens if lowered.startswith(token)]
        if not matched:
            continue
        if in_core_array:
            core.append(candidate)
        elif in_extras:
            extras.append(candidate)
    return {"core": core, "extras": extras}