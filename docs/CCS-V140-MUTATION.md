# Mutation: the direction 66/66 cannot see

The 66/66 line is about rejecting what they call bad. This is the other direction: do we reject what they call good, once it stops looking like the file they shipped?

## Signature-neutral mutations - every one of these must still be admitted

| mutation | receipts applied | still admitted | fell out |
|---|---|---|---|
| `key_order_reversed` | 8 | 8 | 0 |
| `nested_keys_reversed` | 8 | 8 | 0 |
| `ints_written_as_floats` | 8 | 8 | 0 |
| `floats_written_as_ints` | 8 | 8 | 0 |
| `file_indented` | 8 | 8 | 0 |
| `non_ascii_escaped` | 8 | 8 | 0 |

**48/48 admitted, 0 false positives.**


## Signature-affecting mutations - right verdict is not enough, the reason must match

| mutation | expected | right reason | wrong reason | admitted |
|---|---|---|---|---|
| `unknown_top_level_field` | `STRUCTURE_INVALID` | 8 | 0 | 0 |
| `latency_bumped_signing_input_stale` | `JCS_MISMATCH` | 5 | 0 | 0 |
| `latency_bumped_signing_input_rewritten` | `SIGNATURE_INVALID` | 5 | 0 | 0 |


## The one real false positive this round found

Before the fix, `ints_written_as_floats` read **0/8**: writing `sequence: 0` as `0.0` was rejected as `sequence: float not in int`, while the JCS bytes - and therefore the signature - were byte-identical, because RFC 8785 serialises `1` and `1.0` the same way. That is a rule rejecting a spelling, not a fault, and it was invisible in the 66/66 count: it only shows on input outside their case list. Both spellings are now one `number` class; the 60 negatives are unchanged at 60/60, and the string/bool cases (`07c-sequence-as-string`, `07c-timestamp-as-boolean`) are still caught, so the widening did not touch what the negatives actually test.

## What this does not answer

No private key is held, so a mutation that moves the signed bytes cannot be re-signed and its correct verdict cannot be observed. Only the families whose JCS output is byte-identical are scored for false positives; the tool re-checks that equality itself and drops any family where the bytes move.

Six positives are the whole admitted set they ship. A family that is clean here is clean on six receipts, not on the input space.

