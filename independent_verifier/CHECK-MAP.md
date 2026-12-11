# Independent verifier ↔ reference check mapping (V1–V17 ↔ S0–S20)

Purpose: make the second implementation's coverage auditable check by check,
instead of only comparing the top-level verdict. Agreement on a mapped check
is a spec-determinism signal; an unmapped reference check is a coverage gap
in the independent verifier, not a pass.

Independence note: this verifier is code-independent from `uibc_core` (zero
shared imports, written from the spec) but **not organisationally
independent** — same maintainer, same trust root. See `iverify.py` header.

## Legend

- **full** — the independent check answers the same question as the reference.
- **partial** — covers part of the reference check; listed sub-points are not
  evaluated by the independent verifier.
- **missing** — no corresponding independent check exists.

## Mapping

| Ref | Reference check (`uibc_core.verify`) | Independent | Coverage | Independent-verifier gap |
|---|---|---|---|---|
| S0 | verifier robustness (hostile input must not crash) | — | missing | no robustness harness in the second implementation |
| S1 | package structure: required files + undeclared root/evidence files | V1, V7 | partial | V1 checks required files; V7 checks undeclared root files only. Reference also audits uncommitted files under `evidence/`, structural members under `evidence/`, and auxiliary directories. |
| S2 | identity consistency | V2 | partial | V2 compares `agent_id` across identity/manifest. Reference also checks `principal_type` enum, `policy_hash` shape, `key_custody` enum, and `agent_id` derivation from `logical_agent_id`. |
| S3 | lifecycle state machine + v1.1 semantics | V3 | partial | V3 reimplements L1–L7 chain/state rules. Reference also runs the v1.1 semantic strictness layer (`l_strict`). |
| S4 | evidence integrity: content hash, known type, evidence_id | V4 | partial | V4 recomputes file hashes and checks evidence type. Reference also requires `evidence_id` and rejects duplicate ids. |
| S5 | evidence aggregate root | V5 | full | same order-independent root over recomputed content hashes. |
| S6 | seal signature (HMAC owner / Ed25519 public) | V6 | partial | V6 verifies HMAC with owner key and Ed25519 publicly. **No pinned-public-key comparison**: a key-substituted re-seal verifies against the new key and passes V6 unless a pubkey pin is supplied (see P1-4). |
| S7 | evidence index metadata digest | V8 | full | metadata-only digest over path/type/note/action_digest, sorted. |
| S8 | package checkpoint head (manifest vs on-disk state) | V9 | partial | V9 recomputes the checkpoint head from lifecycle/root/index/count. Reference also distinguishes a log that was trimmed after sealing. |
| S9 | head pinned out-of-band (rollback / older-package substitution) | — | missing | no out-of-band observed-head comparison in the independent verifier; an older fully self-consistent package passes. |
| S10 | attestation closure declared | V17 | partial | V17 requires the six named parts every published valid package declares (model_weights, tokenizer, chat_template, engine_build, decoding, numeric_env) to be present, and every value to be a 64-hex digest. Whether the closure is *complete* for the run it describes - the parts outside those six - is not checkable here. |
| S11 | strict serialization (byte-level: duplicates, raw controls, NaN/Inf) | V13 | partial | V13 rejects a package where any JSON object repeats a member name - the class Python's loader silently collapses - and requires `identity.note_b64` to be canonical padded standard base64. Raw control bytes and NaN/Inf inside JSON numbers are not scanned. |
| S12 | timestamp / identifier strictness (RFC 3339, UUID, whitespace) | V10, V11 | partial | V10 judges `manifest.created_at` and lifecycle `timestamp`/`event_id`; V11 (round 75) judges the evidence index: `created_at` as a bare `…Z` instant that must also be a real calendar date, `evidence_id` as a lowercase UUID and unique, `path` unique and not absolute or escaping, and no padded `type`/`media_type`/`note`. Reference also validates identity fields, `policy_hash` shape and the strict note encoding. |
| S13 | Merkle inclusion proofs | V12 | partial | V12 rebuilds each proof from the leaf (`SHA256(0x00 || file bytes)`) to the declared root (`SHA256(0x01 || left || right)`) and also checks size against proofs/index/manifest count, index coverage and path membership. The gap column is deliberately not enumerated: this rule set was derived from the six S13 mutations in the corpus, not from the reference's full S13 surface, so anything S13 checks beyond a single tree's inclusion proofs is unverified here. |
| S14 | strict base64 | V13 | partial | V13 judges `identity.note_b64` only (padding, alphabet, round trip); base64 anywhere else in the package is not decoded or checked. |
| S15 | anchor event resolution | V15 | partial | V15 folds each anchor's proof from its declared leaf hash to its declared root, rejects non-digest leaves and impossible `anchored_at` instants. Whether that root means anything outside the package - a real log, a real date, a real inclusion - is not verified here: a self-consistent anchor to a root nobody can confirm still passes V15. |
| S16 | external timestamp (RFC 3161) | — | missing | TSA token verification not implemented. |
| S17 | linear receipt chain | V14 | partial | V14 re-hashes each envelope with JCS and compares it to the next entry's `previous_receipt_hash`, requires the first entry to point at the zero hash, requires timestamps not to run backwards, and rejects duplicate receipt ids. A chain that is internally consistent but anchored nowhere is not evidence of anything beyond itself; that anchoring is not checked here. |
| S18 | policy artefact resolution | V16 | partial | V16 requires every cited policy path to exist and hash to its `sha256:` digest. Whether the policy content is one the run was entitled to operate under is a semantic question this rule does not answer. |
| S19 | freshness state (opt-in, first observation INCONCLUSIVE) | — | missing | freshness/head-observation state not implemented. |
| S20 | sealing-key revocation and rotation (verifier-side delta revocation chain; revoked-at-sealing FAIL, no independent pre-revocation timestamp INCONCLUSIVE) | — | missing | no key-lifecycle chain is read at all: a package sealed by a revoked key passes here exactly like a valid one. Reference-only (`docs/KEY-LIFECYCLE-S20.md`, vectors in `conformance/key-lifecycle/`); the JavaScript verifier does not implement it either. |

## Coverage summary

- full: S5, S7
- partial: S1, S2, S3, S4, S6, S8, S10, S11, S12, S13, S14, S15, S17, S18
- missing: S0, S9, S16, S19, S20

The independent verifier currently exercises the core structure/identity/
lifecycle/integrity/root/seal/checkpoint path. The v1.1 semantic, proof,
encoding, anchor, timestamp, receipt, policy, freshness, and sealing-key
revocation/rotation layers are reference-only and must not be reported as independently verified.
