# 反脆弱：故障分级、隔离与恢复演练

> 本页由 `tools/failure_register.py --write` 生成；改内容请改 `governance/failure-modes.json`，演练读数来自 `governance/drills.json`。

**未解决的 P0：3 / 4**（F-01、F-02、F-03）

演练聚合状态：`INCOMPLETE`（worst-of，PASS 5 / 8）；能力声明：`3` 项标 PASS，`3` 项不主张。

## P0（未解决即禁止相关能力标为完整通过）

| id | 层 | 故障 | 状态 | 由哪次演练核 |
|---|---|---|---|---|
| `F-01` | ORB | ORB 紧急停止未实测：立即停任务 / 暂停执行 / 撤销执行权限 / 隔离异常任务 / 保留日志 / 导出事件 / 授权后恢复，七项均未有执行记录 | `OPEN` | D6 |
| `F-02` | Evidence | 证据被静默覆盖：docs/outsider-rerun-receipt.json 每次 re-seal 都原地重写，旧回执在版本里不留档 | `PARTIAL` | D4 |
| `F-03` | Core | owner.key 无离线副本（CORE-009）：签名密钥只在一处，丢失即无法签发 | `OPEN` | — |
| `F-04` | Bench | 非 PASS 状态被自动升格为 PASS：UNKNOWN / INCOMPLETE / BLOCKED / FAILED 在汇总处被抹平 | `MITIGATED` | D3 |

## 全表

| id | 层 | 级 | 故障 | 隔离措施 | 状态 |
|---|---|---|---|---|---|
| `F-01` | ORB | P0 | ORB 紧急停止未实测：立即停任务 / 暂停执行 / 撤销执行权限 / 隔离异常任务 / 保留日志 / 导出事件 / 授权后恢复，七项均未有执行记录 | §四 要求实测后方可主张；本仓不持有 ORB 部署与凭证，无法执行，故不做任何「已支持」表述 | `OPEN` |
| `F-02` | Evidence | P0 | 证据被静默覆盖：docs/outsider-rerun-receipt.json 每次 re-seal 都原地重写，旧回执在版本里不留档 | 回执与派生页已入 SELF_OUTPUTS，不再参与本仓自身计数；但「保留上一份」仍未做 | `PARTIAL` |
| `F-03` | Core | P0 | owner.key 无离线副本（CORE-009）：签名密钥只在一处，丢失即无法签发 | 发布与站位依赖该密钥；未做离线/多地副本 | `OPEN` |
| `F-04` | Bench | P0 | 非 PASS 状态被自动升格为 PASS：UNKNOWN / INCOMPLETE / BLOCKED / FAILED 在汇总处被抹平 | tools/result_status.py 只提供 worst-of 合并，没有升格参数；drill D3 实测降级 | `MITIGATED` |
| `F-05` | Bench | P1 | 测试向量被篡改而判定照旧通过 | evidence/index.json 的 content_hash 与实测 sha256 比对；drill D2 实测一字节翻转即被发现 | `MITIGATED` |
| `F-06` | Core | P1 | 核心仓库不可访问导致整条链停摆 | 独立副本可完整重建（drill D1 实测）；副本与原件同机同盘 | `PARTIAL` |
| `F-07` | ExternalNode | P1 | 外部验证节点全部失联被当成「没有异议」 | 探针失败时 alive() 为假，不可达记为 UNKNOWN 而非通过（drill D7 实测） | `PARTIAL` |
| `F-08` | Core | P1 | 关键维护者退出后无人能接续发布（单人依赖） | SUCCESSION.md 有接续清单与在册作者记录；实际移交未演练 | `PARTIAL` |
| `F-09` | Core | P1 | 一号两树（CORE-007）：同一版本号对应两份不同的树 | 已冻结 manifest 与树摘要；0.5.8 的演示陷阱仍在 PyPI 上可装 | `OPEN` |
| `F-10` | Evidence | P1 | 发布通道无回滚：坏版本靠发新版盖住，不能撤（drill D8 未验证） | 无回滚脚本、无 yank 流程；本仓无发布权，无法演练 | `OPEN` |
| `F-11` | Evidence | P1 | 站位登记与实际仓库漂移：仓 0.5.9 而发布总账登记 0.5.5，303 小时未重新站位 | standing_check.py 每次运行都报 DRIFT；不自动改写登记 | `OPEN` |
| `F-12` | Bench | P1 | 退出码 4 EXPIRED / 5 REVOKED / 6 ERROR 无夹具，契约未被验证（#797 未结） | 既有 exit_matrix 覆盖 0/1/2/3；4–6 记 UNKNOWN | `OPEN` |
| `F-13` | Core | P2 | 行尾漂移（CRLF/LF）整类未修（#807 未结） | .gitattributes 已钉部分路径；conformance/ 字节不可转 | `OPEN` |
| `F-14` | LGD-Eval | P2 | LGD-Eval 规则异常时未自动暂停相关评估（§三 要求） | 无集成，故无隔离可谈 | `ABSENT` |
| `F-15` | AITB | P2 | AITB 资产损坏未被本仓识别（§三 要求） | AITB 为独立仓库与运行环境，本仓无其资产清单 | `ABSENT` |
| `F-16` | Evidence | P2 | 权限变更无审计记录导出（§七 要求权限变更具备审计记录） | 依赖 GitHub 组织审计日志，未导出、未留存 | `OPEN` |

