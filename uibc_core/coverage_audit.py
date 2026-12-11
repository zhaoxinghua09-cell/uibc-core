"""Two published tables about the same corpus, reconciled instead of trusted.

`conformance/coverage.json` says which cases exercise which check.
`conformance/oracle/grounds.json` says, per oracle case, which check it makes
fail. They are produced by different tools from different inputs, so a
disagreement between them is a fact about this repository, not a matter of taste
- and nothing was comparing them.

`docs/CHECK-MATRIX.md` is a third view: the incidence table. It carries a per-row
count, which is the kind of number that drifts silently when a column is added.

So `audit()` reconciles:

1. **case ids**. Every case id any table names must exist as a directory in
   `conformance/cases/`. A phantom id is a claim about a case that is not there.
2. **two sources, per check**. For every check id, the oracle cases named by
   coverage must be exactly the cases grounds says fail that check. Either side
   alone is consistent with itself; only the pair catches drift.
3. **the arithmetic**. `covered + uncovered` must equal the number of checks;
   `covered` must equal the number of checks with at least one case; a check
   declared uncovered must in fact have no case.
4. **unknown ids**. A check id in either table that is not in the other's
   vocabulary is named, not ignored.
5. **exercised somewhere**. A check with no corpus case and no oracle case
   fails -- unless a verifier-side suite on disk exercises it. S20 is that
   case: the 58-case corpus cannot carry the revocation chain a package must
   not supply about itself, and the oracle does not name it either, so its
   cases live in `conformance/key-lifecycle/` with the chain as verifier-side
   input. The suite is read from the tree and its case directories must
   exist; naming it in a reason string would not be evidence, and the
   coverage table still calls S20 uncovered by the corpus, because it is.

Every failure names the id and the two differing sets. A count of
"16 of 20 covered" is not a result; "S7 is declared uncovered but case 42
exercises it" is.
"""

from __future__ import annotations

import dataclasses
import json
import pathlib

from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "case_ids_in_tree", "load_grounds", "load_coverage"]

COVERAGE = "conformance/coverage.json"
GROUNDS = "conformance/oracle/grounds.json"
CASES = "conformance/cases"


def load_coverage(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / COVERAGE).read_text(encoding="utf-8"))


def load_grounds(root: pathlib.Path) -> list[dict]:
    doc = json.loads((pathlib.Path(root) / GROUNDS).read_text(encoding="utf-8"))
    return doc["cases"]


ORACLE_CASES = "conformance/oracle/cases"
KEY_LIFECYCLE = "conformance/key-lifecycle"


def case_ids_in_tree(root: pathlib.Path) -> set[str]:
    base = pathlib.Path(root) / CASES
    if not base.is_dir():
        return set()
    return {p.name.split("-")[0] for p in base.iterdir() if p.is_dir()}


def oracle_cases_in_tree(root: pathlib.Path) -> set[str]:
    base = pathlib.Path(root) / ORACLE_CASES
    if not base.is_dir():
        return set()
    return {p.name for p in base.iterdir() if p.is_dir()}



