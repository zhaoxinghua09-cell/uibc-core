# The decision kernel, proved instead of sampled

`tools/decision_kernel_smt.py` encodes two rules of `uibc_core/authority_age.py`
as integer arithmetic and asks a solver to refute each property:

- the per-link age rule: missing answer → INCONCLUSIVE, answer dated after the decision → INCONCLUSIVE, age over the bound → FAIL, otherwise PASS;
- the aggregation rule: FAIL beats INCONCLUSIVE beats PASS, decided by the worst link.

`unsat` is the answer that counts as proof. A property that comes back `sat` is
printed with its counterexample and the tool exits 1.

## What is proved (17 properties, 1 control)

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

## Vectors cross-checked, and the defect this found

Every `decision`-kind vector in `vectors/authority-age-boundary/cases.json` is
rebuilt inside the solver and compared with its expected verdict: 39 modelled,
12 excluded (6 malformed-profile refusals, 6 history rechecks), 0 disagreements.

The first run disagreed on all 39, and the cause was a sign error in this tool
— ages were computed as `iat - decision` instead of `decision - iat`. That is
exactly why the vectors are modelled rather than trusted: a third
implementation is useful only if a disagreement is a defect somewhere, and it
is.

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
