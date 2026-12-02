# Receipt-only verification (`uibc_core.receipt_only`)

A receipt whose signature lives in a `<file>.sig` sidecar is a shape we meet
every day and could not previously judge with shipping code: `verify()` takes a
*package* (directory, manifest, evidence root), not a bare receipt. This entry
closes that gap for one narrow case, and it is deliberately narrower than the
package verifier.

```
from uibc_core.receipt_only import verify_detached_receipt
report = verify_detached_receipt("receipt.json")   # reads receipt.json + receipt.json.sig
```

It is read-only: two files in, one dict out, no writes, no network. It does not
call `verify()`, `aee.read_package` or any part of the package path, so nothing
that already ships changes behaviour.

## What it establishes

1. the envelope parses as JSON, with **duplicate member names refused**;
2. the receipt carries a `signed_payload` string;
3. that string parses, and its parsed object **equals the receipt minus the
   payload member** — i.e. the payload is the receipt, not a sibling document;
4. the key embedded in the receipt's `verification` block hashes to the
   fingerprint the receipt declares (or declares none);
5. the sidecar's Ed25519 signature verifies over **the payload string as stored**.

Step 5 is where the two mistakes live that the foreign corpus measured for us:
re-canonicalising before verifying accepts a payload that was never signed, and
demanding a canonical *envelope* rejects receipts their own protocol accepts. So
canonicality of both layers is **reported** (`observations.envelope_is_canonical`,
`observations.payload_is_canonical`) and neither is enforced.

## What it does not establish

The key is the one the receipt names. Anyone can mint a receipt with their own
key and get the strongest verdict this entry has. That is why:

- the success verdict is `SELF_DECLARED_KEY_MATCHES`, never "VALID";
- every report carries `provenance: false` and
  `key_authenticated_by: "public key embedded in the receipt"`, including the
  success path, so a caller cannot lose the caveat by reading only the verdict;
- vouching for a key is the package verifier's job (pinned public key or the
  `--key` path), not this entry's.

## Verdict vocabulary

| verdict | judged? | meaning |
|---|---|---|
| `SELF_DECLARED_KEY_MATCHES` | yes | signature verifies over the stored payload, key self-declared |
| `ENVELOPE_UNPARSEABLE` | no | not JSON, or duplicate member names |
| `NO_PAYLOAD_MEMBER` | no | no `signed_payload` string |
| `PAYLOAD_UNPARSEABLE` | **yes** | the payload member is not JSON — the receipt was tampered at the byte level |
| `PAYLOAD_NOT_BODY` | yes | payload parsed but differs from the rest of the receipt |
| `KEY_BINDING_MISMATCH` | **yes** | the key present does not hash to the declared fingerprint |
| `MISSING_SIGNATURE` | no | no sidecar: obtain evidence, do not conclude |
| `INVALID_SIGNATURE` | yes | sidecar present, 64 bytes, does not verify |

`not_judged` is true for `ENVELOPE_UNPARSEABLE`, `NO_PAYLOAD_MEMBER`,
`MISSING_SIGNATURE` and `KEY_BINDING_MISMATCH`. Note the asymmetry with the
corpus labels: their `ERROR` is our `MISSING_SIGNATURE`, but their two `FAIL`s
are our `PAYLOAD_UNPARSEABLE` and `INVALID_SIGNATURE` — one can be re-fetched,
the other can only be re-signed, and a caller needs to tell them apart.

## How it was validated

- **Their four cases**: `docs/ccs-detached-sig-entry.json` — 4/4 shapes, four
  distinct verdicts, `read_only: true`, `provenance_false_everywhere: true`.
- **Our own gates that their corpus cannot reach** (`tests/test_receipt_only.py`):
  a receipt minted by an arbitrary key still reads self-declared; a lying
  fingerprint stops at `KEY_BINDING_MISMATCH`; a body edited after signing stops
  at `PAYLOAD_NOT_BODY`; a padded payload signed over its canonical form is
  `INVALID_SIGNATURE` (the trap our re-canonicalising alternative would fall
  into); duplicate members are `ENVELOPE_UNPARSEABLE`; a 32-byte signature is
  `INVALID_SIGNATURE`, not `MISSING_SIGNATURE`.

Not tested here: revocation, key rotation, time validity, or any claim about who
holds the key. Those belong to the package path and are out of scope on purpose.
