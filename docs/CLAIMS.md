# Claims, grades and falsifiers

A claim that cannot be falsified is not a result. This page is generated from
`governance/claims.json`; if the register and the page disagree, the gate fails.

## Grades in force

| Grade | Meaning | Claims |
|---|---|---|
| C0 | an idea | 1 |
| C1 | a design or a document exists | 0 |
| C2 | the maintainers tested it | 6 |
| C3 | somebody outside reproduced it | 0 |
| C4 | a second implementation agrees | 0 |
| C5 | several organisations over time | 0 |

Highest grade in force: **C2**. Claims at C2 or better: 6 of 7. Claims with an outside reproduction: 0.

The grade is per claim. There is no project-level grade, because a project that
grades itself as a whole has stopped measuring anything.

## The claims

| Claim | Status | Grade | Evidence | Last verified |
|---|---|---|---|---|
| CLAIM-001 | SELF_TESTED | C2 | 2 doc(s), 2 test(s) | 2026-12-09 |
| CLAIM-002 | SELF_TESTED | C2 | 1 doc(s), 1 test(s) | 2026-12-09 |
| CLAIM-003 | SELF_TESTED | C2 | 1 doc(s), 2 test(s) | 2026-12-09 |
| CLAIM-004 | SELF_TESTED | C2 | 1 doc(s), 1 test(s) | 2026-12-09 |
| CLAIM-005 | PARTIALLY_VERIFIED | C2 | 2 doc(s), 2 test(s) | 2026-12-09 |
| CLAIM-006 | SELF_TESTED | C2 | 1 doc(s), 1 test(s) | 2026-12-09 |
| CLAIM-007 | NOT_VERIFIED | C0 | none | 2026-12-09 |

## What each claim would take to break

**CLAIM-001** - The verifier rejects a package whose evidence has been altered and exits non-zero, so a caller that gates on the exit code is not let through.

- Breaks when: a package with one altered byte returns 0, or a rejection returns 2, so a gate on the exit code passes a tampered package
- Counterexample: flip one byte inside an evidence file of examples/sample-package and run the CLI
- Reproduce: `python -m pytest tests/test_exit_matrix.py -q`
- Spec or implementation: if the exit table itself maps this case to 0 or 2, the contract is wrong (spec); if the table says 1 and the run says otherwise, the implementation is wrong
- Revision: spec change bumps the exit table and every caller; implementation change is a patch with the failing row kept as a regression test

**CLAIM-002** - The identity binding rules reject a specified class of identity mismatch: an agent identity code that names a binding the resolver does not confirm.

- Breaks when: a mismatch of the documented shape is accepted, or a legitimate match is refused
- Counterexample: swap the subject of two otherwise valid codes and verify
- Reproduce: `python -m pytest tests/test_agent_identity_code.py -q`
- Spec or implementation: if the documented grammar admits the swapped code, the specification is loose; if the grammar forbids it and the code accepts it, the implementation is wrong
- Revision: narrow the grammar or fix the matcher, and add the swapped pair as a fixture

**CLAIM-003** - Two implementations written in different languages compute the same tree digest for the same tree.

- Breaks when: the two implementations disagree on one tree, which means at least one digest is not a function of the tree
- Counterexample: a tree containing a filename that sorts differently under the two languages' default collation
- Reproduce: `python -m pytest tests/test_tree_digest_second_impl.py tests/test_chain_second_impl.py -q`
- Spec or implementation: a disagreement about ordering is a spec gap; a disagreement about bytes is an implementation bug
- Revision: pin the collation in the spec, then re-run both; the disagreeing tree becomes a fixture

**CLAIM-004** - Verification completes with no network access and no DNS, so an air-gapped operator gets the same verdict.

- Breaks when: verification raises, hangs or returns a different verdict when sockets are unavailable
- Counterexample: run the verifier in a namespace with no interfaces
- Reproduce: `python -m pytest tests/test_offline_verify.py -q`
- Spec or implementation: a hidden dependency on the network is an implementation defect, unless the documented scope silently included it, in which case the scope text is wrong
- Revision: remove the dependency or correct the scope, and keep the socket-off run as a test

