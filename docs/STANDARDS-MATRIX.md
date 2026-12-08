# 标准追踪矩阵

> 这张表由 `tools/standards_report.py --write` 生成，改表请改 `governance/standards.json`。
> **映射不等于采纳。** 这里没有任何一行说某个标准组织采纳、引用或背书了 UIBC——那样的事没有发生，判器会拒绝出现这些词的行。

读数（2026-12-09）：12 行；已对源核实 8 行；有复核人 0 行；采纳类主张 0 条。

| 等级 | 行数 | 含义 |
|---|---|---|
| `EXTENSION` | 2 | the shape is the same but the encoding or interface differs, so using it in that standard would need an extension |
| `GAP` | 4 | UIBC has nothing for this clause |
| `NOT_VERIFIED` | 6 | no mapping has been made yet; this row records the standard, not a claim |

| 组织 | 行数 |
|---|---|
| IETF | 4 |
| ISO/IEC | 1 |
| ITU-T | 1 |
| LF AI & Data | 1 |
| NIST | 2 |
| W3C | 3 |

## 逐行

### STD-001 · IETF · Supply Chain Integrity, Transparency and Trust (SCITT) Architecture

- 状态：published (RFC 9943; draft-ietf-scitt-architecture-22 expired 2026-04-13)
- 规范版本：`RFC 9943`
- 条款：Signed Statements and Receipts (architecture sections on registration and receipt issuance)
- 等级：`EXTENSION`
- UIBC 现有：A uibc package seals an evidence Merkle root and an Ed25519 signature over the manifest, and verify recomputes both
- 差距：No COSE_Sign1 encoding and no COSE receipt; registration with a transparency service is not implemented
- 实现入口：`uibc_core/verify.py, uibc_core/signing.py`
- 贡献方式：IETF SCITT mailing list, after a CBOR/COSE encoding exists
- 证据：`tests/test_verify_report.py, tools/exit_matrix.py`
- 复核人：unassigned
- 来源：https://www.ietf.org/archive/id/draft-ietf-scitt-architecture-22.txt

### STD-002 · IETF · SCITT Reference APIs (SCRAPI)

- 状态：Internet-Draft, draft-ietf-scitt-scrapi-11, published 2026-06-26, expires 2026-12-28
- 规范版本：`draft-ietf-scitt-scrapi-11`
- 条款：Registration of Signed Statements; issuance and resolution of Receipts
- 等级：`GAP`
- UIBC 现有：None: uibc has no transparency service and no HTTP API for one
- 差距：Whole work item unaddressed; nothing in the repository speaks SCRAPI
- 实现入口：`n/a`
- 贡献方式：none until a service exists; an implementation report would be premature
- 证据：`n/a (nothing to point at)`
- 复核人：unassigned
- 来源：https://www.ietf.org/archive/id/draft-ietf-scitt-scrapi-11.html

### STD-003 · W3C · Verifiable Credentials Data Model 2.0

- 状态：W3C Recommendation, 2025-05-15
- 规范版本：`REC-vc-data-model-2.0-20250515`
- 条款：Core data model: credentials, presentations and the securing mechanism
- 等级：`GAP`
- UIBC 现有：uibc packages carry identity, lifecycle and evidence, but they are not VCs: no @context, no credentialSubject, no proof suite
- 差距：No VC serialization; adopting one would be a new output format, not a rename
- 实现入口：`n/a`
- 贡献方式：none proposed; a VC projection is a design decision, not a patch
- 证据：`n/a (nothing to point at)`
- 复核人：unassigned
- 来源：https://www.w3.org/TR/2025/REC-vc-data-model-2.0-20250515/

### STD-004 · W3C · Verifiable Credentials Data Model 2.1

- 状态：Working Draft, WD-vc-data-model-2.1-20261129
- 规范版本：`WD-vc-data-model-2.1-20261129`
- 条款：not read yet
- 等级：`NOT_VERIFIED`
- UIBC 现有：n/a
- 差距：A moving draft; tracking it now would mean re-reading it every few weeks
- 实现入口：`n/a`
- 贡献方式：watch
- 证据：`n/a`
- 复核人：unassigned
- 来源：https://www.w3.org/TR/2026/WD-vc-data-model-2.1-20261129/

### STD-005 · NIST · AI Risk Management Framework 1.0

- 状态：released 2023-01; NIST states it is being revised as part of the White House AI Action Plan (AIRC page, read 2026-12)
- 规范版本：`NIST AI 100-1`
- 条款：GOVERN / MAP / MEASURE / MANAGE functions
- 等级：`EXTENSION`
- UIBC 现有：governance/tasks.json records every task with a module, a priority, a status and an evidence class; tools/ledger_check.py refuses a VERIFIED task without evidence
- 差距：No subcategory-level crosswalk: nothing maps a task to an AI RMF subcategory id, and MEASURE has no metric family of its own
- 实现入口：`governance/tasks.json, tools/ledger_check.py`
- 贡献方式：a crosswalk document, then a comment; not a submission today
- 证据：`tools/ledger_check.py (VIOLATIONS: 0), docs/ STANDARDS matrix`
- 复核人：unassigned
- 来源：https://www.nist.gov/itl/ai-risk-management-framework

