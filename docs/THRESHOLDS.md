# Thresholds with provenance

Muse's outstanding objection on UC30 is one line long: *no threshold rules*. The
easy reply is to sprinkle numbers into judges — 15 days, 0.5, 32 records — and
declare the gap closed. This module exists because that reply is the failure
mode, not the fix.

A number in a judge is an **assertion about the world**. An assertion with no
locatable source is indistinguishable from a preference, and a preference dressed
as a threshold is exactly what an auditor cannot test.

## What a rule has to carry

`Rule(name, metric, op, threshold, citation)` — and the citation has four
mechanical checks, all of which run offline:

1. the locator names a document in the corpus we hold;
2. that document hashes to the digest the rule recorded;
3. the quote appears in the document **verbatim**;
4. the threshold itself appears in the quote.

None of the four asks us to agree with the source. They ask only that the source
exist, be the same bytes it was when the rule was written, and actually say the
number. That is the difference between "we chose 15 days" and "the policy says 15
days, here is the sentence".

## The third value, again

A rule that fails any of the four checks, whose metric is absent, or whose metric
is not a finite number, is **`UNDETERMINED`** — not `PASS`. Composition runs
upward:

- any `FAIL` → `FAIL`;
- otherwise any `UNDETERMINED` → `UNDETERMINED`;
- only all-pass → `PASS`.

An **empty rule set is `UNDETERMINED`**. Vacuous truth is the exact shape of the
hole this module was written to close: a report with no rules must not come out
green.

Strictness is carried by the rule (`<=`, `<`, `>=`, `>`), never inferred from a
habit. `>=` and `>` differ at one point, and that point is where every audit
lands.

## What `tools/run_thresholds.py` measures

| case | this module | habit judge |
| --- | --- | --- |
| five rules, no citation, metric satisfied | 5/5 undetermined, verdict undetermined | 5/5 satisfied |
| value exactly on the line, three rules | 3/3 pass | the same judge written with `>` disagrees 3/3 |
| six rules, metric absent | 6/6 undetermined | 6/6 satisfied |
| metric in four unreadable shapes (`None`, `"n/a"`, `True`, `nan`) | 4/4 undetermined | 2/4 satisfied, the two raising comparisons read as satisfied |
| two rules whose quote drifted from the document | 2/2 undetermined | 2/2 satisfied |
| document digest tampered | undetermined, digest mismatch | satisfied |
| threshold 20 against a quote that says 3 | undetermined, threshold absent from quote | satisfied |
| empty rule set | undetermined | pass |
| boundary sweep, 12 thresholds × 4 operators | agrees with a `>=` judge 24/48 — both strict operators differ | — |

The last line is the one worth keeping: a judge that picks one strictness is
wrong on **half** the boundary cases, and wrong in the direction that matters
(saying pass where the rule says fail).

## What this does not do

- It does not decide whether 15 days is the right cut-off. It decides whether
  anyone said so, in bytes we can still point at.
- A resolved citation can still be a **bad policy**. Provenance is not
  correctness; it is the precondition for arguing about correctness.
- There is still **no operational ledger**: no real de-identified instrument
  records, no external runner, no operator countersignature. The module makes the
  numbers checkable; it does not produce the numbers.
- The corpus is whatever the caller passes. A rule is only as good as the corpus
  it was checked against, and the corpus version belongs in the same commit as
  the rule.
