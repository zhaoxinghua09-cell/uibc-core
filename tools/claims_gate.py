"""Gate the claim register: a grade the evidence does not carry is refused.

Reads three registers - claims, counterexamples, reproduction attempts - and
prints only what the data supports:

- every claim carries the nine fields the order asks for;
- every claim answers the six falsifiability questions (breaks when, how to
  build the counterexample, how to reproduce, spec or implementation, how to
  revise, how to re-verify);
- the declared grade is not higher than what the evidence in the tree supports
  (C1 needs a document that exists, C2 needs a test that exists, C3 needs an
  outside reproduction with a receipt, C4 needs two implementations, C5 needs
  two organisations over a year);
- status is one of the seven, and the last history row equals the current
  status, so a status cannot change silently;
- every counterexample has been registered, reproduced, analysed and disposed
  of with a valid disposition;
- every reproduction attempt names its platform, language, verifier,
  organisation and environment, and its result is success, failure or
  unreproducible.

`--write` renders docs/CLAIMS.md, docs/ANNUAL-SCIENCE-2026.md and
governance/claims-report.json. `--check` re-runs and refuses drift.

Exit 0 = CLAIMS OK. Exit 1 = a claim the evidence does not carry, or a register
that cannot be checked.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from uibc_core.claims import (  # noqa: E402
    GRADES,
    ceiling,
    claim_gaps,
    counterexample_gaps,
    grade_counts,
    history_gaps,
    overturned,
    reproduction_gaps,
    stale,
    state_counts,
)

CLAIMS = "governance/claims.json"
COUNTEREXAMPLES = "governance/counterexamples.json"
REPRODUCTIONS = "governance/reproductions.json"
ERRATA = "governance/errata.json"
PAGE = "docs/CLAIMS.md"
ANNUAL = "docs/ANNUAL-SCIENCE-2026.md"
OUT = "governance/claims-report.json"
STALE_DAYS = 180


def _load(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def evaluate() -> dict:
    claims_doc = _load(CLAIMS)
    claims = claims_doc["claims"]
    counterexamples = _load(COUNTEREXAMPLES)["counterexamples"]
    reproductions = _load(REPRODUCTIONS)["reproductions"]
    errata = _load(ERRATA).get("errata") or []

    gaps: list[str] = []
    for claim in claims:
        gaps.extend(claim_gaps(claim, "."))
        gaps.extend(history_gaps(claim))

    ids = {c["id"] for c in claims}
    gaps.extend(counterexample_gaps(counterexamples, ids))
    gaps.extend(reproduction_gaps(reproductions, ids))

    today = date.fromisoformat(claims_doc.get("audited_at", date.today().isoformat()))
    stale_claims = stale(claims, today, STALE_DAYS)

    ceilings = {c["id"]: ceiling(c, ".") for c in claims}
    overclaimed = [
        claim["id"]
        for claim in claims
        if claim.get("grade") in GRADES and GRADES.index(claim["grade"]) > GRADES.index(ceilings[claim["id"]])
    ]

    outside = [r for r in reproductions if r.get("organisation") not in (None, "UIBC")]
    successes = [r for r in reproductions if r.get("result") == "success"]
    failures = [r for r in reproductions if r.get("result") == "failure"]
    unreproducible = [r for r in reproductions if r.get("result") == "unreproducible"]

    credible = {
        "highest_grade_in_force": max((c.get("grade") for c in claims if c.get("grade") in GRADES), default="C0"),
        "claims_at_c2_or_better": sum(1 for c in claims if c.get("grade") in GRADES and GRADES.index(c["grade"]) >= 2),
        "claims_with_outside_reproduction": sum(1 for c in claims if c.get("grade") in GRADES and GRADES.index(c["grade"]) >= 3),
        "reproduction_rows": len(reproductions),
        "outside_organisation_rows": len(outside),
        "recorded_failures": len(failures),
        "unreproducible_rows": len(unreproducible),
        "counterexamples_open": sum(1 for x in counterexamples if not x.get("disposed")),
        "counterexamples_total": len(counterexamples),
        "overturned_claims": len(overturned(claims)),
        "corrections_in_errata": len(errata),
        "stale_claims": len(stale_claims),
        "outside_reviewers": sum(1 for c in claims for r in (c.get("reviewers") or []) if r != "audit-20261208"),
    }

    return {
        "audited_at": claims_doc.get("audited_at"),
        "claims": claims,
        "counterexamples": counterexamples,
        "reproductions": reproductions,
        "errata": errata,
        "gaps": gaps,
        "overclaimed": overclaimed,
        "stale": stale_claims,
        "ceilings": ceilings,
        "grades": grade_counts(claims),
        "states": state_counts(claims),
        "credible": credible,
        "successes": len(successes),
    }


def _verdict(result: dict) -> str:
    if result["gaps"]:
        return f"CLAIMS FAIL ({len(result['gaps'])} gap(s))"
    return (
        f"CLAIMS OK: {len(result['claims'])} claims, {result['credible']['counterexamples_total']} counterexamples, "
        f"highest grade in force {result['credible']['highest_grade_in_force']}"
    )


def render_page(result: dict) -> str:
    c = result["credible"]
    lines = [
        "# Claims, grades and falsifiers",
        "",
        "A claim that cannot be falsified is not a result. This page is generated from",
        "`governance/claims.json`; if the register and the page disagree, the gate fails.",
        "",
        "## Grades in force",
        "",
        "| Grade | Meaning | Claims |",
        "|---|---|---|",
    ]
    meaning = {
        "C0": "an idea",
        "C1": "a design or a document exists",
        "C2": "the maintainers tested it",
        "C3": "somebody outside reproduced it",
        "C4": "a second implementation agrees",
        "C5": "several organisations over time",
    }
    for grade in GRADES:
        lines.append(f"| {grade} | {meaning[grade]} | {result['grades'][grade]} |")

    lines += [
        "",
        f"Highest grade in force: **{c['highest_grade_in_force']}**. Claims at C2 or better: "
        f"{c['claims_at_c2_or_better']} of {len(result['claims'])}. Claims with an outside reproduction: "
        f"{c['claims_with_outside_reproduction']}.",
        "",
        "The grade is per claim. There is no project-level grade, because a project that",
        "grades itself as a whole has stopped measuring anything.",
        "",
        "## The claims",
        "",
        "| Claim | Status | Grade | Evidence | Last verified |",
        "|---|---|---|---|---|",
    ]
    for claim in result["claims"]:
        ev = claim.get("evidence") or {}
        bits = []
        if ev.get("docs"):
            bits.append(f"{len(ev['docs'])} doc(s)")
        if ev.get("tests"):
            bits.append(f"{len(ev['tests'])} test(s)")
        if ev.get("external_reproductions"):
            bits.append(f"{len(ev['external_reproductions'])} outside repro(s)")
        lines.append(
            f"| {claim['id']} | {claim['status']} | {claim['grade']} | {', '.join(bits) or 'none'} | {claim['last_verified']} |"
        )

    lines += ["", "## What each claim would take to break", ""]
    for claim in result["claims"]:
        f = claim.get("falsifier") or {}
        lines += [
            f"**{claim['id']}** - {claim['text']}",
            "",
            f"- Breaks when: {f.get('breaks_when', 'not stated')}",
            f"- Counterexample: {f.get('counterexample', 'not stated')}",
            f"- Reproduce: `{f.get('reproduce', 'no command')}`",
            f"- Spec or implementation: {f.get('blame_rule', 'not stated')}",
            f"- Revision: {f.get('revision', 'not stated')}",
            "",
        ]

    lines += [
        "## Counterexamples on record",
        "",
        "| ID | Claim | Kind | Submitted | Disposition |",
        "|---|---|---|---|---|",
    ]
    for x in result["counterexamples"]:
        lines.append(
            f"| {x['id']} | {x['claim']} | {x['kind']} | {x['submitted_by']} | {x.get('disposition') or 'open'} |"
        )
    lines += [
        "",
        f"Open: {c['counterexamples_open']} of {c['counterexamples_total']}. Every submitted challenge is a row here;",
        "disposing of one requires an analysis that says whether the specification or the",
        "implementation was wrong.",
        "",
        "## Reproduction attempts",
        "",
        "| ID | Claim | Platform | Language | Organisation | Result |",
        "|---|---|---|---|---|---|",
    ]
    for r in result["reproductions"]:
        lines.append(
            f"| {r['id']} | {r['claim']} | {r['os']} | {r['language']} | {r['organisation']} | {r['result']} |"
        )
    lines += [
        "",
        f"Rows: {c['reproduction_rows']}. Run by an organisation other than this project: "
        f"{c['outside_organisation_rows']}. Recorded failures: {c['recorded_failures']}. "
        f"Unreproducible: {c['unreproducible_rows']}.",
        "",
        "## What this page does not prove",
        "",
        "- No outside researcher has submitted a counterexample yet. Every row above was",
        "  submitted by the maintainers, so the intake procedure has never been used by a",
        "  stranger.",
        "- No claim is at C3 or above: nobody outside this project has reproduced anything.",
        "- Independent reviewers: " + str(c["outside_reviewers"]) + ". The reviewer column is self-review until",
        "  somebody else signs.",
        "",
    ]
    if result["gaps"]:
        lines += ["## Gaps", ""] + [f"- {gap}" for gap in result["gaps"]] + [""]
    return "\n".join(lines)


def render_annual(result: dict) -> str:
    c = result["credible"]
    verified = [x for x in result["claims"] if x["status"] == "VERIFIED"]
    partial = [x for x in result["claims"] if x["status"] == "PARTIALLY_VERIFIED"]
    self_tested = [x for x in result["claims"] if x["status"] == "SELF_TESTED"]
    unverified = [x for x in result["claims"] if x["status"] in ("NOT_VERIFIED", "DISPUTED")]
    rejected = overturned(result["claims"])

    def _rows(items):
        return [f"| {x['id']} | {x['grade']} | {x['text'][:90]} |" for x in items] or ["| - | - | none |"]

    lines = [
        "# Annual science report, 2026",
        "",
        "Generated from the registers on 2026-12-09. This is the first one, so the",
        "year is nine days long by the register's own clock; saying so is cheaper than",
        "pretending to a year of evidence.",
        "",
        "## Verified claims",
        "",
        "| Claim | Grade | Text |",
        "|---|---|---|",
        *_rows(verified),
        "",
        "## Partially verified",
        "",
        "| Claim | Grade | Text |",
        "|---|---|---|",
        *_rows(partial),
        "",
        "## Self-tested only",
        "",
        "| Claim | Grade | Text |",
        "|---|---|---|",
        *_rows(self_tested),
        "",
        "## Not verified",
        "",
        "| Claim | Grade | Text |",
        "|---|---|---|",
        *_rows(unverified),
        "",
        "## Overturned",
        "",
        "| Claim | Grade | Text |",
        "|---|---|---|",
        *_rows(rejected),
        "",
        "## Major counterexamples",
        "",
    ]
    for x in result["counterexamples"]:
        lines.append(f"- **{x['id']}** ({x['kind']}, {x['claim']}): {x['description']}")
    lines += [
        "",
        "## Corrections",
        "",
        f"{c['corrections_in_errata']} corrections are recorded in `governance/errata.json`. Old conclusions are kept;",
        "the revised text sits beside them rather than replacing them.",
        "",
        "## Independent research",
        "",
        "None. No outside group has published a reproduction, and no claim is above C2.",
        "",
        "## Numbers",
        "",
        f"- Claims: {len(result['claims'])} (highest grade {c['highest_grade_in_force']})",
        f"- Reproduction rows: {c['reproduction_rows']}, of which outside this project: {c['outside_organisation_rows']}",
        f"- Recorded failures: {c['recorded_failures']}; unreproducible: {c['unreproducible_rows']}",
        f"- Counterexamples: {c['counterexamples_total']}, open {c['counterexamples_open']}",
        f"- Overturned claims: {c['overturned_claims']}",
        f"- Stale claims (not looked at in {STALE_DAYS} days): {c['stale_claims']}",
        "",
        "## Next year's research questions",
        "",
        "1. Can an outside group reproduce CLAIM-001 from the repository alone, and does",
        "   the exit table survive being read by someone who did not write it?",
        "2. Is CLAIM-003 a cross-implementation result or one author writing twice? A",
        "   second author on `verify-node` would turn C2 into C4; nothing else will.",
        "3. What does CLAIM-007 need in order to be falsifiable at all - a harness, a",
        "   deployment, or a decision that ORB is out of scope for this repository?",
        "4. Which of the seven statuses has never been used? A register that never says",
        "   REJECTED is not a register, it is a brochure.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="re-evaluate and compare with the committed report (default)")
    ap.add_argument("--write", action="store_true", help="rewrite the report, the page and the annual report")
    args = ap.parse_args()

    result = evaluate()
    verdict = _verdict(result)

    if args.write:
        page = render_page(result)
        annual = render_annual(result)
        with open(PAGE, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(page)
        with open(ANNUAL, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(annual)
        payload = {
            "audited_at": result["audited_at"],
            "verdict": verdict,
            "gaps": result["gaps"],
            "overclaimed": result["overclaimed"],
            "stale": result["stale"],
            "ceilings": result["ceilings"],
            "grades": result["grades"],
            "states": result["states"],
            "credible": result["credible"],
        }
        with open(OUT, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        print(f"written {PAGE} {ANNUAL} {OUT}")

    print(f"claims            {len(result['claims'])} ({result['grades']})")
    print(f"states            {result['states']}")
    print(f"counterexamples   {result['credible']['counterexamples_total']} total, {result['credible']['counterexamples_open']} open")
    print(f"reproductions     {result['credible']['reproduction_rows']} rows, outside {result['credible']['outside_organisation_rows']}, "
          f"failures {result['credible']['recorded_failures']}, unreproducible {result['credible']['unreproducible_rows']}")
    print(f"highest grade     {result['credible']['highest_grade_in_force']}   overclaimed {len(result['overclaimed'])}")
    print(f"stale             {len(result['stale'])}")
    for gap in result["gaps"][:10]:
        print(f"GAP  {gap}")

    if args.check and not args.write:
        try:
            committed = _load(OUT)
        except FileNotFoundError:
            print("CLAIMS FAIL: governance/claims-report.json is missing; run --write")
            return 1
        if committed.get("verdict") != verdict:
            print(f"CLAIMS FAIL: committed verdict {committed.get('verdict')!r} != {verdict!r}")
            return 1
        try:
            with open(PAGE, "r", encoding="utf-8") as handle:
                on_disk = handle.read()
        except FileNotFoundError:
            print(f"CLAIMS FAIL: {PAGE} is missing; run --write")
            return 1
        if on_disk != render_page(result):
            print(f"CLAIMS FAIL: {PAGE} does not match the register; run --write")
            return 1
        try:
            with open(ANNUAL, "r", encoding="utf-8") as handle:
                annual_disk = handle.read()
        except FileNotFoundError:
            print(f"CLAIMS FAIL: {ANNUAL} is missing; run --write")
            return 1
        if annual_disk != render_annual(result):
            print(f"CLAIMS FAIL: {ANNUAL} does not match the register; run --write")
            return 1

    print()
    print(verdict)
    return 0 if not result["gaps"] else 1


if __name__ == "__main__":
    raise SystemExit(main())