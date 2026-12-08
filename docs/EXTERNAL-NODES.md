# 外部验证节点登记表

> 这张表是 `README` 里 `external verification nodes` 那一行的**唯一出处**。README、`OUTSIDER-RUN.md`
> 和邮件正文里的数字都指向这里；要改数字，先改这张表，再让其他文档引用。
> 只有当**不在我们项目里的人**在自己机器上跑出结果并回传，这一行才加一。
> 我们承诺：失败的那次也记，原样记，不改写成"环境问题"，也不静默重跑到通过为止。

## 怎么登记

一次登记五列，不写评价，不写形容词：

| 日期 | 谁 | 平台 | 结果 | 回传文件 sha256 / 复算依据 |

- **谁**：可以是真名、可以是"anonymous runner #1"。对方不愿意被记录名字时，只写序号与平台（例如 `anonymous runner #1 · macOS 14`）。
- **结果**：原样抄 `external_node_check.py` 输出的一行判词（`CONSISTENT` / `INCONSISTENT`），以及测试的通过/失败/跳过数。不合并成一个"通过率"。
- **sha256**：对方回传的 `external_node_result.json` 的 sha256，这是唯一能证明"回传文件没被我们动过"的东西。
- **没有文件时**：只在报告里的数字能被我们**在指定 commit 上复算并逐项对上**时才记，且必须把复算依据（脚本名 + 复算结论）写在同一行。凑不上就不记。

## 记录

截至 2026-11-20 13:29 +0800，本表 **2 条**。

| 日期 | 谁 | 平台 | 结果 | 回传文件 sha256 / 复算依据 |
|---|---|---|---|---|
| 2026-11-19 | Wang Guigui（Correctover — AI Reliability） | Debian GNU/Linux 13 (trixie)，kernel 5.10.134，容器，uid 1001 无 sudo，无 `pip install` | 复算 `8a95747`：`Ran 605 tests` `OK`，`cross_check.py` **70 checks / 2 mismatches / AGREEMENT: FAIL - SPEC BUG**；随后自取修复分支 `refs/pull/169/head` 复跑：**70 checks / 0 mismatches / PASS** | 无文件回传（邮件正文）。复算依据：`tools/verify_external_node_report.py` 导出 `8a95747` 后同机复跑，`VERDICT: MATCHES THE RECEIPT (605 tests, 2 mismatches)` |
| 2026-11-20 | Iman Schrock（EMILIA Protocol） | macOS 27.2.1 arm64，Python 3.12.14，干净副本，无 `pip install`；commit `8160ac6` | `independent=PASS  reference=PASS(12ms)  probes=3/3 rejected  -> CONSISTENT`（负向探针 `timestamp-without-zone` / `feb29-1900` / `uppercase-uuid` 均 FAIL 如预期） | `24e59eac0df14128259233c1e7060f92c1c66f6cee91b91e0a0bdc25649b85f3`（回传原件 `external-review/EXTERNAL-NODE-002-returned.json`，逐字节校验通过）。我方同 commit 复跑 `CONSISTENT`、3/3，回执 `e0c9c3cb…453f0` |

关于这两条的限制，写在这里而不是脚注：

- **001**：他是本项目同一 W3C 工作组的通信方，**是第三方执行，不是第三方利益**——不是无利害审计者；而且是我们请来的，主动到访的节点比被邀请的更强。详见 [`external-review/EXTERNAL-NODE-001.md`](external-review/EXTERNAL-NODE-001.md)。
- **002**：他是相关规范（EMILIA Protocol）的维护者，运行由我们冷启动邀请；同一天他曾先回过一封拒绝，两小时后自行改口并跑完回传（两封都留在收件箱）。`independent` 只指"两套验证器按规范独立实现"，两套都在本仓、都由本仓写，因此这次**仍是第三方执行，不是第三方作者**；不是安全审计。详见 [`external-review/EXTERNAL-NODE-002.md`](external-review/EXTERNAL-NODE-002.md)。
- **002 加注（2026-11-22，应 Iman Schrock 本人要求）**：上文那一行记录的 run **没有真正调用独立验证器**——当时 `independent_verifier/iverify.py` 没有命令行入口，任何从外部 shell 调用的脚本都会读到退出码 0 并记下 `independent=PASS`，而验证实际未执行。因此该行的 `independent=PASS` **不构成独立评估的证据**，`reference=PASS` 部分成立。已修复于 PR #356（合并 2026-11-21T00:50:18Z，head `2196f9d3`，带 V10 值级规则与入口点）；**引用该 run 时应改为引用 PR #356 之后的修正 run**。原文与回传件保留不动，仅在此加注，以便回溯。


