# Key-lifecycle conformance vectors (S20, F6)

Does a verifier notice that the key which sealed a package has been revoked,
rotated, forged, or quietly dropped from the chain it was handed?

    python tools/run_key_lifecycle_conformance.py
    python tools/build_key_lifecycle_vectors.py   # rebuild, byte for byte

The runner prints one line per vector and `N/N`, and exits non-zero on any
mismatch of the S20 result, the top-level result, or the recorded detail
substrings. `tests/test_key_lifecycle_s20.py` runs the same vectors under
pytest and adds the red-team cases that do not fit in a directory.

## Why this is not part of the 58-case suite

The main suite in `conformance/cases/` is unchanged, and stays 58 packages.
S20 needs verifier-side chain input -- a delta revocation chain, and
optionally a head pin, an age limit, a requirement that a chain be present,
and the verifier's clock. That is the same shape as S9's out-of-band head pin
and S19's state file, and for the same reason: a package cannot be asked to
carry the list that revokes it. A vector here is therefore a package **plus**
what the verifier holds, recorded in `vectors.json` as `package`, `chain`
(or `null`), and `verify_options`. Folding these into the 58 would either
hide the chain inside the package, where an attacker controls it, or change
what a case in that suite means.

Each package is `06-a-package-sealed-with-ed25519` copied, re-dated in
`manifest.created_at` where the vector needs a date, and re-sealed. No
other check fails or holds on any vector (S7 keeps the INFO it reports on
the source package), so the top-level result is S20's doing.

## The verdict rule, in short

Authoritative text: the module docstring of `uibc_core/key_lifecycle.py`.

| What the verifier holds | S20 |
|---|---|
| Chain refused (bad signature, signer not a root, rollback, gap, repeated entry) | FAIL, naming the refusal |
| Chain head is not the head pinned out of band | FAIL |
| Seal key revoked, signed `manifest.created_at` at or after `revokedAt` | FAIL |
| Seal key revoked, claimed before, and a verified RFC 3161 token over `signatures/seal.json` dates the seal before `revokedAt` | PASS |
| Seal key revoked, anything else | INCONCLUSIVE -- NOT EVALUABLE (HOLD) |
| Chain required but absent, empty, stale past the caller's limit, or future-dated | INCONCLUSIVE, never PASS |
| Seal key not revoked in an authenticated, current chain | PASS |

The middle row is the one worth arguing about. `manifest.created_at` is
signed, but by the revoked key: whoever holds that key can write any date
into a manifest and seal it. So a claimed pre-revocation sealing is a claim
by exactly the party the revocation is about, and it does not pass. It does
not fail either, because packages honestly sealed before a revocation exist
and refusing them all would make revocation destroy the archive it protects.

## Honest limits

- **No RFC 3161 vector in this suite.** A real timestamp token is signed by a
  third party over a digest at a time that party chooses; it cannot be minted
  deterministically, and a token this repository minted for itself would
  prove nothing about the path it claimed to test. That branch is unit-tested
  at `key_lifecycle.judge()` level, where the verified token's `gen_time` is
  an input -- before the revocation passes, at or after it holds. What that
  does *not* cover is a live TSA token travelling through S16 into S20; no
  vector here should be read as covering it.
- **The test keys are published test seeds.** Each is SHA-256 of
  `uibc TEST-ONLY key-lifecycle conformance seed v1: <name>` for `root`,
  `seal`, `successor`, `attacker`, and `unrelated`, derived in
  `tools/build_key_lifecycle_vectors.py`. They are not owner keys and protect
  nothing. Never seal a real package with them.
- **A chain cannot prove its own completeness.** Vector 08 is the truncated
  chain caught by a pin; without `expect_key_chain_head` that same chain is
  simply a valid chain in which the key is not revoked, and without an age
  limit a list nobody refreshed reads the same way. "Not revoked" means not
  revoked in the lists supplied, and the S20 detail names them.
- **The roots travel in the chain document.** A chain authenticates against
  whatever roots it carries, so a chain fetched from an untrusted mirror
  asserts its own roots until the caller pins them (`key_chain_roots=` /
  `--key-chain-root`). No vector here pins roots -- the chains are
  verifier-held -- so that refusal is unit-tested, not vectorised.
- S20 answers "is this seal key revoked in this chain", not "was this key
  ever authorised to seal for this agent". Authorisation is the out-of-band
  `--pubkey` / `--key` pin in S6, and no vector here substitutes for it.

## Vectors

| Vector | S20 | Top level | Why |
|---|---|---|---|
| `01-revoked-at-sealing` | FAIL | FAIL | The seal key was revoked on 2026-11-20 and the signed manifest dates the package 2026-11-25. Revoked at sealing, by the package's own signed claim; no clock of the verifier's is involved. |
| `02-revoked-claimed-before-no-timestamp` | INCONCLUSIVE | INCONCLUSIVE | The manifest claims 2026-11-18, before the 2026-11-20 revocation, and nothing independent dates the sealing. That claim is signed by the revoked key, so it is not a pass; honestly pre-revocation packages exist, so it is not a failure either. HOLD. |
| `03-valid-rotation` | PASS | PASS | The root revokes itself naming a successor, the successor signs the next list -- which only a root in force may do -- and the successor seals the package. Rotation is a chain of signatures, not an announcement. |
| `04-forged-successor-non-root` | FAIL | FAIL | A non-root signs a list revoking the root and naming itself successor, then seals the package. The chain is refused by name; an unauthenticated chain is never read as 'not revoked'. |
| `05-forged-successor-bad-signature` | FAIL | FAIL | The same rotation with the root's public key in the body and the attacker's signature under it. Naming the root is not being the root. |
| `06-rotation-cannot-unrevoke` | FAIL | FAIL | The seal key is revoked in list 1 and named the root's successor in list 2. A revoked key never rejoins the roots, and the earlier entry still stands: a package it seals on 2026-11-25 fails on the 2026-11-20 revocation, not on the promotion. |
| `07-stale-list` | INCONCLUSIVE | INCONCLUSIVE | The seal key is not revoked in a list issued 2026-11-20, judged on 2026-11-26 under a one-day age limit. Not revoked as of then says nothing about since, so HOLD -- and 'now' is recorded in the vector, so the verdict does not depend on the day it is re-run. |
| `08-rollback-truncated-vs-pin` | FAIL | FAIL | The verifier is handed list 1 alone -- perfectly signed, seal key nowhere in it -- while the head it pinned out of band is list 2, the one that revokes the seal key. Truncation is the only way a revocation disappears from a valid-looking chain, and the pin is the only thing that sees it. |
| `09-rollback-internal-seq` | FAIL | FAIL | The chain itself walks backwards: seq 1, seq 2, then seq 1 again. Refused inside the fold, with no pin needed. |
| `10-chain-required-absent` | INCONCLUSIVE | INCONCLUSIVE | No chain, and the caller said one was required. Whether the seal key is revoked cannot be judged, and missing evidence is not a pass. Without the requirement S20 does not run at all and the report lists sealing-key revocation under not_checked -- that absence is unit-tested, because a vector with no S20 result would record nothing. |
| `11-clean-current-chain` | PASS | PASS | An unrelated key is revoked, the list is current under the caller's age limit, and the seal key is not in it. PASS, with the detail naming which lists that 'not revoked' was read from. |
