# UIBC Governance Layers — 治理六层规范 v0.1 (PROPOSAL)

Status: PROPOSAL（与 SPEC v0.2 同级，未经独立实现核验前不得宣称 ratified）
Spec version: 0.2.0
Date: 2026-09-18
依据：LGD/UIBC 历史总档案 v0.1.0（§分层表）+ 2026-09-17 路线评审

---

## 0. 定位

LGD 三原则：**有籍（Registry）·有证（Evidence）·有门禁（Gates）**。
当前 uibc-core 已覆盖：身份（Registry/L1-L7）、证据（Evidence Root）、执行（包格式）、
实验（Benchmark fixtures）、攻击（Break UIBC）、验证（Verifier S1-S6）、签名雏形（S6）。

本规范补齐其余六层的**最小可验证语义**。原则：每层只定义「能被 verifier 检查的
最小对象」，不定义流程、不定义机构——与"协议开放、商业在外围"纪律一致。

核心纪律（继承档案）：`Fact ≠ Evidence ≠ Claim ≠ Verification ≠ Trust`。
六层全部只操作 Evidence 及其下，永不直接产出 Trust。

---

## 1. Dispute（争议）——"不同意见怎么办"

**对象**：`dispute.json`（包外文件，指向某个已密封包）

```json
{
  "dispute_id": "d-<uuid>",
  "target_package": "<package fingerprint (SHA-256 of manifest.json)>",
  "target_root": "<被质疑的 evidence_root>",
  "reason_code": "EVIDENCE_DISPUTED | IDENTITY_DISPUTED | PROCESS_DISPUTED",
  "disputer": "<agent_id of the disputing party>",
  "created_at": "<ISO8601>",
  "evidence": ["<dispute 支持证据文件哈希，可空>"]
}
```

**可验证属性**：
- D1 dispute 的 target_root 必须与目标包 manifest 的 evidence_root 一致（防挂错对象）
- D2 dispute 本身不可修改（文件哈希自证：dispute_id = SHA-256(canonical(dispute body))）
- D3 verifier 遇到已登记 dispute 的包 → verify 结果附加 `disputed: true` 标记，**不改变 PASS/FAIL**（争议≠失败，这是与 Revocation 的关键区别）

## 2. Correction（纠错）——"错了怎么办"

**原则**：历史不可篡改，纠错是**追加**，不是覆盖。
**对象**：lifecycle 事件类型 `CORRECTION`（payload 指向被纠正的 event_id）。

**可验证属性**：
- C1 CORRECTION 事件必须引用一个已存在的 event_id（previous_event 链不断）
- C2 被纠正的事件**保留原状**，不允许任何改写（verifier 遇改写即 S4 FAIL）
- C3 同一 event_id 被多次 CORRECTION 合法，按时间序生效

## 3. Revocation（撤销）——"失效怎么办"

**对象**：`revocation.json`（包外，由密钥持有者签发——v0.2 HMAC 语义下= owner）

```json
{
  "revocation_id": "r-<uuid>",
  "target_root": "<被撤销包的 evidence_root>",
  "reason_code": "KEY_COMPROMISED | EVIDENCE_INVALID | OWNER_REQUEST | SUPERSEDED",
  "key_id": "<owner key_id>",
  "signature": "<HMAC(key, canonical(revocation body))>",
  "revoked_at": "<ISO8601>",
  "superseded_by": "<后继包的 evidence_root，仅 SUPERSEDED 必填>",
  "compromised_at": "<ISO8601，KEY_COMPROMISED 可选但强烈建议>"
}
```

**可验证属性**：
- R1 撤销必须可验签（用 key_id 对应的 owner key；无 key 则撤销本身 INCONCLUSIVE）
- R2 撤销是**终态**：被撤销包 verify 附加 `revoked: true`，且门禁（GATE）必须 DENY
- R3 撤销不可被"未撤销"覆盖（v0.1 无撤销的撤销；需纠错时走 CORRECTION 链留痕）
- R4 替承（SUPERSEDED）必须指名后继：缺 `superseded_by` 视为格式错误（MALFORMED → HOLD），且后继不得是自身 `target_root`。替承**不新增门禁处置**——被替承的包依然是 DENY，`superseded_by` 只是把"去哪儿"告诉调用方
- R5 密钥失陷（KEY_COMPROMISED）若带 `compromised_at`，必须是**带时区**的 ISO-8601（无时区的时间无法与另一份撤销的时间比较，判为格式错误）；未带时，只作废本包，不声称作废该密钥更早签过的东西，报告须显式声明这条限制
- R6 `reason_code` 是闭集：不在闭集内的取值判为 MALFORMED（HOLD），不得被当作"未知但可忽略"的注释

**Dispute vs Revocation 的边界**：Dispute=第三方说"我有异议"（标记不阻断）；
Revocation=持有者说"这个作废"（验签后阻断门禁）。

**R4 覆盖缺失不是干净状态（`--require-revocation-coverage`）**：判定器只看得见"递给它的覆盖层"。
默认不给覆盖层时门禁返回 `ALLOW`，因为从没见过撤销文件——这是**描述**，不是**担保**。
要求高保证的调用方加 `--require-revocation-coverage` 后，未给覆盖层即 `HOLD`（exit 3），
理由写明 `revocation coverage absent`，绝不会被读成"没有东西被撤销"。

这条只堵住"缺失被静默当成干净"，**不**证明"确实没有撤销"：要证后者需要签发方给出
带时间窗的"已查、无撤销"签名声明（CRL 形态）。