一个节点是一个节点，两个也不是一个样本。

仍然为 0 的三条，继续保持可见：外部文档引用本仓库 **0**、任何团体采纳 **0**、
与本项目无关的人独立复现 **0**。

邀请方式见 [`OUTSIDER-RUN.md`](OUTSIDER-RUN.md)（三分钟，零安装），中文完整说明见
[`EXTERNAL-NODE-KIT.md`](EXTERNAL-NODE-KIT.md)。

## 我们不会做的三件事

1. 不把"我们自己换一台机器跑"算成外部节点。
2. 不把"对方说看起来没问题"算成外部节点——没回传文件、也没复算对上，就没有记录。
3. 不在表里加主观评价（"对方很满意""结果非常好"）。表只回答一个问题：谁、什么时候、跑出了什么。

## 节点分类与九列登记

上面的记录表回答"谁跑出了什么"。执行令六 §3 要的是另一张表：节点**是什么**、由谁负责、能不能持续。
两张表不合并——一张记事件，一张记设施。

### 分类（按 §3 的六类）

| 类型 | 数量 | 是谁 |
|---|---|---|
| 官方维护节点 | 1 | 本项目的 GitHub Actions 与 Pages（`UIBC/uibc-core`、`UIBC/.github`） |
| 独立验证节点 | 2 | 本页记录 001、002，各运行一次 |
| 社区研究节点 | 0 | — |
| 企业私有节点 | 0 | — |
| 测试语料节点 | 0 | — |
| 只读公共查询节点 | 0 | — |

**节点数量不等于信任程度**：上面的 2 是"两个不同组织的两次执行"，不是"两个持续运行的节点"。

### 九列（§3 要求）

我们只填能由自己核实的格子。对方侧的信息（信任锚、数据保存策略、责任渠道）**不能替对方填写**，未提供就写"未登记（须运营方提供）"，
留空比编一个更像合规。

| 节点 | 运营主体 | 软件版本 | 验证器版本 | 支持功能 | 信任锚 | 运行状态 | 最近验证时间 | 数据保存策略 | 责任与联系渠道 |
|---|---|---|---|---|---|---|---|---|---|
| 001 | Correctover — AI Reliability（Wang Guigui） | `8a95747`；修复分支 `refs/pull/169/head` | 同 commit 内 `external_node_check.py` + `cross_check.py` | 全量测试、交叉核对、负向探针 | 未登记（须运营方提供） | 一次性执行，非持续 | 2026-11-19 | 未登记（须运营方提供）；我方仅保存邮件正文摘录 | 邮件（W3C 工作组通信渠道） |
| 002 | EMILIA Protocol（Iman Schrock） | `8160ac6` | 同 commit 内 `external_node_check.py`（`independent_verifier` 当时无 CLI 入口，见上方 2026-11-22 加注） | 验证 + 3 个负向探针 | 未登记（须运营方提供） | 一次性执行，非持续 | 2026-11-20 | 回传件存于本仓 `external-review/`，留存期未定义 | 邮件 |

两格的共性缺口，写在表外而不是每行重复：

- **信任锚**：两行都空。没有信任锚，"这个节点验证过"这句话只对当时那个 commit 有效，不能外推。
- **数据保存策略**：两行都空，我方自己的留存期也**未定义**。
- **运行状态**：两行都是"一次性"。持续运行需要对方有值守与更新机制，本表无法替它承诺。

补齐这三格的唯一方式是把上面这张表连同填写说明发给两位运营方，由他们自己填；我方代填即为伪造。
