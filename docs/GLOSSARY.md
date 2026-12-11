# Glossary — terms that may not drift

> Language of this page: **en** (authoritative). 中文版：`docs/GLOSSARY.zh-CN.md`。
> If a translation of this glossary disagrees with this page, this page wins and the
> disagreement is a defect: open the ambiguity report (see `docs/TRANSLATION-POLICY.md`).
>
> Rule for translators: a term in this table keeps its English spelling in code,
> field names and error messages. Only the prose around it is translated. That is
> why the middle column is *one* Chinese term, not a list of options — two Chinese
> names for one concept is how two implementations stop being interoperable.

| term | 中文 | definition |
|---|---|---|
| verdict | 判定 | The three-valued outcome of verification: `PASS`, `FAIL` or `INCONCLUSIVE`. Never a boolean. |
| PASS | 通过 | Verification met every check it could run, and every check it was supposed to run actually ran. |
| FAIL | 不通过 | At least one violation was found. A `FAIL` is evidence, not an opinion. |
| INCONCLUSIVE | 无法判定 | Verification could not complete: missing material, unusable key, unmet precondition. This value is never rewritten to `PASS`. |
| seal | 封签 | The Ed25519 signature over a package's canonicalised manifest plus the evidence root. |
| evidence root | 证据根 | The Merkle-style digest over every evidence file's own digest, recorded in the manifest at seal time. |
| bundle | 导出包 | The export artefact that carries manifests, seals and evidence, and can be imported elsewhere without this toolkit. |
| attestation | 声明 | A signed statement about a subject, made by a party that is not the subject. |
| issuer | 签发方 | The party that signs an attestation. |
| verifier | 复核方 | The party that checks a package or attestation and produces a verdict. |
| relying party | 依赖方 | The party that acts on a verdict. Distinct from the verifier, even when one program does both. |
| principal | 主体 | The acting party on whose behalf an agent does something; the root of a delegation chain. |
| agent | 智能体 | The software acting under a principal's delegation; the subject of a package. |
| scope | 授权范围 | The named actions a delegation permits. Checkable, not a description. |
| delegation chain | 委派链 | A sequence of grants from principal to agent, each narrower than the one before it. |
| revocation | 撤销 | The withdrawal of a key, credential or grant before its stated expiry. |
| revocation list | 撤销列表 | The signed, cumulative record of what has been revoked; read offline, without a callback. |
| transparency log | 透明日志 | An append-only record whose head is published so a third party can prove inclusion later. |
| witness | 见证人 | An independent party that records a log head. Without one, the log proves only that it did not change since it was last read. |
| inclusion proof | 包含证明 | A short path proving one entry is in a log with a given root. |
| assurance | 保障等级 | How much a verdict is worth: which checks ran, with which keys, under whose policy. |
| tamper | 篡改 | Any change to sealed material after sealing. Detected by comparing digests, never by trusting a timestamp. |
| conformance vector | 一致性向量 | A fixed input with a declared expected outcome, so two implementations can disagree out loud. |
| offline | 离线 | Works with no network, no account and no service. The core path is offline by construction, not by configuration. |
| local test mode | 本地测试模式 | The demo and the example dataset: build, seal, verify, tamper, catch — on one machine, in one command. |
| low-resource | 低资源 | Runs in a small memory footprint with no model, no GPU and no database process. |
| authoritative version | 权威版本 | The English page. Translations are derived artefacts and cannot change protocol semantics. |
| ambiguity report | 歧义报告 | The channel for "this translation could mean two different things". Filed as a tracked issue with both readings. |

## What this table does not do

It does not define UIBC's relationship to upstream standards — that is
`docs/TERMINOLOGY.md`, which maps our words to theirs. This page only fixes what
*we* mean, so that a translator cannot accidentally move a boundary.