**R5 覆盖声明（`revocation-coverage.json`）**：持有者签发"{coverage_id, target_root,
issued_at, sequence, no_revocation:true, key_id, algorithm, signature}"，语义是
"截至 issued_at、序号 sequence，我没有对这个包签发过撤销"。判定：

- 先验签，再判新鲜度。签名无效/缺钥 → `HOLD`，绝不读成"没撤销"。
- `--coverage-max-age` 之外 → `HOLD`（`STALE`）。
- `--coverage-state` 记已接受的最大 `sequence`，低序号重放 → `HOLD`（`ROLLBACK`）。
- 有有效撤销时**撤销优先**，覆盖声明不能翻案（`DENY`）。

这条仍是**自证**：同一个持有者既签撤销也签"没撤销"，第三方无法独立确认；也没有
分发通道与传播延迟观测。对外口径只能是"撤销可被可靠阻断、覆盖新鲜度可被检查、
撤销传播未实现"。2026-11-22 四步实测见 `发布前审查证据` 同名记录。

**R6 分发通道（`--coverage-url`）**：覆盖声明可以由持有者发布到 HTTP 端点，判定器
按 URL 拉取（`--coverage-channel-timeout` 控制单次 GET 超时）。判据：

- **拉不到 = `HOLD`**（`coverage UNREACHABLE`，exit 3）。端点不可达是"显眼"，不是
  "干净"，绝不回落成 `ALLOW`。
- 拉到的声明仍走 R5 的全部判据（先验签、再判 `max-age`、再判序号回退）。
- 检测延迟有可测上界：**轮询间隔 + 一次 GET**。本地回环实测（间隔 0.2 s，24 次随机
  相位发布，两次独立运行）：median 69.3 / 136.1 ms、p95 195.0 / 198.2 ms、
  max 198.3 / 201.3 ms；`tools/coverage_latency.py` 可复跑，输出
  `tools/out/coverage_latency.json`。中位数随发布相位浮动，理论量是间隔本身。

这条**只**给出"轮询侧盲窗"的实测上界，不给交付保证：没有推送通知、没有第三方
证明发布方把撤销都发出来了、也没有跨公网的传播数字。要写进对外材料，只能说
"检测延迟以轮询间隔为上界并已实测"，不能说"撤销可实时到达"。

## 4. Accountability（责任）——"谁授权"

**对象**：已存在于 identity.json 的 `owner` 字段 + lifecycle 的 `actor` 字段。
本层 v0.1 不新增对象，只**收紧可验证属性**：

- A1 每个 lifecycle 事件必须携带 actor，且 actor 非空（现有 S1 已查结构，此处升级为语义检查）
- A2 agent 的 `owner` 是该包全部证据的责任主体；verifier 报告必须输出 owner（现有 inspect 已满足）
- A3 密封（submit）行为的 actor 视为 owner 本人（v0.2 HMAC 下由 key 归属保证）

## 5. Continuity（连续性）——"变化后还是不是它"

**原则**（继承档案 + 2026-09-17 讨论）：不回答"是不是同一个 Agent"这个哲学问题，
拆成可分别验证的维度：

| 维度 | 验证语义 |
|---|---|
| Identity Continuity | agent_id 不变（注册即锚定，L1） |
| Memory Continuity | UIBC-MEM 层（G4 任务），迁移前后 Fact/Attribution/Citation/Version 四项 Preservation |
| Capability Continuity | v0.2 不实现，仅预留 `capability` 字段位 |
| Responsibility Continuity | owner 不变；owner 变更 = lifecycle OWNER_TRANSFER 事件（v0.1 预留类型） |
| Lifecycle Continuity | 事件链 previous_event 不断链（现有 S3/S4 已覆盖） |
| Evidence Continuity | evidence_root 重算一致（现有 S5 已覆盖） |

**可验证属性**：Co1 Identity Continuity = agent_id 存在且未撤销；Co2 其余维度各自独立的
验证器在后续版本交付，本规范只锁定维度命名与边界。

## 6. Provenance（来源）——"AI 怎么公正引用"

**对象**：证据条目的 `type` 已含 ACTION/OUTPUT 等。本层新增证据类型约定：

- `PROVENANCE` 类型证据：记录"本包引用的外部来源"（URL/文献/上游包 root）
- P1 PROVENANCE 条目必须含 `source_hash`（引用内容的哈希）与 `source_locator`（可定位描述）
- P2 verifier 不验证外部内容可达性（只验证哈希格式与登记存在）——诚实边界：我们证明"引用了什么"，不证明"引用还对不对"

---

## 7. 与现有 S1-S6 的关系

- S1-S6 全部保持不变；六层是**附加检查**，通过 verifier 报告的 `governance` 字段输出
- 门禁（GATE，任务 G2）执行规则：REVOKED → DENY(exit 2)；DISPUTED → 标记+人工决策
  （不自动 DENY）；其余沿用 verify 结果
- 本规范所有对象格式为 PROPOSAL，G5 独立验证器交叉核验通过后升 DRAFT

## 8. 诚实边界

1. HMAC 对称签名下，Revocation 验签只有 owner 自己能做——第三方无法区分
   "真撤销"与"伪造撤销"，这是 v0.2 已知边界（换钥同理），Ed25519+v0.3 收窄
2. Continuity 六维度中 3 个是占位（Capability/Responsibility/Memory 部分），
   不许在对外文案中宣称"已支持全部连续性验证"
3. Provenance 不做内容真实性判断，永不宣称"来源可信"，只宣称"来源已登记"
