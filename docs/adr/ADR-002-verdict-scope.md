# ADR-002: The verdict is a pair (result, result_scope)

- Status: Accepted (retroactive record)
- Date: 2026-11-29
- Supersedes: nothing. Records a change that shipped in `2b964bb` (PR #608) **without** this ADR.
- Normative text: `docs/verdict-and-seal-semantics.md`
- Related: ADR-001 (three-valued verdict), ADR-003 (presentation invariants)

## Context

`GOVERNANCE.md` §4 requires that a change to verdict semantics ship with (a) a corpus diff, and (b) a list of affected implementations, and says a spec-only change with no corpus diff is not merged. MB-01 (`result_scope` / `result_label`) changed what a verdict *says*: `PASS` became `PASS(unanchored)` in every surface that opted in. It shipped without either artifact.

This ADR is written after the fact. It records the change and its boundary; it does not retroactively authorize it. Stating that plainly is the point — a governance rule that is waived silently every time it is inconvenient is not a rule.

Why the change was needed: an open-mode run reads the seal's public key out of the package under test. A package whose evidence was rewritten and whose `evidence_root` was recomputed therefore verifies cleanly and reports `PASS` — internal consistency, not provenance. ADR-001 made INCONCLUSIVE reachable at the top level, but a *passing* signature in open mode is not INCONCLUSIVE: all checks really did pass. The missing information is not "did a check fail", it is "how strong is the claim this PASS supports". A single-valued field cannot carry both.

## Decision

The top-level verdict is a pair:

| Field | Values | Meaning |
|---|---|---|
| `result` | `PASS` / `FAIL` / `INCONCLUSIVE` | unchanged, ADR-001 semantics |
| `result_scope` | `unanchored` / `anchored` | what a `PASS` is worth |
| `result_label` | `PASS(unanchored)` / `PASS(anchored)` / `FAIL` / `INCONCLUSIVE` | the printable form of the pair |

Rules:

1. `result_scope` is present only when `result` is `PASS`. `FAIL` and `INCONCLUSIVE` carry no scope — scope describes a positive claim, and adding it elsewhere invites "FAIL(anchored)" as if anchoring could rescue a failure.
2. `unanchored` means the seal verified against a key read from the package under test; `anchored` means the key was supplied out of band (`--pubkey` or `--key`).
3. `result_label` is derived, never stored independently: any reader may recompute it from the pair, and no surface may print a label that disagrees with the pair.
4. `result` stays the field a legacy consumer reads. Adding `result_scope` must not change the meaning of `result` for a v1 consumer: a v1 reader still sees `PASS`, and that is the same PASS it always was — the new field only says how strong it is.

## Consequences

- Every surface that prints a verdict prints the pair or the label: `verify` JSON (`result_scope`, `result_label`), `explain` first line (label), `verify-dir` summary line (label — added in ADR-003).
- A consumer that branches on `result` alone keeps working and keeps its old (over-strong) reading. That is a compatibility choice, not an endorsement: the fix belongs in the consumer, and the label exists so the consumer has something to read.
- `trust_level` and `assurance` remain separate fields describing the package, not the verdict; they are not a second spelling of scope.
- Adding a `witnessed` scope later (transparency-log countersignature) is a change to this ADR, not to `result`.

## Affected implementations (the list §4 asks for)

| Surface | Field | Status |
|---|---|---|
| `uibc_core/verify.py` report dict | `result_scope`, `result_label` | shipped `2b964bb` |
| `uibc_core/cli.py cmd_verify` (JSON) | both | shipped |
| `uibc_core/cli.py cmd_explain` | label on line 1 | added V30 (`daf0824`) |
| `uibc_core/cli.py cmd_verify_dir` summary | label consolidated | added V30 |
| `verify-dir` per-line report (`_report_line`) | label | shipped |
| `docs/verdict-and-seal-semantics.md` | normative text | states the pair |
| `docs/VERDICT-VOCABULARY.json` | vocabulary | unchanged — scope is not a verdict value |

## Corpus diff

The corpus is `conformance/vectors` plus `examples/`. The visible diff of this change: every PASS line gains a parenthetical scope. No vector changes verdict; two change *label* only (`examples/sample-package` and any vector sealed at format v1). `tools/check_field_coverage.py` records the field as covered.

## Alternatives considered

- **Keep one field, add a warning.** Rejected: warnings are a list of notes, and a consumer gating on `verdict` would still read `PASS` with no way to tell the two assurances apart without string-matching a note.
- **Make unanchored a check-level INCONCLUSIVE (S6), leaving the verdict single.** Rejected in ADR-001's terms: S6 does pass in open mode; calling it INCONCLUSIVE would misreport the check to make the summary look cautious, which is the same dishonesty in the other direction.
- **Add a numeric trust score.** Rejected: a number invites averaging across dimensions that are not commensurable, and the OpenSSF Scorecard record (aggregate scores hiding which practices hold, and heuristics that shift under the score) is the standing evidence that this fails in practice.
