# Implementation Status

This page records implementations and integrations known to the maintainers;
entries are facts with links, not endorsements. Corrections and additions by
PR.

The first section lists known implementations of the format as equal
entries, in alphabetical order, whoever maintains them. The sections after it
group upstream contributions and independent work by strength of evidence,
strongest first, following the precedent of
[RFC 7942, "Implementation Status"][rfc7942] — a section IETF readers will
recognize. An open pull request is not adoption; it is listed as open. Every
entry was verified by opening its link when it was added; the table in section 0
was checked on 2026-12-03.

[rfc7942]: https://www.rfc-editor.org/rfc/rfc7942

---

## 0. Known implementations

Each row states only what the linked repository itself shows, read at the date
above. Every repository listed is public. A row makes no claim of conformance,
adoption or independence: independence is what sections 2 and 4 record, under
the rule in [Corrections](#corrections). "Vector sets" names the sets the
repository says it runs; "none stated" means its own text names none.

| Name | Language | Maturity | Licence | What the repository shows | Vector sets | URL |
|---|---|---|---|---|---|---|
| agent-action-capsule (Go) | Go | released, Go module v0.26.0 | BSD-3-Clause | implementation in this repository (`go/`) | `vectors/`, per [VECTORS.md](VECTORS.md) | [go/](go/) |
| agent-action-capsule (Python) | Python | released, PyPI 0.19.0 | BSD-3-Clause AND Apache-2.0 | Class-1 verifier, CLI and builders in this repository (`python/`) | `vectors/`, per [VECTORS.md](VECTORS.md) | [python/](python/) |
| agent-action-capsule (Rust) | Rust | released, crates.io 0.15.0 | BSD-3-Clause | implementation in this repository (`rust/`) | `vectors/`, per [VECTORS.md](VECTORS.md) | [rust/](rust/) |
| agent-action-capsule (TypeScript) | TypeScript | released, npm 0.17.1 | BSD-3-Clause | implementation in this repository (`ts/`) | `vectors/`, per [VECTORS.md](VECTORS.md) | [ts/](ts/) |
| capsule-cli (`capsulectl`) | Go | released, GitHub release v0.1.4 | Apache-2.0 | a standalone executable that seals capsules, builds bundles and verifies | none stated | [action-state-group/capsule-cli](https://github.com/action-state-group/capsule-cli) |
| capsule-emit | Python (also Go, TypeScript, Rust) | released, PyPI 0.18.0 | Apache-2.0 | producer: builds and seals capsules from a running agent | its own `test-vectors/` and `commitment-conformance-vectors/` | [action-state-group/capsule-emit](https://github.com/action-state-group/capsule-emit) |
| capsules-plugin | Rust | released, GitHub release v0.1.26 | Apache-2.0 | a Mesh-LLM node plugin whose records follow the capsule format. Disclosure: an Action State Group engineer wrote it, and an editor of this draft is listed as a Mesh-LLM maintainer | its own `vectors/` (sources in `vectors/SOURCES.md`) | [Mesh-LLM/capsules-plugin](https://github.com/Mesh-LLM/capsules-plugin) |
| certisyn-drafts | Python (Go shim) | conformance run, committed | MIT (repository); see its README | runs the constructions of `draft-hillier-scitt-arp` against the Class-1 vector suite and reports agreement and divergence (`conformance/runs/aac_run.txt`) | Class-1 suite, 32 cases, at commit `10342f504b051a24908053465927efdaea3ec2f6` | [Certisyn-Inc/certisyn-drafts](https://github.com/Certisyn-Inc/certisyn-drafts) |
| cigar-aac-demo | JavaScript | demo | Apache-2.0 | builds `-05` capsules (format `"4"`, plain JCS, separate Producer Envelopes) and checks them in the page | none stated | [hashgraph-online/cigar-aac-demo](https://github.com/hashgraph-online/cigar-aac-demo) |
| dps-scitt-decision-layer | Python | interop cases, replayed in its CI | Apache-2.0 | interop cases with the `agent-action-capsule` library (0.16.0), including the COSE forms | its own `interop/aac/` cases (eleven; its CI replays eight on every push to `interop/` and weekly) | [Laurent-Lemonnier/dps-scitt-decision-layer](https://github.com/Laurent-Lemonnier/dps-scitt-decision-layer) |
| emilia-protocol | TypeScript | in a larger codebase | Apache-2.0 | `lib/grace/mobile-grid.ts` builds `-02` capsules (format version 2) and checks their `capsule_id` | none stated | [emiliaprotocol/emilia-protocol](https://github.com/emiliaprotocol/emilia-protocol) |
| evidencebook | Go | pre-release | Apache-2.0 | a local evidence store that seals each record as a capsule | its own sets, per its `VECTORS.md` | [action-state-group/evidencebook](https://github.com/action-state-group/evidencebook) |
| Palimpsests | Python | verification runs, committed | Apache-2.0 | a Class-1 verifier written from the `-05` text (`docs/interop/aac-verification-run-2/`) | `vectors/capsule/` (94 cases) and `provenance-mode-vectors/` at tag `v0.6.0` | [Assault-Consulting/Palimpsests](https://github.com/Assault-Consulting/Palimpsests) |
| plimsoll | Go | example, run in its CI | Apache-2.0 | `examples/capsule/` states each recorded call as a `-05` capsule and checks it with this repository's Go and Python verifiers | none stated | [plimsollmark/plimsoll](https://github.com/plimsollmark/plimsoll) |
| scitt-capsule-anchor | Python | worked example (the repository says it is not adoption) | MIT (stated in its README; no LICENSE file) | a self-constructed capsule in the `-02` format, its `capsule_id` anchored in an on-chain registry | none stated | [giskard09/scitt-capsule-anchor](https://github.com/giskard09/scitt-capsule-anchor) |
| treeship | Rust | partial | Apache-2.0 | `core::jcs` computes `capsule_digest`, SHA-256 over RFC 8785 JCS; nothing is signed with it | none stated | [zerkerlabs/treeship](https://github.com/zerkerlabs/treeship) |

Implementations of the related drafts (CPB, the Checkpointed Local Log, the
composition profile) and users of the substrate libraries are listed on the
project site's
[implementations page](https://agentactioncapsule.org/docs/specifications.html),
not here.

---

## 1. Merged upstream

**[ietf-wg-scitt/examples PR #3](https://github.com/ietf-wg-scitt/examples/pull/3)**
— "Add scitt-cose RFC9162_SHA256 cross-implementation test vectors (v1)".
Merged 2026-06-26 (merge commit `727ee03d`) into the IETF SCITT working
group's shared examples repository. Vendors the `scitt-cose` `RFC9162_SHA256`
test-vector suite byte-identical from `scitt-cose` tag
[`v0.1.1`](https://github.com/action-state-group/scitt-cose/releases/tag/v0.1.1)
(commit `41811d1e`).

**[projnanda/nandatown PR #197](https://github.com/projnanda/nandatown/pull/197)**
— "Trust/Payments layer: verifiable capsule receipts (capsule-emit-nanda) —
rebuild addressing #177". Merged 2026-07-15 (by Skyrider3, a Project NANDA
maintainer, not this project) from `StevenMih:hackathon/capsule-trust` into
`projnanda/nandatown:main` — 20 files changed, +2049/-0 lines. Adds an
installable `capsule-emit-nanda` package under `examples/capsule-emit/`
(`CapsuleEmitTrust` and `StripeCapsuledPayments` plugins, sealing NANDA Town
agent receipts and payments into an Agent Action Capsule ledger, verifiable
by any third party via `agent-action-capsule verify --store`), plus a
`receipt_reputation_capsule` scenario, and wires capsule validation into
NANDA's own `packages/nest-core/nest_core/validators.py` and `scenarios.py`.
Companion **[PR #200](https://github.com/projnanda/nandatown/pull/200)** —
"Trust layer: verifiable capsule receipts with CCF write-receipt anchoring" —
merged the same day (2026-07-15), adding CCF / Azure Confidential Ledger
write-receipt anchoring (offline-verified) on top of the same plugin.
Both supersede earlier, unmerged attempts at the same trust-layer work
by this project — [PR #177](https://github.com/projnanda/nandatown/pull/177),
[#54](https://github.com/projnanda/nandatown/pull/54), and
[#32](https://github.com/projnanda/nandatown/pull/32) (all closed) — PR #197's
title states it is the rebuild addressing #177's reviewer objections, and its
own commit history references reworking #32.

---

## 2. Registry entries by other owners

No third-party-owned registry entry citing this specification could be
independently verified with a working link at the time of writing. (Two
candidates — MachineMandate, VTO — were reviewed and dropped; see the
verification note in this page's originating PR.)

---

## 3. Proposed / in review

**[ietf-wg-scitt/examples PR #4](https://github.com/ietf-wg-scitt/examples/pull/4)**
— "Add two-TS Transparent Statement: Microsoft CCF dev + ASG RFC 9162
SHA-256". Opened 2026-07-20, **open, not merged**.

**[microsoft/scitt-ccf-ledger PR #424](https://github.com/microsoft/scitt-ccf-ledger/pull/424)**
— "Experimental RFC9162_SHA256 receipt support for IETF 126". Opened
2026-07-18, **open, not merged**, authored by achamayou (Amaury Chamayou,
Microsoft, a repository maintainer) — this is a Microsoft maintainer's
experimental PR, not a submission from this project, and its being open is
not a Microsoft adoption claim. It pins the IETF SCITT `valid-es256` and
`fail-tampered-path` example vectors at commit `727ee03d`. That commit is
the exact merge commit of [examples PR #3](#1-merged-upstream) above
(verified by comparing the pinned SHA to the PR's `mergeCommit` field and the
file list of that commit) — so the pinned vectors are, byte-for-byte, the
ones this project contributed in PR #3. The PR's own description states it
verifies the valid example and correctly rejects the tampered inclusion path
using those vectors.

---

## 4. Independent implementations and reviews

**[draft-rampalli-scitt-capsule-provenance-binding-00](https://datatracker.ietf.org/doc/draft-rampalli-scitt-capsule-provenance-binding/)**
— "Binding Per-Action Authorization and Memory Provenance into Agent Action
Capsules", Karthik Rampalli (Glyphzero, Inc.), 5 July 2026, active
Internet-Draft, sole author. Builds on this specification's extension points,
citing `I-D.mih-scitt-agent-action-capsule` sections 5.3 (effect record /
anchoring), 5.4 / 5.4.1 (disposition structure), 8.2, and 13 (extension
namespacing) throughout. Independent of this project — Glyphzero is not
a contributor to this specification.

This is a small, early-stage list. Most drafts and integrations touching this
specification currently involve project contributors directly and are not
listed here as independent; they are visible in the specification's own
Contributors section and in git history.

---

## Corrections

If any entry above is inaccurate, out of date, or missing attribution, open
a PR or an issue against this repository.

No entry may appear in Bucket 2 (registry entries by other owners) or
Bucket 4 (independent implementations) whose owner is an author or
co-author of any ASG draft. Those buckets exist to demonstrate independent,
arm's-length adoption; an author's own registration or citation is not
independent, regardless of how it's worded.
