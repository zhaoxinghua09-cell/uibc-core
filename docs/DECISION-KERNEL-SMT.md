# The decision kernel, proved instead of sampled

`tools/decision_kernel_smt.py` encodes two rules of `uibc_core/authority_age.py`
as integer arithmetic and asks a solver to refute each property:

- the per-link age rule: missing answer → INCONCLUSIVE, answer dated after the decision → INCONCLUSIVE, age over the bound → FAIL, otherwise PASS;
- the aggregation rule: FAIL beats INCONCLUSIVE beats PASS, decided by the worst link.

`unsat` is the answer that counts as proof. A property that comes back `sat` is
printed with its counterexample and the tool exits 1.

## What is proved (17 properties, 1 control)

A decision case now carries `present` per link: a link the profile names and the
answers omit is modelled as unanswered, not silently dropped. That distinction was
added on 2026-12-04 after the code was found to skip such a link (see the second
defect below).

| Group | Claim |
|---|---|
| Evidence | PASS requires an answer; PASS requires `age >= 0`; PASS requires `age <= bound` |
| Boundary | `age == bound` passes; `age == bound + 1` fails; `age == -1` is unresolved |
| Aggregation (n = 1, 2, 3) | overall PASS ⇒ every link PASS; overall FAIL ⇔ some link FAIL; the aggregate is a maximum over links |
| Commit recheck | refused ⇔ not every link PASS |
| Control | "an answer dated after the decision can pass" must be **refuted** |

The control matters more than the theorems: if it ever starts proving, the
encoding has been weakened until it says nothing, and the tool fails on that
too.

## What is not covered

Parsing (time zones, leap seconds, ISO-8601) is not in the model: the proofs
are about the arithmetic those parses feed. Signature, Merkle-proof and
receipt-chain verdicts are not modelled. The history recheck
(`commit_recheck_from_history`) is a different rule and is excluded by name in
the receipt, not silently skipped.

## Vectors cross-checked, and the defects this found

Every `decision`-kind vector in `vectors/authority-age-boundary/cases.json` is
rebuilt inside the solver and compared with its expected verdict: 45 modelled,
14 excluded (6 malformed-profile refusals, 6 history rechecks, 2 commit-time
refusals), 0 disagreements.

The first run disagreed on all 39 decision vectors it then saw, and the cause was a sign error in this tool
— ages were computed as `iat - decision` instead of `decision - iat`. That is
exactly why the vectors are modelled rather than trusted: a third
implementation is useful only if a disagreement is a defect somewhere, and it
is.

**Second defect, 2026-12-04 — in the code, not the tool.** `evaluate_links`
iterated over the links that *answered*, so a link the profile declared but the
answers omitted was not evaluated at all and the aggregate came back PASS with a
single row — the "worst wins, an unanswered link never contributes a pass" rule
contradicted by its own implementation. The mutation table is what pointed at it:
`missing-counts-as-pass` was the one wrong rule no vector could see. Fixed by
iterating the union of declared bounds and answers, with `None` for the absent
link; 8 `abs-*` vectors now hold the case, and the same mutant is now caught by
vectors too (6/6 rather than 5/6).

## Rebuilding it

```bash
python -m pip install '.[smt]'        # pins z3-solver==4.13.0.0
python tools/decision_kernel_smt.py --receipt docs/decision-kernel-smt-receipt.json --verify docs/decision-kernel-smt-receipt.json
python tools/decision_kernel_smt.py --emit out/
```

The extra is pinned exactly, and the `test-with-extras` job installs it: this
repository refuses a skip that says "not installed", and the right answer to
that gate is to install the solver in the job that claims to run everything,
not to reword the skip.

Each emitted `.smt2` file asserts the *negation* of one property, with its free
constants declared, so a reader without Python runs `z3 file.smt2` and reads
`unsat`. The tool parses every emitted script back and solves it before claiming
the set is reproducible (`scripts_rechecked` in the receipt); the first version
emitted scripts z3 rejected with "unknown constant present", which is why that
step exists.

The receipt records the z3 version, the property names, the control's
counterexample, the vector counts and a digest over every script. It is not a
claim that the proofs were run here — it is the record of the run that produced
them, and `--verify` reproduces the digest.
