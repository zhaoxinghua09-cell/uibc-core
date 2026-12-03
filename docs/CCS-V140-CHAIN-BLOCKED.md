# Can a stranger repair a chain negative?

The repair round stated, in prose, that a chain case cannot be repaired without its private key. This turns that into an experiment: for every case that ships a `chain.json`, re-sign **one** receipt with a key generated here, judge the chain, then re-sign **all** of them with one fresh key and judge again.

**6 cases carry a chain; 6 of them stay unrepairable for an outsider.** The corpus contains 0 private key file(s) across 516 files searched, so "we hold no private key" is a counted fact, not an assumption.

| case | receipts | shared key files | re-sign one: untouched verdicts | re-sign all: chain |
|---|---|---|---|---|
| `10a-sequence-gap` | 2 | public-key.b64 | receipt-1.json=RECEIPT_KEY_NOT_BOUND | sequence gap: 0 then 2; prev digest at 1 is 64972f6fd7ef4b0e, the receipt before it digest |
| `10b-prev-hash-mismatch` | 2 | public-key.b64 | receipt-1.json=RECEIPT_KEY_NOT_BOUND | sequence gap: 0 then 2; prev digest at 1 is dbdfa699dc1e229d, the receipt before it digest |
| `10c-trace-id-mismatch` | 2 | public-key.b64 | receipt-1.json=RECEIPT_KEY_NOT_BOUND | sequence gap: 0 then 2; trace_id differ: conformance-v1.4.0-trace, different-trace-id; pre |
| `10d-empty-chain` | 1 | public-key.b64 | - | no predecessor receipt in chain (first sequence 2, expected 0) |
| `10e-prev-hash-unanchored` | 2 | public-key.b64 | receipt-1.json=RECEIPT_KEY_NOT_BOUND | prev digest at 1 is bbbbbbbbbbbbbbbb, the receipt before it digests to 26a998a0ef6dd071 |
| `12a-nonce-replay` | 2 | public-key.b64 | receipt-1.json=RECEIPT_KEY_NOT_BOUND | prev digest at 1 is 42e55e34ad042a50, the receipt before it digests to b7b5a789921c585f |

## How the two attempts compose into the claim

Attempt one moves nothing but the signature and the key file, so it isolates the key-binding coupling: the receipts nobody touched stop being bound. Attempt two holds the key file consistent and re-signs everything, so it isolates the digest pinning: the predecessors `chain.json` pins no longer match. A repair needs a re-signature of the receipt it changed, and each of those routes breaks one of the two couplings - which is the claim. Neither attempt is a full repair; together they rule out both routes a full repair could take.

## The claim this supports

A chain case in this corpus cannot be repaired and re-verified by anyone who is not its author: the case ships one key file for the whole chain and no private key, so either the untouched receipts lose their key binding or the pinned predecessor digests move.

## What would unblock it

the case shipping its private key (then the repair is real), or per-receipt key files with predecessor digests computed over the repaired bytes rather than pinned as constants

## The limit

This measures the cases that ship a `chain.json`. A single-receipt case has no such coupling, which is why 21 repairs in the previous round did get admitted. The two attempts here are ours, run by us - a stranger running the same tool gets the same verdicts, but no third party has run it yet.