**CLAIM-005** - The JavaScript verifier reaches the same verdict as the Python verifier on the shared vectors, including the rejection path.

- Breaks when: one implementation accepts what the other rejects on a shared vector, or they exit differently for the same verdict
- Counterexample: a tampered vector where the JS path returns 0 and Python returns 1, which happened once and is recorded as CX-001
- Reproduce: `python -m pytest tests/test_verify_js.py -q`
- Spec or implementation: a verdict difference is a specification ambiguity if the vectors do not pin the case; an exit-code difference with the same verdict is an implementation defect
- Revision: pin the case in the vectors, fix the implementation, keep the vector

**CLAIM-006** - UIBC-Bench reproduces a recorded test result within the published tolerance.

- Breaks when: a re-run on the same machine falls outside the published tolerance without any code change
- Counterexample: two consecutive runs where the second is more than twice the first
- Reproduce: `python tools/perf_bench.py --write`
- Spec or implementation: a load-dependent outlier is an environment problem and belongs in the run record; a systematic shift with unchanged code is a measurement defect
- Revision: widen the tolerance only with a stated reason, or fix the measurement; never rewrite the old reading

**CLAIM-007** - ORB completes a specified task while a LGD authority constraint is in force.

- Breaks when: ORB completes a task while its authority is revoked, or refuses a task its authority permits
- Counterexample: revoke the authority mid-task and observe whether the task continues
- Reproduce: `no command exists yet: nothing in this repository starts an ORB`
- Spec or implementation: cannot be decided until an execution exists; a paper claim here would be unfalsifiable by construction
- Revision: write the deployment harness first, then the claim

## Counterexamples on record

| ID | Claim | Kind | Submitted | Disposition |
|---|---|---|---|---|
| CX-001 | CLAIM-005 | implementation_difference | audit-20261208 | impl_fixed |
| CX-002 | CLAIM-002 | boundary | audit-20261208 | spec_fixed |
| CX-003 | CLAIM-001 | test_gap | audit-20261208 | accepted |
| CX-004 | CLAIM-007 | unsupported_security_claim | audit-20261208 | accepted |
| CX-005 | CLAIM-006 | boundary | audit-20261208 | accepted |

Open: 0 of 5. Every submitted challenge is a row here;
disposing of one requires an analysis that says whether the specification or the
implementation was wrong.

## Reproduction attempts

| ID | Claim | Platform | Language | Organisation | Result |
|---|---|---|---|---|---|
| RP-001 | CLAIM-001 | windows 10.0.19045 | python 3.13.16 | UIBC | success |
| RP-002 | CLAIM-001 | ubuntu-latest | python 3.10 / 3.11 / 3.12 / 3.13 | UIBC | success |
| RP-003 | CLAIM-003 | windows 10.0.19045 | python 3.13.16 + node 22.23.2 | UIBC | success |
| RP-004 | CLAIM-004 | windows 10.0.19045 | python 3.13.16 | UIBC | success |
| RP-005 | CLAIM-005 | windows 10.0.19045 | python 3.13.16 + node 22.23.2 | UIBC | failure |
| RP-006 | CLAIM-006 | windows 10.0.19045 | python 3.13.16 | UIBC | success |
| RP-007 | CLAIM-007 | not applicable | not applicable | UIBC | unreproducible |

Rows: 7. Run by an organisation other than this project: 0. Recorded failures: 1. Unreproducible: 1.

## What this page does not prove

- No outside researcher has submitted a counterexample yet. Every row above was
  submitted by the maintainers, so the intake procedure has never been used by a
  stranger.
- No claim is at C3 or above: nobody outside this project has reproduced anything.
- Independent reviewers: 0. The reviewer column is self-review until
  somebody else signs.