## 八项演练（§六）

| # | 场景 | 状态 | 检测 | 恢复结果 | 遗留风险 |
|---|---|---|---|---|---|
| D1 | 核心仓库不可访问 | `PASS` | `git ls-remote origin` 退出码 128（非 0 即不可达） | 恢复成功 | 副本身在同一台机器、同一个磁盘：机器丢失时两份一起丢，多地备份仍未做 |
| D2 | 测试向量被篡改 | `PASS` | `evidence/index.json` 的 content_hash 与文件实测 sha256 不符 | 恢复成功 | 只有 evidence/index.json 覆盖到的文件受保护；未被索引引用的文件改了不会被发现 |
| D3 | 关键验证器输出错误 | `PASS` | 把验证器自报的 digest 与 artefact 实测 sha256 比对，不一致即拒 | 恢复成功 | 本仓的 `second-implementation` 仍是同一作者写的第二份代码，不是第二个组织 |
| D4 | 证据存储损坏 | `PASS` | JSON 解析异常；且检测前后文件 sha256 不变（证明没有偷偷重写） | 恢复成功 | 回执本身每次 re-seal 都会被重写（已记入 `SELF_OUTPUTS`），旧回执不在版本里留档 |
| D5 | 关键维护者退出 | `INCOMPLETE` | 文档 SUCCESSION.md 存在且非空：True；记录在册作者 4 人 | 仅文档层面可接续；未做实际移交演练 | `CORE-009 owner.key 无离线副本`、`CORE-010 第二实现需第二个人` 两项 P0/P1 仍在账上 |
| D6 | ORB 权限被撤销 | `UNKNOWN` | 未检测：本仓不持有 ORB 部署与凭证，无法执行撤销 | 未验证 | **§四 要求紧急停止机制必须实测，本仓目前给不出这个实测**；这是本轮最重的一项缺口，不是表单上的勾 |
| D7 | 外部验证节点全部失联 | `PASS` | 探针 `probe('http://127.0.0.1:9/')` → status=0 error='URLError'；`alive()` = False | 降级正确：不可达 ≠ 已验证 | 真实外部节点失联时的重试/告警策略仍未定义；这里只证明了探针不会把失败当成功 |
| D8 | 发布版本存在严重缺陷 | `UNKNOWN` | 未检测：回滚需要一个可回滚的发布通道（yank / 撤 tag / 发补丁版） | 未验证 | 发布流程的回滚能力是 §七 的硬要求；现状是「靠发新版本盖住」，不是回滚 |

## 八项反脆弱指标（§八）

| # | 指标 | 值 | 怎么来的 |
|---|---|---|---|
| A1 | 故障检测时间（中位） | `9 ms` | 已执行演练的 detect_ms 中位数 |
| A2 | 故障恢复时间 | `UNKNOWN` | 演练只记了恢复是否成功，没有记恢复耗时 |
| A3 | 证据丢失事件 | `1` | 一次已知的原地覆盖（F-02），无集中台账故不声称 0 |
| A4 | 未授权操作事件 | `UNKNOWN` | GitHub 组织审计日志未导出（F-16），无法计数 |
| A5 | 测试结果错误传播事件 | `UNKNOWN` | 无事故台账；只能证明 D3 这道闸生效，不能证明历史上没发生过 |
| A6 | 未解决重大风险数量（P0） | `3` | 登记表里 status != MITIGATED 的 P0 条目数 |
| A7 | 恢复演练成功率 | `5 of 8` | drills.json 中 status == PASS 的比例 |
| A8 | 独立复核覆盖率 | `0` | 标准矩阵「有复核人」行数为 0，与本轮同一读数 |

## 能力声明

| id | 能力 | 声明 | 依据 |
|---|---|---|---|
| `C-01` | 篡改过的测试向量不会被判为通过 | `PASS` | drill D2：一字节翻转即被 content_hash 比对发现 |
| `C-02` | 非 PASS 状态不会被自动升格为 PASS | `PASS` | tools/result_status.py 只有 worst-of；drill D3 实测降级 |
| `C-03` | ORB 可紧急停止并撤销执行权限 | `NOT_CLAIMED` | F-01 OPEN：七项操作无一条有执行记录 |
| `C-04` | 证据不可静默覆盖 | `NOT_CLAIMED` | F-02 PARTIAL：回执原地重写，旧版只在 git 历史里 |
| `C-05` | 外部验证节点失联不会被当作有效 | `PASS` | drill D7：探针失败记为 UNKNOWN |
| `C-06` | 发布版本可回滚 | `NOT_CLAIMED` | F-10 OPEN：无发布权，无 yank 流程，drill D8 未能执行 |
