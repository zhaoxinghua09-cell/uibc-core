"""The fairness gate: publish the rules, then check that the boards obey them.

Runs five things and refuses to print a page that hides any of them:

1. **Rules** - every board in `governance/board-manifest.json` publishes its
   dimensions, weights, test version, scoring rule, data source, scope and
   change history; weights sum to one; a paid rule change is refused outright.
2. **Evidence discipline** on the boards that exist: no digest used twice as if
   it were two independent samples, no ranking mixing test versions.
3. **Conflicts** - every maintainer discloses, and a maintainer grading their own
   board is printed as a finding rather than discovered by a reader.
4. **Disputes** - the seven steps are answered explicitly, and a dispute is not
   closed by its own executor or without a reproduction.
5. **Neutrality** - five probes on the real verification path: no vendor SDK in
   the dependency set, no network at run time, no DNS, no model or cloud in the
   import graph of the verification path, and a second-language implementation
   present (or honestly UNKNOWN when its runtime is not installed here).

`--write` renders `docs/FAIRNESS.md` and `governance/fairness-report.json`.
`--check` re-runs and compares statuses, so a silent drift turns CI red.

Exit 0 = FAIRNESS OK (findings may still be printed: a disclosed conflict with no
independent review is a fact about the project, not a build failure).
Exit 1 = something the order forbids, or a rule that cannot be checked.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import socket
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core import verify as verify_mod  # noqa: E402
from uibc_core.fairness import (  # noqa: E402
    conflict_gaps,
    dispute_gaps,
    duplicate_evidence,
    errata_count,
    mixed_groups,
    neutrality_hits,
    rule_gaps,
)

MANIFEST = "governance/board-manifest.json"
CONFLICTS = "governance/conflicts.json"
DISPUTES = "governance/disputes.json"
ERRATA = "governance/errata.json"
PARITY = "docs/competitor-parity.json"
RESILIENCE = "docs/resilience-comparison.json"
PERF = "governance/perf-baseline.json"
PAGE = "docs/FAIRNESS.md"
OUT = "governance/fairness-report.json"
SAMPLE = "examples/sample-package"

NETWORK_TOKENS = ("import socket", "import urllib", "import requests", "from urllib", "import http")


def _load(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _verify_network_modules() -> list[str]:
    """Modules reachable from verify() that import a network library."""
    base = "uibc_core"

    def rel_imports(path: str) -> set[str]:
        with open(path, "r", encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), filename=path)
        names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        return names

    seen: set[str] = set()
    queue = ["verify"]
    while queue:
        module = queue.pop()
        if module in seen:
            continue
        seen.add(module)
        path = os.path.join(base, module + ".py")
        if not os.path.exists(path):
            continue
        queue.extend(rel_imports(path))

    hits: list[str] = []
    for module in sorted(seen):
        path = os.path.join(base, module + ".py")
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        if any(token in text for token in NETWORK_TOKENS):
            hits.append(module)
    return hits


def _run_without(kind: str) -> str:
    """Verify with sockets or DNS disabled; return the verdict or the failure."""
    real_socket, real_conn, real_dns = socket.socket, socket.create_connection, socket.getaddrinfo

    def boom(*args, **kwargs):
        raise OSError(f"{kind} disabled by the neutrality probe")

    try:
        if kind == "socket":
            socket.socket = boom  # type: ignore[assignment]
            socket.create_connection = boom  # type: ignore[assignment]
        else:
            socket.getaddrinfo = boom  # type: ignore[assignment]
        verdict = verify_mod.verify(SAMPLE)
        return f"verdict={verdict.get('result')}"
    except OSError:
        return f"{kind} attempted"
    finally:
        socket.socket = real_socket  # type: ignore[assignment]
        socket.create_connection = real_conn  # type: ignore[assignment]
        socket.getaddrinfo = real_dns  # type: ignore[assignment]


def neutrality_probes() -> list[dict]:
    probes: list[dict] = []

    with open("pyproject.toml", "r", encoding="utf-8") as handle:
        hits = neutrality_hits(handle.read())
    probes.append(
        {
            "id": "N1",
            "claim": "no AI or cloud vendor SDK is a required dependency, so evaluation does not depend on one vendor",
            "expected": "0 required vendor dependencies",
            "observed": f"{len(hits['core'])} required, {len(hits['extras'])} in optional extras",
            "status": "PASS" if not hits["core"] else "FAIL",
            "note": "extras: " + (", ".join(hits["extras"]) or "none"),
        }
    )

    reachable = _verify_network_modules()
    probes.append(
        {
            "id": "N2",
            "claim": "the verification path does not reach a module that imports a network client",
            "expected": "0 network modules reachable from verify",
            "observed": f"{len(reachable)} reachable ({', '.join(reachable) or 'none'})",
            "status": "PASS" if not reachable else "FAIL",
            "note": "static import graph from uibc_core.verify",
        }
    )

    observed = _run_without("socket")
    probes.append(
        {
            "id": "N3",
            "claim": "verification completes with sockets disabled",
            "expected": "verdict=PASS",
            "observed": observed,
            "status": "PASS" if observed == "verdict=PASS" else "FAIL",
            "note": "examples/sample-package",
        }
    )

    observed = _run_without("dns")
    probes.append(
        {
            "id": "N4",
            "claim": "verification completes with DNS disabled, so no identity provider is required",
            "expected": "verdict=PASS",
            "observed": observed,
            "status": "PASS" if observed == "verdict=PASS" else "FAIL",
            "note": "socket.getaddrinfo replaced by a raise",
        }
    )

    implementations = [p for p in ("verify-js", "verify-node", "independent_verifier") if os.path.isdir(p)]
    node = shutil.which("node")
    if node:
        try:
            out = subprocess.run([node, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
            node_version = out.stdout.strip() or "unknown"
        except (OSError, subprocess.SubprocessError):
            node_version = "unknown"
        observed = f"{len(implementations)} second implementations present, node {node_version}"
        status = "PASS" if implementations else "FAIL"
    else:
        observed = f"{len(implementations)} second implementations present, node runtime absent here"
        status = "PASS" if implementations else "UNKNOWN"
    probes.append(
        {
            "id": "N5",
            "claim": "the specification is implemented outside Python, so a non-Python implementation can be evaluated",
            "expected": "at least one second implementation present",
            "observed": observed,
            "status": status,
            "note": ", ".join(implementations) or "none found",
        }
    )
    return probes


def evidence_readings() -> dict:
    parity = _load(PARITY)
    rows = parity.get("repos", [])
    dup_sha = duplicate_evidence(rows, "sha")
    dup_tarball = duplicate_evidence(rows, "tarball_sha256")
    resilience = _load(RESILIENCE)
    rrows = resilience.get("rows", [])
    dup_rsha = duplicate_evidence(rrows, "sha")
    versions = {str(parity.get("audited_at")), str(resilience.get("audited_at"))}
    grouped = mixed_groups(
        [dict(row, board="competitor-parity", test_version=str(parity.get("audited_at"))) for row in rows]
        + [dict(row, board="resilience-comparison", test_version=str(resilience.get("audited_at"))) for row in rrows],
        version_key="test_version",
        group_key="board",
    )
    return {
        "parity_rows": len(rows),
        "resilience_rows": len(rrows),
        "duplicate_commits": dup_sha,
        "duplicate_tarballs": dup_tarball,
        "duplicate_resilience_commits": dup_rsha,
        "mixed_version_boards": grouped,
        "audit_dates": sorted(versions),
    }


def credibility(report: dict) -> dict:
    boards = report["boards"]
    rules_filled = 0
    for board in boards:
        rules_filled += sum(1 for field in ("test_version", "dimensions", "scoring_rule", "data_source", "scope", "history") if board.get(field))
    rules_total = len(boards) * 6
    disputes = report["disputes"]["disputes"]
    closed = sum(1 for d in disputes if d.get("status") == "closed")
    maintainers = report["conflicts"]["maintainers"]
    disclosed = sum(1 for m in maintainers if m.get("disclosures"))
    independent = sum(1 for m in maintainers if m.get("independent_review") == "PRESENT")
    return {
        "dispute_completion": "UNDEFINED (no disputes raised)" if not disputes else f"{closed}/{len(disputes)}",
        "rule_public_degree": f"{rules_filled}/{rules_total}",
        "independent_evaluation_coverage": f"{independent}/{len(maintainers)} maintainers",
        "conflict_disclosure_rate": f"{disclosed}/{len(maintainers)}",
        "reproducible_result_ratio": f"{report['evidence']['parity_rows']} parity rows pinned to a commit digest, "
        f"{report['evidence']['resilience_rows']} resilience rows likewise",
        "corrected_errors": errata_count(report["errata"]["errata"]),
        "external_satisfaction": "UNKNOWN (no survey, no way to fake one)",
    }


def render_page(report: dict) -> str:
    lines = [
        "# Fair evaluation and technical neutrality",
        "",
        "Generated by `tools/fairness_gate.py --write`. Every number is from a run on",
        "this commit. The point of the page is not to claim fairness; it is to make the",
        "ways this project could quietly cheat visible, one by one.",
        "",
        "## Rules published, per board",
        "",
        "| board | test version | scoring rule | data source | scope |",
        "|---|---|---|---|---|",
    ]
    for board in report["boards"]:
        lines.append(
            f"| {board['id']} | {board['test_version']} | {board['scoring_rule']} | {board['data_source']} | {board['scope']} |"
        )
    lines += ["", "Weights, dimension rules and the change history are in `governance/board-manifest.json`;", "the gate refuses a board whose weights do not sum to one or whose history entry lacks a date and a reason.", ""]

    lines += ["## Anti-manipulation audit", "", "| check | reading |", "|---|---|"]
    ev = report["evidence"]
    lines += [
        f"| duplicate commit digests on the parity board | {len(ev['duplicate_commits'])} |",
        f"| duplicate tarball digests on the parity board | {len(ev['duplicate_tarballs'])} |",
        f"| duplicate commit digests on the resilience board | {len(ev['duplicate_resilience_commits'])} |",
        f"| boards mixing more than one test version | {len(ev['mixed_version_boards'])} |",
        f"| audit dates in play | {', '.join(ev['audit_dates'])} |",
        "",
        "## Neutrality probes",
        "",
        "| id | claim | expected | observed | verdict |",
        "|---|---|---|---|---|",
    ]
    for probe in report["neutrality"]:
        lines.append(
            f"| {probe['id']} | {probe['claim']} | {probe['expected']} | {probe['observed']} | {probe['status']} |"
        )

    lines += ["", "## Conflicts", ""]
    for gap in report["conflict_gaps"]:
        lines.append(f"- gap: {gap}")
    for finding in report["conflict_findings"]:
        lines.append(f"- finding: {finding}")
    if not report["conflict_gaps"] and not report["conflict_findings"]:
        lines.append("- none declared and none found")

    lines += ["", "## Disputes", ""]
    if report["disputes"]["disputes"]:
        for gap in report["dispute_gaps"]:
            lines.append(f"- gap: {gap}")
        for finding in report["dispute_findings"]:
            lines.append(f"- finding: {finding}")
    else:
        lines.append("No dispute has been raised. The seven-step process is defined and checked by the gate,")
        lines.append("but it has never been exercised, which the metrics below say in words rather than as a 100 percent.")

    lines += ["", "## Credibility metrics", "", "| metric | value |", "|---|---|"]
    for key, value in report["credibility"].items():
        lines.append(f"| {key} | {value} |")

    lines += [
        "",
        "## What this page does not prove",
        "",
        "- No outside party has graded these boards. `independent_review: ABSENT` is printed above, not buried.",
        "- A rule sheet cannot prove that nobody optimised against the test set; it proves the dimensions,",
        "  weights, versions and data sources were public before the numbers were.",
        "- There is no certification programme, so the certification section of the order has nothing to",
        "  certify and nothing to revoke. Claiming otherwise would be the exact failure the order forbids.",
        "- Paying cannot buy a result here because no result is for sale; that is a fact about having no",
        "  commercial product, not a control that was tested.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    manifest = _load(MANIFEST)
    conflicts = _load(CONFLICTS)
    disputes = _load(DISPUTES)
    errata = _load(ERRATA)

    boards = manifest.get("boards", [])
    board_ids = [board.get("id", "") for board in boards]
    gaps: list[str] = []
    for board in boards:
        gaps.extend(rule_gaps(board))
    if not boards:
        gaps.append("board-manifest: no boards published")

    cgaps, cfindings = conflict_gaps(board_ids, conflicts.get("maintainers", []))
    dgaps, dfindings, closed = dispute_gaps(disputes.get("disputes", []), conflicts.get("maintainers", []) + conflicts.get("reviewers", []))

    neutrality = neutrality_probes()
    report = {
        "audited_at": "2026-12-09",
        "boards": boards,
        "rule_gaps": gaps,
        "conflict_gaps": cgaps,
        "conflict_findings": cfindings,
        "dispute_gaps": dgaps,
        "dispute_findings": dfindings,
        "disputes": disputes,
        "conflicts": conflicts,
        "errata": errata,
        "neutrality": neutrality,
        "evidence": evidence_readings(),
    }
    report["credibility"] = credibility(report)

    print(f"boards            {len(boards)} ({', '.join(board_ids) or 'none'})")
    print(f"rule gaps         {len(gaps)}")
    for gap in gaps:
        print(f"  - {gap}")
    print(f"conflict gaps     {len(cgaps)}   findings {len(cfindings)}")
    for finding in cfindings:
        print(f"  ! {finding}")
    print(f"dispute gaps      {len(dgaps)}   findings {len(dfindings)}   closed {closed}")
    for probe in neutrality:
        print(f"{probe['status']:7} {probe['id']}  {probe['observed']}")
    ev = report["evidence"]
    print(f"duplicates        commits parity {len(ev['duplicate_commits'])}, tarballs {len(ev['duplicate_tarballs'])}, resilience {len(ev['duplicate_resilience_commits'])}")
    print(f"mixed versions    {len(ev['mixed_version_boards'])}")
    print(f"credibility       {json.dumps(report['credibility'], ensure_ascii=False)}")

    failed_neutrality = [p["id"] for p in neutrality if p["status"] == "FAIL"]

    if args.check:
        if not os.path.exists(OUT):
            print(f"no snapshot at {OUT}; run --write first")
            return 1
        snapshot = _load(OUT)
        before = {p["id"]: p["status"] for p in snapshot.get("neutrality", [])}
        after = {p["id"]: p["status"] for p in neutrality}
        drift = [f"{k}: {before.get(k)} -> {after.get(k)}" for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
        if drift:
            print("FAIRNESS DRIFT")
            for line in drift:
                print(f"  - {line}")
            return 1
        if snapshot.get("rule_gaps") != gaps or snapshot.get("conflict_gaps") != cgaps or snapshot.get("dispute_gaps") != dgaps:
            print("FAIRNESS DRIFT: the gap lists changed")
            return 1
        if gaps or cgaps or dgaps or failed_neutrality:
            print("FAIRNESS FAILED")
            return 1
        print("FAIRNESS OK")
        return 0

    if args.write:
        os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        with open(PAGE, "w", encoding="utf-8") as handle:
            handle.write(render_page(report))
        print(f"written {OUT} {PAGE}")

    if gaps or cgaps or dgaps or failed_neutrality:
        print("FAIRNESS REFUSED")
        return 1
    print("FAIRNESS OK" + (f" ({len(cfindings)} disclosed finding(s))" if cfindings else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())