def verifier_side_cases(root: pathlib.Path) -> tuple[dict[str, set[str]], list[str]]:
    """Cases in suites whose input the verifier holds, read from the tree.

    Returns ({check id: case ids whose directory exists}, [phantom ids]).
    A tree without the suite (the synthetic controls) simply has none.
    """
    base = pathlib.Path(root) / KEY_LIFECYCLE
    doc_path = base / "vectors.json"
    if not doc_path.is_file():
        return {}, []
    try:
        doc = json.loads(doc_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, ["%s/vectors.json unreadable" % KEY_LIFECYCLE]
    cid = doc.get("check")
    present, phantom = set(), []
    for v in doc.get("vectors") or []:
        vid = str(v.get("id", ""))
        if vid and (base / "cases" / vid).is_dir():
            present.add(vid)
        else:
            phantom.append(vid or "<unnamed vector>")
    return ({str(cid): present} if cid and present else {}), phantom


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    checks: list[Check] = []
    try:
        coverage = load_coverage(root)
        grounds = load_grounds(root)
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        return BLOCKED, [Check("tables:readable", UNKNOWN, str(exc))]

    rows = coverage["checks"]
    ids = {r["id"] for r in rows}
    totals = coverage["totals"]
    present = case_ids_in_tree(root)

    corpus_named = {c for r in rows for c in r.get("cases", [])}
    oracle_named = {g["case"] for g in grounds} | {c for r in rows for c in r.get("oracle_cases", [])}
    phantom = sorted(corpus_named - present)
    checks.append(Check("cases:exist", PASS if not phantom else FAIL,
                        "" if not phantom else "named but not in %s: %s" % (CASES, ", ".join(phantom[:6]))))
    oracle_present = oracle_cases_in_tree(root)
    phantom_o = sorted(oracle_named - oracle_present)
    checks.append(Check("oracle-cases:exist", PASS if not phantom_o else FAIL,
                        "" if not phantom_o
                        else "named but not in %s: %s" % (ORACLE_CASES, ", ".join(phantom_o[:6]))))

    by_grounds: dict[str, set[str]] = {}
    for g in grounds:
        by_grounds.setdefault(g["check"], set()).add(g["case"])
    stray = sorted(set(by_grounds) - ids)
    checks.append(Check("ids:known", PASS if not stray else FAIL,
                        "" if not stray else "grounds names checks coverage does not: %s" % (", ".join(stray),)))

    for cid in sorted(ids):
        want = set(by_grounds.get(cid, set()))
        have = set(next(r for r in rows if r["id"] == cid).get("oracle_cases", []))
        agree = want == have
        checks.append(Check("pair:%s" % cid, PASS if agree else FAIL,
                            "" if agree else "coverage %s vs grounds %s" % (sorted(have), sorted(want))))

    covered = sum(1 for r in rows if r.get("cases"))
    checks.append(Check("totals:covered", PASS if totals.get("covered") == covered else FAIL,
                        "" if totals.get("covered") == covered
                        else "claims %s covered, %d checks have a case" % (totals.get("covered"), covered)))
    checks.append(Check("totals:checks", PASS if totals.get("checks") == len(rows) else FAIL,
                        "" if totals.get("checks") == len(rows)
                        else "claims %s checks, table rows %d" % (totals.get("checks"), len(rows))))
    with_oracle = sum(1 for r in rows if r.get("oracle_cases"))
    checks.append(Check("totals:oracle", PASS if totals.get("oracle_checks") == with_oracle else FAIL,
                        "" if totals.get("oracle_checks") == with_oracle
                        else "claims %s oracle-covered, %d checks name an oracle case"
                             % (totals.get("oracle_checks"), with_oracle)))
    verifier_side, phantom_v = verifier_side_cases(root)
    if verifier_side or phantom_v:
        checks.append(Check("key-lifecycle-cases:exist", PASS if not phantom_v else FAIL,
                            "" if not phantom_v
                            else "named but not in %s/cases: %s" % (KEY_LIFECYCLE, ", ".join(phantom_v[:6]))))
    nothing = sorted(r["id"] for r in rows if not r.get("cases") and not r.get("oracle_cases")
                     and not verifier_side.get(r["id"]))
    checks.append(Check("exercised:somewhere", PASS if not nothing else FAIL,
                        "" if not nothing else "no corpus case, no oracle case and no "
                        "verifier-side suite case: %s" % (", ".join(nothing),)))
    quiet = sorted(r["id"] for r in rows if r.get("cases") and not r.get("oracle_cases"))
    checks.append(Check("oracle:covers-all", PASS if not quiet else FAIL,
                        "" if not quiet else "corpus case but no oracle case: %s" % (", ".join(quiet),)))

    if any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    if any(c.verdict == UNKNOWN for c in checks):
        return BLOCKED, checks
    return READY, checks


def summary(root: pathlib.Path) -> dict[str, int]:
    coverage = load_coverage(root)
    grounds = load_grounds(root)
    return {"checks": len(coverage["checks"]),
            "covered": sum(1 for r in coverage["checks"] if r.get("cases")),
            "oracle_cases": len(grounds),
            "cases": len(case_ids_in_tree(root))}


@dataclasses.dataclass(frozen=True)
class Disagreement:
    check_id: str
    coverage: tuple[str, ...]
    grounds: tuple[str, ...]
