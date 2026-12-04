# Repairing their negatives: does a sound receipt get in?

Each case they call invalid is repaired by undoing **only** the fault its own name and `expected.json` describe; stale digests are rebuilt from the side files, and every repaired receipt is re-signed with a key generated here. Then our verifier judges the case again. Cases whose repair would need a value the case does not ship - including every chain case, because re-signing one receipt rebinds the chain's single key file - are listed below with that reason rather than scored.

**21 of 21 repairs admitted.** 39 cases were not repaired, each with the reason the case itself gives.

| group | repaired | admitted |
|---|---|---|
| 04 | 1 | 1 |
| 05 | 3 | 3 |
| 07 | 6 | 6 |
| 08 | 4 | 4 |
| 09 | 3 | 3 |
| 11 | 3 | 3 |
| 12 | 1 | 1 |

## Not repaired, and why

- `05d-verdict-response-inconsistency` - repairing means deciding which of the two contradicting fields is wrong, and the case does not say
- `06d-behavior-wrong-l1-digest` - the expected digest belongs to a linked L1 receipt that is not shipped with this case
- `07a-missing-action` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-args_digest` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-audience` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-config_hash` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-deployment_mode` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-expires_at` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-issued_at` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-issuer` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-latency_us` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-max_clock_skew` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-nonce` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-params_hash` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-public_key` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-public_key_fingerprint` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-receipt_version` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-request_hash` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-response_hash` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-rule_summary` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-rule_version` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-runtime_context_hash` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-sequence` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-signature` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-signing_algorithm` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-timestamp` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-tool` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-tool_call_id` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-trace_id` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-verdict` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-verified_at` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `07a-missing-verifier_source_class` - one required field is absent and its original value is not shipped, so any value we invented would be a new receipt, not a repair
- `08e-verified-after-expiry` - `verified_at` and `timestamp` agree with each other and both sit 30 days past `expires_at`, so no single-field edit satisfies the skew rule and the expiry rule at once
- `10a-sequence-gap` - a chain repair means re-signing a receipt; the case ships no private key, and a new key replaces the shared public-key.b64 for the whole chain, which unbinds the receipt we did not touch
- `10b-prev-hash-mismatch` - the shipped `expected_prev_digests` disagree with the receipts' own bytes, so rebuilding the chain would require choosing which half of the case to believe
- `10c-trace-id-mismatch` - same as 10a: one shared public-key.b64 for the chain, one re-signature, no untouched neighbour
- `10d-empty-chain` - the case declares `expects_predecessor` with a single receipt; repairing it means adding a receipt that is not in the case
- `10e-prev-hash-unanchored` - the expected predecessor is named but the receipt it points to is not shipped
- `12a-nonce-replay` - same as 10a: making the second nonce unique is a re-signature of receipt-2 in a chain that shares one public-key.b64

## What the signature in these repairs is

each repaired receipt is signed with an Ed25519 key generated by this tool; its inline public_key, the shipped public-key.b64, the fingerprint (and the copy inside config-envelope.json) and the signing-input are rewritten to match. So a repaired case tests our semantic rules plus a genuine signature check - but it is our signature, not their signer's.

## The limit

A refusal here is not automatically a defect: the repair may be the wrong repair. The value of the number is that every refusal has to be explained in the case's own terms instead of being counted as a win or a gap. And most of their structure negatives ship no original value to restore, so this measures only the negatives where a repair is possible.
