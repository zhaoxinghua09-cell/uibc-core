# ADR-003: Presentation invariants for a verdict a person reads

- Status: Accepted
- Date: 2026-11-29
- Supersedes: nothing
- Scope: presentation only. **Changes no verdict, no exit code, no check order.**
- Related: ADR-001, ADR-002; V30 audit (2026-11-29)

## Context

A 2026-11-29 read-only human-factors audit compared the machine view (`verify`, JSON) with the human view (`explain`, designed to be read). It found the inverse of the usual failure: the machine view carried the qualifier and the readable one dropped it.

| Surface | Said | Did not say |
|---|---|---|
| `verify` | `result_label: PASS(unanchored)`, 8 `limitations`, `checked`/`not_checked`, a bounded `statement` | — |
| `explain` | `result: PASS` | scope, limitations, not_checked, any next step |
| `verify-dir` summary | `1/2 packages PASS` | scope; and it folded an `ERROR` child into a PASS ratio |

Two further findings: the most important warning in the sample package ("LEGACY seal: covers identity+manifest only, lifecycle tampering is not signed") was stored at the tail of one PASS check's `detail` string, where a reader scanning `result` never meets it; and `explain` stopped at "Violations were detected" with no action.

The audit also established the bound this ADR must respect: the verifier does not parse evidence content, and that is what makes it immune to instruction injection in evidence bodies. Any presentation change that starts summarising content would trade that immunity for legibility, so these invariants are restricted to what the report already computes.

## Decision

Four invariants, all in `cli.py`:

1. **No bare `PASS` on any surface a person reads.** Human output prints `result_label`. The WORD `PASS` without its scope may appear only inside a machine-consumed field whose schema defines it as unscoped.
2. **A warning that changes how a PASS must be read is printed before the check list.** Concretely: a legacy seal (`coverage=legacy` in S6) is lifted to a `WARNINGS:` line above the checks. The check detail keeps its wording; nothing is removed.
3. **Every human-facing verdict ends with `not checked:` and `next:`.** `not_checked` comes from the report; `next` is one sentence derived from the pair (`_next_action`), never a recommendation that contradicts the verdict.
4. **A summary consolidates only when the consolidated word is true for every member.** If all passing packages share one label, print that label; if they differ, print the mix (`PASS (1x PASS(anchored), 1x PASS(unanchored)))` instead of one word. A count of `ERROR` children is never presented as a pass or a failure.

## Consequences

- `explain` becomes an interface with an ordering contract, not a convenience dump. Its first screen answers: what is the verdict, how strong is it, what is the risk, what was not checked; its last line answers what to do.
- Machine JSON is unchanged by this ADR: `result`, `result_scope`, `result_label`, `warnings`, exit codes and check order are as ADR-002 left them. Consumers see no diff.
- The `1/2 packages PASS(unanchored)` change touches the outsider receipt, because the receipt hashes the tree. Re-sealing is required and is done in the same commit series; a receipt that described the old tree would be the failure this tool exists to catch.
- The `warnings[]` array in JSON stayed empty for a legacy seal in this ADR. Populating it is a schema change with consumer impact and needs its own ADR plus fixture updates; doing it half-way (a warning in the human view, none in the machine view) is a known inconsistency, recorded here rather than hidden.
  - **Closed 2026-11-29** by `docs/adr/ADR-004-machine-warning-field.md`: `verify` now appends `S6_LEGACY_SEAL_COVERAGE` to `warnings`, and `explain` stops printing it twice. No verdict, scope or exit code changed.

## Alternatives considered

- **Print the scope only in `verify` and tell people to read JSON.** Rejected: the audit's highest-risk finding was that the readable view was the place a procurement reader forms the belief, and JSON is not read there.
- **Colour the FAIL line.** Rejected: the codebase emits no ANSI at all, which is what keeps status legible to screen readers, pipes, and logs. Emphasis belongs in ordering and words.
- **Let `explain` summarise the evidence body.** Rejected: it would end the injection immunity recorded in the 2026-11-29 source-provenance audit, and would make the human view a place where a forged report can be persuasive.
