# Annual science report, 2026

Generated from the registers on 2026-12-09. This is the first one, so the
year is nine days long by the register's own clock; saying so is cheaper than
pretending to a year of evidence.

## Verified claims

| Claim | Grade | Text |
|---|---|---|
| - | - | none |

## Partially verified

| Claim | Grade | Text |
|---|---|---|
| CLAIM-005 | C2 | The JavaScript verifier reaches the same verdict as the Python verifier on the shared vect |

## Self-tested only

| Claim | Grade | Text |
|---|---|---|
| CLAIM-001 | C2 | The verifier rejects a package whose evidence has been altered and exits non-zero, so a ca |
| CLAIM-002 | C2 | The identity binding rules reject a specified class of identity mismatch: an agent identit |
| CLAIM-003 | C2 | Two implementations written in different languages compute the same tree digest for the sa |
| CLAIM-004 | C2 | Verification completes with no network access and no DNS, so an air-gapped operator gets t |
| CLAIM-006 | C2 | UIBC-Bench reproduces a recorded test result within the published tolerance. |

## Not verified

| Claim | Grade | Text |
|---|---|---|
| CLAIM-007 | C0 | ORB completes a specified task while a LGD authority constraint is in force. |

## Overturned

| Claim | Grade | Text |
|---|---|---|
| - | - | none |

## Major counterexamples

- **CX-001** (implementation_difference, CLAIM-005): verify.mjs returned exit 0 on a package it judged FAIL, so a caller gating on the exit code would accept a tampered package. Found while writing the exit matrix, not by an outside researcher.
- **CX-002** (boundary, CLAIM-002): An identity code whose subject and issuer differ only by a trailing separator was accepted, because the grammar trimmed whitespace on one side only.
- **CX-003** (test_gap, CLAIM-001): The suite had no case for an empty package directory: verification returned 2 (cannot judge) but no test pinned that, so a future change to 0 would have passed silently.
- **CX-004** (unsupported_security_claim, CLAIM-007): Repeated plans describe ORB as 'completing tasks under LGD authority constraints' while no ORB execution exists in the repository. The phrase is a design intention presented in the grammar of a result.
- **CX-005** (boundary, CLAIM-006): The 10,000-row perf scale was recorded at 69.4 /s against a 55.1-62.5 band measured earlier the same day; the difference came from a quieter machine, not from a code change.

## Corrections

3 corrections are recorded in `governance/errata.json`. Old conclusions are kept;
the revised text sits beside them rather than replacing them.

## Independent research

None. No outside group has published a reproduction, and no claim is above C2.

## Numbers

- Claims: 7 (highest grade C2)
- Reproduction rows: 7, of which outside this project: 0
- Recorded failures: 1; unreproducible: 1
- Counterexamples: 5, open 0
- Overturned claims: 0
- Stale claims (not looked at in 180 days): 0

## Next year's research questions

1. Can an outside group reproduce CLAIM-001 from the repository alone, and does
   the exit table survive being read by someone who did not write it?
2. Is CLAIM-003 a cross-implementation result or one author writing twice? A
   second author on `verify-node` would turn C2 into C4; nothing else will.
3. What does CLAIM-007 need in order to be falsifiable at all - a harness, a
   deployment, or a decision that ORB is out of scope for this repository?
4. Which of the seven statuses has never been used? A register that never says
   REJECTED is not a register, it is a brochure.
