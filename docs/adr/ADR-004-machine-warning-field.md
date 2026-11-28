# ADR-004 — The machine warning field carries what the human view carries

- Status: accepted, 2026-11-29
- Supersedes in part: ADR-003 (`docs/adr/ADR-003-verdict-presentation.md`, Consequences, last bullet)
- Touches: `uibc_core/verify.py` (report assembly), `uibc_core/cli.py` (`cmd_explain` de-duplication)

## Context

ADR-003 lifted a legacy-seal warning into the human view because `verify` kept it inside the S6 `detail` string. It recorded the resulting inconsistency openly: the human view warned, `report["warnings"]` stayed empty. That was the honest choice at the time, because filling the array is a schema change and the receipt would have to be re-sealed anyway.

Recording an inconsistency is not the same as being allowed to keep it. A caller that gates on `report["warnings"]` — which is the documented machine channel, and the reason the code comment at `cli.py` says warnings must not go to stdout — reads "nothing to worry about" on exactly the package about which the human reader is being warned. The two views disagree about the same bytes.

## Decision

1. `verify` appends `{"code": "S6_LEGACY_SEAL_COVERAGE", "detail": ...}` to `warnings` when any S6 check reports `coverage=legacy` for a passing seal.
2. `verify` continues to append `S1_UNCOMMITTED_EVIDENCE` under the same condition as before. The list is now built once, before the report is returned, instead of inline.
3. `cmd_explain` stops printing the S6 warning a second time when `warnings` already carries that code. It keeps its own scan as a fallback for reports built before this ADR, so an older JSON still surfaces the warning to a human.

## What does not change

- `result`, `result_scope`, `result_label`, `exit` codes, check order, check ids, and every other field.
- No new field is added. An existing array that was always empty under this condition now contains one entry.
- The verdict for a legacy-sealed package is still `PASS(unanchored)`. The warning describes coverage, not trust.

## Consequences

- The machine view and the human view now say the same thing about the same package. ADR-003's "known inconsistency" is closed rather than documented.
- A consumer that asserted `warnings == []` for a legacy-sealed PASS will observe one entry. That is the intended behaviour change, and it is the only one: consumers gating on `result` or `exit` see no diff at all.
- The outsider receipt hashes the tree, so this change requires a re-seal in the same commit series.
- Stderr already carried a `warning [S6_LEGACY_SEAL_COVERAGE]` line before this ADR; the JSON field is what makes it checkable without parsing logs.

## Alternatives considered

- **Leave it, cite ADR-003.** Rejected: the audit's own rule is that a documented inconsistency in the machine channel is worse than an undocumented one, because it reads as deliberate.
- **Put the warning in `S6` detail only and teach callers to parse detail strings.** Rejected: string-parsing `detail` is exactly the coupling the schema exists to avoid.
- **Add a new top-level field `coverage_warnings`.** Rejected: a second warning channel is a worse problem than the one being fixed.
