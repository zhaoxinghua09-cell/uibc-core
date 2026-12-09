# 跨代兼容：一层、一表、七个实跑场景

本页对应《UIBC 世界级建设计划（十七） 跨代兼容、未来 AI 形态与长期协议演进》。英文主页是 [EVOLUTION.md](EVOLUTION.md)，由 `tools/evolution_gate.py --write` 从 `governance/` 下的记录生成；本页是手写说明，不参与生成。

## 一句话结论

核心不绑定任何一代 AI 框架，靠的不是声明，是**七层抽象各有模块、八个未来适配器如实分级、七个跨代场景真跑**。当前读数：`EVOLUTION OK: 7 layers, 8 adapters, 7 scenarios (PASS 6 / UNKNOWN 1), adapter coverage 1/8, independent implementations 0`。

## 七个抽象层

身份、证据、行为验证、授权与治理、评估、互操作、报告与审计。每一层在 `governance/layers.json` 里必须指向树里真实存在的模块；适配器如果写着 `touches_core: true`（接一个新框架要改核心协议），直接判 gap。这条是为了防住最常见的退化：每来一个新协议就在核心里加一个 if。

## 八个未来适配器，只有一个算"支持"

多 Agent 协议（MCP）是 `IMPLEMENTED_TESTED`——它有测试、有回执 sha256，但回执里的 `independent` 是 **false**，因为我们自己跑的不算外人跑。

其余七个——具身智能、自主软件、企业工作流、可信执行环境、隐私计算、后量子迁移、分布式自治——全部是 `RESEARCH`。执行令第六节自己写了"列入研究不代表已经支持"，这个 gate 就是把这句话变成会红的东西：`RESEARCH` 一旦被标成 `advertised`，判 `RESEARCH_ADVERTISED_AS_SUPPORT`。

后量子密码尤其要说明：本仓没有任何后量子算法实现，也没有做过一次后量子签名迁移实验。登记为研究，`pq_resistant` 全为 false；任何一条写成 true 而没有证据，判 `PQ_CLAIM_WITHOUT_EVIDENCE`。

## 七个跨代场景，六个真跑、一个 UNKNOWN

| 场景 | 结果 | 实跑了什么 |
|---|---|---|
| 旧 Agent 接新验证器 | **UNKNOWN** | 需要另一台真机与另一个组织，我们没跑，写不了 PASS |
| 新 Agent 调旧工具 | PASS | `0.6.0` 回执送到 `0.5.8` 验证器，答 `REFUSE_NEWER`——拒绝，不是默认接受 |
| 不同组织用不同版本 | PASS | `0.5.7` / `0.5.8` / `1.0.0` 三种来件各得明确判定 |
| 密钥算法升级 | PASS | Ed25519 签、轮换到新密钥、旧签名仍可验；SM2 作为第二算法对同一字节签名可验，跨算法冒用被拒 |
| 信任锚迁移 | PASS | 锚从 OTS 迁到 RFC3161，带签名的 supersede 链接；伪造前驱被拒 |
| 历史报告重新验证 | PASS | 0.5.7 时代的报告在当前读法下仍验得过，改一个字（等级 C2→C4）即被拒 |
| 多 Agent 委托链变化 | PASS | 链变长后发起者 / 执行者 / 最终责任主体仍分得开；无签名的跳无法归因 |

`UNKNOWN` 不是失败，也不是通过。执行令第八节列的七个场景里，凡是要"另一个操作系统 / 另一个组织"的，我们没有第三方，就只能写 UNKNOWN 并写明原因。

## 七个指标，算出来而不是填出来

版本兼容率 `1/2`（含 1 条 UNKNOWN）、迁移成功率 `2/2`、历史报告可解释率 `1/1`、适配器覆盖率 `1/8`、已实现适配器 `1`、独立实现 `0`、升级回归 `0`、长期支持版本 `0.5.8`。

`governance/evolution-declared.json` 里抄了一份相同的数；两处不一致，gate 判 `DECLARED_METRIC_DIFFERS`。自报的成功率和不可证伪是一回事。

## 协议演进与密码敏捷

`governance/protocol-versions.json` 每个版本必须写齐七项：差异、兼容性、安全影响、迁移、回滚、历史报告解释方式、停止支持日期。`BREAKING` 版本若缺迁移或缺回滚，判 `BREAKING_WITHOUT_WAY_BACK`。

`governance/crypto-agility.json` 的状态含义是硬约束：`ACTIVE` 可新签、`VERIFY_ONLY` 只验不签、`EXPERIMENTAL` 不得对外、`RETIRED` 仅供历史解释。**无论哪个状态，`historical_verification` 必须为 true**——算法可以退休，旧回执的解释权不能。

## 明确没做

真实跨 OS 回归（需要第二台机器）、跨组织互操作（需要第二个组织）、后量子算法实测、TEE 远程证明、具身智能适配、独立实现（第二实现仍需第二个人）。这些都在 `governance/adapters.json` 的 `next_step` 里写明了下一步，不在页面里写成"进行中"。