### STD-006 · NIST · AI RMF Generative AI Profile (NIST AI 600-1)

- 状态：published 2024-07-26; 13 risks, more than 400 suggested actions
- 规范版本：`NIST AI 600-1`
- 条款：not read yet (13 risk families, ~400 actions)
- 等级：`NOT_VERIFIED`
- UIBC 现有：n/a
- 差距：Reading 400 actions is a project, not an afternoon; claiming a mapping without reading them would be the exact failure this matrix exists to prevent
- 实现入口：`n/a`
- 贡献方式：read, then map only what a test can point at
- 证据：`n/a`
- 复核人：unassigned
- 来源：https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence

### STD-007 · ISO/IEC · ISO/IEC 42001 AI management system

- 状态：published 2023 (edition 1)
- 规范版本：`ISO/IEC 42001:2023`
- 条款：not read yet (paywalled)
- 等级：`NOT_VERIFIED`
- UIBC 现有：n/a
- 差距：The standard is not freely readable, so no clause-level mapping has been made; nothing here is certified
- 实现入口：`n/a`
- 贡献方式：requires a licensed copy before any mapping claim
- 证据：`n/a`
- 复核人：unassigned

### STD-008 · ITU-T · AI governance and trustworthy AI

- 状态：not pinned to a work item or a clause
- 规范版本：`未确定`
- 条款：not identified
- 等级：`NOT_VERIFIED`
- UIBC 现有：n/a
- 差距：Until a specific recommendation and clause are named, any row here would be a slogan
- 实现入口：`n/a`
- 贡献方式：find the work item and its editor first
- 证据：`n/a`
- 复核人：unassigned

### STD-009 · LF AI & Data · open agent interoperability

- 状态：not pinned to a project or a specification
- 规范版本：`未确定`
- 条款：not identified
- 等级：`NOT_VERIFIED`
- UIBC 现有：n/a
- 差距：Umbrella organisation, no single normative text to map against
- 实现入口：`n/a`
- 贡献方式：identify a project with a written spec
- 证据：`n/a`
- 复核人：unassigned

### STD-010 · IETF · An Agent Action Capsule Profile for SCITT

- 状态：individual Internet-Draft, draft-mih-scitt-agent-action-capsule-00, published 2026-06-13; says a blocked verdict is itself auditor-grade evidence
- 规范版本：`draft-mih-scitt-agent-action-capsule-00`
- 条款：Capsule recorded on every verdict, including refusals
- 等级：`GAP`
- UIBC 现有：uibc records an exit code and a report line for a refused package, but records nothing about an agent action being refused
- 差距：No capsule, no refusal record, no registration; the draft is the closest neighbour to what UIBC claims to do
- 实现入口：`n/a`
- 贡献方式：read the draft, compare field by field, then decide whether a profile is worth writing
- 证据：`n/a (nothing to point at)`
- 复核人：unassigned
- 来源：https://www.ietf.org/archive/id/draft-mih-scitt-agent-action-capsule-00.html

### STD-011 · IETF · SCITT AI-Agent Action Receipts

- 状态：individual Internet-Draft, draft-noa-scitt-ai-agent-receipt-00, published 2026-06-23, Informational
- 规范版本：`draft-noa-scitt-ai-agent-receipt-00`
- 条款：Hash-chaining and completeness: prevHash chain, signed checkpoint, and the admission that a chain alone cannot detect equivocation
- 等级：`GAP`
- UIBC 现有：uibc has a Merkle evidence root and an append-only lifecycle log, but no per-receipt prevHash chain and no checkpoint
- 差距：Equivocation is undetectable in uibc too, and its own docs do not yet say so in this vocabulary
- 实现入口：`n/a`
- 贡献方式：compare the chain model with uibc's lifecycle log; write the difference down before claiming anything
- 证据：`n/a (nothing to point at)`
- 复核人：unassigned
- 来源：https://datatracker.ietf.org/doc/html/draft-noa-scitt-ai-agent-receipt-00

### STD-012 · W3C · DID Core

- 状态：not re-verified this round
- 规范版本：`未确定`
- 条款：not identified
- 等级：`NOT_VERIFIED`
- UIBC 现有：n/a
- 差距：UIBC identities are package-local Ed25519 keys, not DIDs; whether a DID binding is worth anything here is an open question
- 实现入口：`n/a`
- 贡献方式：verify the current recommendation date first, then decide
- 证据：`n/a`
- 复核人：unassigned
