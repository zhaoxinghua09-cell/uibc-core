# S20 — sealing-key revocation and rotation (F6)

A valid signature by a revoked key used to verify exactly like a valid
signature. S6 checks the signature and that `key_id` matches the recorded
public key; until S20 nothing in `verify()` asked whether that key was still
a key. That was F6, open since the 2026-11-12 red-team audit, with pieces in
adjacent modules and none of them touching a seal.

## Run it

```bash
python3 -m uibc_core.cli verify <package> \
  --key-chain chain.json --key-chain-root <root key_id> \
  --expect-key-chain-head sha256:<head observed elsewhere> \
  --key-chain-max-age-seconds 86400
python3 tools/run_key_lifecycle_conformance.py   # the vectors, end to end
```

`chain.json` is the delta revocation chain this package already reads
(`uibc_core/revocation_delta.py`) — no third format:

```json
{"roots": ["<sha256 hex of a root public key>"],
 "lists": [{"body": {"type": ".../predicate/v2/revocation-list",
                     "listId": "...", "seq": 1, "previous": null,
                     "issuedAt": "2026-11-21T00:00:00Z",
                     "issuerKey": "<b64 raw Ed25519>",
                     "entries": [{"kind": "key", "id": "<seal key_id>",
                                  "revokedAt": "2026-11-20T00:00:00Z",
                                  "reason": "key compromise",
                                  "successor": "<b64 raw Ed25519, key entries only>"}]},
            "sig": "<b64 Ed25519 over the domain-separated JCS body>"}]}
```

The reuse is exact: a delta `key` id is the SHA-256 hex of the raw public key,
and so is a seal's `key_id`. Roots are pinned by the verifier, never read out
of a list. A `key` entry with a `successor` rotates a root; a revoked key is
never a root, in whichever list it was revoked, so naming a revoked key as a
successor does not un-revoke it.

The chain is verifier-side evidence, like S9's pin and S19's state file. A
package cannot be asked to carry the list that revokes it.

## The verdict rule

| case | S20 |
|---|---|
| chain refused — bad signature, signer not a root, rollback, gap, repeated entry | **FAIL**, naming the refusal code |
| chain head is not the head pinned out of band | **FAIL** |
| seal key revoked, and the signed manifest's `created_at` is at or after `revokedAt` | **FAIL** — revoked at sealing, by the package's own signed claim |
| seal key revoked, and a verified RFC 3161 token over `signatures/seal.json` dates the seal before `revokedAt` | **PASS** |
| seal key revoked, anything else | **INCONCLUSIVE — NOT EVALUABLE (HOLD)** |
| chain required but absent, empty, stale past the caller's limit, or dated in the future | **INCONCLUSIVE**, never PASS |
| seal key not revoked in an authenticated, current chain | **PASS** |

The middle case is the whole design. `manifest.created_at` is signed, but it
is signed *by the revoked key*: whoever holds that key can write any date into
a manifest and seal it, so a claimed sealing time before the revocation is a
claim by exactly the party the revocation is about. That cannot be a pass. It
is not a failure either — packages honestly sealed before a key was revoked
exist, and refusing them all would make revocation destroy the archive it
protects. Missing evidence is not a pass, and it is not a violation.

The timestamp must cover `signatures/seal.json`, not the manifest. A token
over the manifest proves the manifest existed then; a revoked key can seal an
old manifest today.

`INCONCLUSIVE` is this verifier's three-valued name for the four-value
NOT EVALUABLE; the detail line says both, so a reader of either vocabulary
gets the same verdict. There is no STALE here: a stale *list* means the
revocation question cannot be judged, which is NOT EVALUABLE, not a once-valid
package grown old.

## What S20 does not establish

- **Authorisation.** S20 says a key is not revoked in this chain, not that it
  was ever authorised to seal for this agent. That is the out-of-band pin
  (`--pubkey` / `--key`, S6). An unrelated key nobody revoked passes S20 and
  should fail a pin.
- **Completeness, unpinned.** A truncated chain is a perfectly valid chain.
  Without `--expect-key-chain-head` a revocation can be hidden by supplying
  an older chain; without an age limit, by supplying a stale one. The PASS
  detail names the chain, seq, `issuedAt` and head it was judged against.
- **Root compromise, and unpinned roots.** Whoever holds a root key can revoke
  anyone and rotate to themselves. Roots also travel in the chain document,
  and a chain authenticates against whatever roots it carries — a fetched
  chain needs `--key-chain-root`, or its supplier chose the roots. Red-teaming
  the first cut found exactly that: an attacker-rooted clean chain passed.
- **Lifecycle tamper-proofing.** F6 was one finding. Closing it does not make
  the lifecycle tamper-proof, and this document does not claim it.
- **The JavaScript verifier** does not implement S20 yet; the checks it covers
  are counted where that count lives, and S20 is Python-only until it does.
- **No external rerun yet.** The vectors are ours, run by us.

Vectors: `conformance/key-lifecycle/` (separate from the 58-case suite,
because S20 needs verifier-side input a package directory cannot carry).
Code: `uibc_core/key_lifecycle.py`, wired into `verify()` after S6.
