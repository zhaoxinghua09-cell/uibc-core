"""Sixteen of twenty is a checked claim, not a sentence repeated in three documents.

`conformance/coverage.json` says this corpus exercises 16 of 20 checks and names 4 as
uncovered, with a reason each. That number is quoted in the paper, the status receipts
and the family reports. Nothing re-derived it from a run: the table was written once by
`tools/conformance_coverage.py`, and every later document copied it.

So a check could stop being exercised - a case edited, a verdict path changed - and the
documents would keep saying 16/20 while the corpus said 15. This module closes that:

- `emitted:within-declared` - every reason code a case emits is one of the 20 declared
  checks. A code emitted but never declared is a reason nobody named (and `S0`, the
  validator-crashed fallback, appearing here would mean the corpus contains a crash);
- `table:cases-emit-their-check` - for each declared check, the cases the coverage table
  credits with it must actually emit it. This is the table's own teeth;
- `unexercised:named` - the declared-but-never-emitted set must equal the `uncovered`
  list. Not "at most": equal. A check that quietly stops being exercised moves into that
  set and the documents stay right only because this fails;
- `totals:covered-count` - `totals.covered` must equal the size of the exercised set.

Controls, so the naming cannot be vacuous:

- `control:undeclared-code-seen` - an emitted `S77` must be named;
- `control:lost-code-seen` - dropping every `S7` emission must make `unexercised:named`
  fail and name `S7`.

## What this does not claim

It counts **emissions**, not correctness: a check that fires for the wrong reason is
counted as exercised. It also says nothing about whether the four uncovered checks work
- three have oracle cases (`oracle-s09-…` etc.) and S20 has verifier-side vectors
(`conformance/key-lifecycle/`), and whether those pass is a different
file's business (`coverage_audit`, `parity_table`).
"""

from __future__ import annotations

import json
import pathlib

from uibc_core.corpus_metamorphic import _manifest, _run
from uibc_core.release_gate import BLOCKED, FAIL, PASS, READY, UNKNOWN, Check

__all__ = ["audit", "compare", "emitted", "summary"]

COVERAGE = "conformance/coverage.json"


def _coverage(root: pathlib.Path) -> dict:
    return json.loads((pathlib.Path(root) / COVERAGE).read_text(encoding="utf-8"))


def emitted(root: pathlib.Path) -> list[tuple[str, str]]:
    """(case id, reason code) for every code the corpus actually reports."""
    rows = _run(pathlib.Path(root), _manifest(root))
    return [(r["id"], code) for r in rows for code in sorted(r["reported"])]


def _sets(declared: list[str], uncovered: list[str], pairs: list[tuple[str, str]]):
    seen = {code for _, code in pairs}
    return set(declared), seen, set(uncovered)


def compare(declared: list[str], uncovered: list[str], pairs: list[tuple[str, str]],
            table: dict | None = None, totals: dict | None = None) -> tuple[bool, list[Check]]:
    """Does the corpus still emit exactly the checks the coverage table credits?"""
    checks: list[Check] = []
    want, seen, named = _sets(declared, uncovered, pairs)

    checks.append(Check("checks:declared", PASS if len(want) == len(declared) and want else FAIL,
                        "%d declared check ids, %d unique" % (len(declared), len(want))))

    undeclared = sorted(seen - want)
    if undeclared:
        why = "%d distinct codes emitted; undeclared: %s" % (len(seen), ", ".join(undeclared))
    else:
        why = "%d distinct codes emitted, all %d declared" % (len(seen), len(want))
    checks.append(Check("emitted:within-declared", PASS if not undeclared else FAIL, why))

    if table:
        wrong = []
        for cid, cases in table.items():
            for case in cases:
                if (case, cid) not in pairs:
                    wrong.append("%s should emit %s" % (case, cid))
        checks.append(Check("table:cases-emit-their-check", PASS if not wrong else FAIL,
                            "%d case/check pairs in the table all emit their code" % (
                                sum(len(v) for v in table.values())) if not wrong
                            else "; ".join(wrong[:6])))
    else:
        checks.append(Check("table:cases-emit-their-check", UNKNOWN, "no coverage table given"))

    missing = sorted(want - seen)
    same = set(missing) == named
    why = "%d of %d checks exercised; never emitted: %s" % (
        len(want) - len(missing), len(want), ", ".join(missing) or "none")
    if not same:
        why += " (the coverage table names %s)" % (", ".join(sorted(named)) or "none")
    checks.append(Check("unexercised:named", PASS if same else FAIL, why))

    if totals is not None:
        ok = totals.get("covered") == len(want & seen)
        checks.append(Check("totals:covered-count", PASS if ok else FAIL,
                            "totals.covered %s versus %d exercised" % (
                                totals.get("covered"), len(want & seen))))
    return (READY if all(c.verdict == PASS for c in checks) else BLOCKED), checks


def _table(coverage: dict) -> dict:
    return {c["id"]: list(c.get("cases") or []) for c in coverage.get("checks", [])}


def audit(root: pathlib.Path) -> tuple[str, list[Check]]:
    root = pathlib.Path(root)
    path = root / COVERAGE
    if not path.is_file():
        return BLOCKED, [Check("coverage:present", UNKNOWN, "%s is missing" % COVERAGE)]
    coverage = _coverage(root)
    declared = [c["id"] for c in coverage.get("checks", [])]
    uncovered = [c["id"] for c in coverage.get("uncovered", [])]
    pairs = emitted(root)

    verdict, checks = compare(declared, uncovered, pairs, _table(coverage), coverage.get("totals"))

    # control 1: a code nobody declared must be named.
    _, c1 = compare(declared, uncovered, pairs + [(pairs[0][0], "S77")])
    caught = next(c for c in c1 if c.name == "emitted:within-declared").verdict == FAIL
    checks.append(Check("control:undeclared-code-seen", PASS if caught else FAIL,
                        "an emitted S77 %s" % ("was named" if caught else "went unseen")))

    # control 2: a check that stops being emitted must leave the exercised set, by name.
    victim = sorted({code for _, code in pairs} - set(uncovered))[0]
    stripped = [(c, k) for c, k in pairs if k != victim]
    _, c2 = compare(declared, uncovered, stripped)
    named_check = next(c for c in c2 if c.name == "unexercised:named")
    caught = named_check.verdict == FAIL and victim in named_check.reason
    checks.append(Check("control:lost-code-seen", PASS if caught else FAIL,
                        "dropping every %s emission %s" % (
                            victim, "made unexercised:named fail and name it" if caught
                            else "was not reported as a lost check")))

    if verdict == READY and any(c.verdict == FAIL for c in checks):
        return BLOCKED, checks
    return verdict, checks


def summary(root: pathlib.Path) -> str:
    coverage = _coverage(root)
    declared = {c["id"] for c in coverage.get("checks", [])}
    seen = {code for _, code in emitted(root)}
    return json.dumps({"checks": len(declared), "exercised": len(declared & seen),
                       "unexercised": sorted(declared - seen),
                       "cases": coverage["totals"]["cases"]}, sort_keys=True)
