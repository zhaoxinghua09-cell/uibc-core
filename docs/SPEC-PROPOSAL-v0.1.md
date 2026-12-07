# UIBC Core Specification — PROPOSAL v0.1（草案）

> 状态：PROPOSED（对应总档案 §35 Protocol 标尺 P0-P1）。本文档是工程摘录的最小可执行子集，
> 不是正式规范。变更遵循 SemVer + 向后兼容原则（行动计划·协议发布规范）。

> **规范用语（2026-12-07 补）**：本文档中的 `MUST` / `MUST NOT` / `SHOULD` / `SHOULD NOT` / `MAY`
> 按 RFC 2119（https://www.rfc-editor.org/rfc/rfc2119 ）与 RFC 8174（https://www.rfc-editor.org/rfc/rfc8174 ）解释。
>
> **本文档的地位**：这是英文 I-D 形态文本 `drafts/draft-zhao-uibc-evidence-chain-00.md` 的中文最小子集摘要，
> 不是规范正文。该 I-D 尚未投递 datatracker、未取得任何标准地位；两份文本都不是已批准规范，
> 读者不应把任何一份当作 approved specification。
>
> `docs/SPEC-MUST-INDEX.md` 只扫 `docs/*.md`，且按生成器 docstring 有意排除 `drafts/`（草案措辞还会变）。
> 因此该表里「SHOULD / MAY 为 0」描述的是本目录语料的现状，不是本协议的约束分级；
> draft 正文已在使用 SHOULD（多后端提交、按目录披露等）。要谈分级，须先定哪份文本是 normative。

## 1. 范围

定义 submission.uibc 包的最小结构、生命周期状态机规则、证据哈希完整性检查、
Evidence Root 计算，以及验证报告的最低披露要求（scope/limitations/checked/not_checked）。

## 2. 包结构（总档案 §22）

```
submission.uibc/
├── manifest.json      封包清单（agent_id、evidence_root、status）
├── identity.json      身份（agent_id/owner/version/status）—— Agent identity ≠ cryptographic key
├── lifecycle.json     事件链（REGISTER 起始，previous_event 链式）
└── evidence/
    ├── index.json     证据索引（type/path/content_hash）
    └── files/         证据文件本体
```

## 3. Canonical Serialization（§13，未决项）

v0.1 采用临时方案：sorted-keys / compact / UTF-8 JSON。
**升级路径**：正式规范必须迁移到 RFC 8785 (JCS) 后才能定稿签名与 Merkle 结构。
在此之前，所有 hash 均视为临时值，算法标识随报告输出。

## 4. Evidence Root（v0.1 临时算法）

```
evidence_root = SHA-256( RFC8785-JCS( sorted( [content_hash_1...content_hash_n] ) ) )  # canonical_json -> RFC 8785 JCS (v0.3.1)
```

## 5. 生命周期状态机（§11）

规则 L1-L7 见 `uibc_core/lifecycle.py` 文档字符串。非法转移 = lifecycle state violation。

## 6. 验证结果（§16/§17）

- 结果集：PASS / FAIL / INCONCLUSIVE
- 报告必须披露：scope、limitations、checked、not_checked
- PASS 的语义："No violation was detected within the observed evidence boundary."

## 7. 明确不做（Non-goals，§26）

不证明：哲学身份、意识、universal trustworthiness；不替代法律/监管；不做行为评估。

---

# v0.2 增补：封签签名（Seal Signature）[PROPOSAL]

> 状态：PROPOSAL（对应总档案 §10/B5 签名决策、§19 Certificate 纪律）。
> 本节为 uibc-core v0.2.0 实现所依据的工作规范，非正式标准。

## 1. 决策记录

| 项 | 决定 | 依据 |
|----|------|------|
| v0.2 签名算法 | HMAC-SHA256（对称） | 纯标准库零依赖；关闭 v0.1 malicious 盲区（攻击者无钥不可重算封签） |
| v0.3 目标算法 | Ed25519（非对称） | 第三方可验证；待 `cryptography` 依赖决策后切换 |
| 签名对象 | canonical({"identity":…, "manifest":…}) | 与证据哈希同一套临时 canonical JSON（RFC 8785 前不视为已批准） |
| 封签存放 | `signatures/seal.json` | carrier 与 semantics 分离（§22） |
| 生命周期事件签名 | 未批准，`event.signature` 保持 None | 规范未定稿前不强制算法（§10） |

## 2. seal.json 结构

```json
{
  "schema": "uibc-core/0.2.0-proposal",
  "algorithm": "HMAC-SHA256",
  "key_id": "<sha256(key) hex —— 单向摘要，可公开>",
  "signed": "identity+manifest",
  "signature": "<base64 HMAC>",
  "created_at": "<UTC>"
}
```

## 3. 验证语义（S6）

- **开放模式**（无钥）：封签存在 → INCONCLUSIVE；不存在 → SKIP（v0.1 兼容）。
- **严格模式**（`--key`）：封签缺失 → FAIL；algorithm 未知 → FAIL；
  key_id ≠ sha256(所给钥) → FAIL（**换钥在此被检出**）；HMAC 不符 → FAIL；
  全部通过 → PASS。

## 4. 已知边界（继承 §17 纪律，逐条声明）

1. 对称签名：验证者必须持钥 → 本版不提供第三方验证。
2. 换钥攻击：攻击者可整体重签 → 仅业主密钥（链外钉扎）可检；
   fixtures/malicious-keyswap 为常设动机案例。
3. Ed25519 + 公钥注册表 = v0.3 目标。
4. 本节不构成 §19 意义上的 Certificate；Certificate 签发体系另行立项。

## 5. 锚定强度：我们到 `anchored`，SCITT 的 receipts / 1F916 的 `witnessed` 要求更高

本节是外审要求补的**差距声明**，不是能力声明。

- 我们目前的锚定链：`seal.json` 签名 → `CORPUS-DIGESTS.txt` → FreeTSA 摘要时间戳（`anchored`）
  → Bitcoin 区块锚（区块高度与 Merkle 根可由公开浏览器复核）。
- 提出"链式见证/witnessed"要求的是 **SCITT 架构（注册表 receipt + 独立 witness）与
  `draft-maintainer-1f916-agent-record-01` 的 `witnessed` 判定**：同一份摘要要有独立第三方联署或
  透明日志包含证明。
- **不要把这套要求挂到 EP-AEC 上**（2026-11-22 更正）：EP-AEC 现行 `-08`（2026-10-04）全文
  检索 `witness` / `transparency log` / `inclusion proof` 均为 **0 次**；它规定的是
  "证据组合 + `SATISFIED/UNSATISFIED` 判定"，其中相关的一条是 `status is required` 时要取**已认证且足够新鲜**的状态快照——那是我方覆盖新鲜度的对标点，不是见证。
- 差距：我们**没有**第二方为同一摘要联署，也没有透明日志的包含证明。因此：
  - 可写：`anchored`（时间存在、区块在链上、任何人可复核）；
  - 不可写：`witnessed`、`independent attestation`、与 SCITT receipt 等价。
- 组合验算：`tools/uibc_to_epaec.py` 的组链适配结果只说明"我们的包能被 EP-AEC 的判定器接收并给出
  预期裁决"，不说明我们满足任何见证要求。
- 若要把 `anchored` 升级为 `witnessed`，需要的是**外部动作**（第二个机构对同一摘要签名或写入
  透明日志），不是代码改动；在此之前，本规范不声称达到该强度。
