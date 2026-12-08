# 采用漏斗：七分钟以内跑通，然后用七级尺子量

> 执行令九落地页。一句话：**五分钟入口上有一处真的断点，本轮把它修了；然后用七级尺子量了 11 项指标，采用层为零。**
>
> ```
> python tools/adoption_report.py
> ```
>
> 今天的输出：`at 试用 or deeper: 0 of 11`、`five-minute items: 7 present, 3 run this round`、`network-effect loops: NO-SIGNAL=5`。

## 一、五分钟入口：先当陌生人走一遍

2026-12-08，新 venv，只照 `QUICKSTART.md` 走，从 PyPI 装当前版本：

| 步骤 | 命令 | 耗时 | 退出码 |
|---|---|---|---|
| 建 venv | `python -m venv` | 10.1s | 0 |
| 装包 | `pip install uibc-core` | 3.5s | 0 |
| 跑演示 | `uibc demo` | 1.8s | 0 |
| 验证原始包 | `uibc verify <parent>/demo` | 0.6s | **0（PASS）** |
| 验证被改包 | `uibc verify <parent>/tampered` | 0.7s | 1（FAIL，正确） |

合计约 **16 秒**，远在五分钟内。但这一行 `0（PASS）` 是本轮改出来的——改之前它是 `1`。

## 二、断在哪：演示留下的那个包已经被改过了

`uibc demo` 的最后两行原来写：

```
Try it yourself: verify <parent>/demo     (no key needed - the seal is public)
                 verify <parent>/forged --pubkey <parent>/owner.key.pub
```

而 `demo` 的第 6 步（"tamper with the evidence behind the owner's back"）**直接改的就是这个包**：它往 `demo/evidence/files/*` 追加了一行，然后验证它、得到 FAIL。于是演示结束时留在磁盘上的 `demo/` 是一个被篡改过的包，而收尾提示让人去验证它并注明"no key needed——封签是公开的"。

陌生人的实际体验：`exit 1`，报告里写着 `Violations were detected within the observed evidence boundary`。**验证器是对的，提示是错的**——在五分钟入口上，这读作"这工具连自己的演示都验不过"。

还有第二处：`QUICKSTART` 写的 `<demo-package-dir>/forged` 与 `<demo-dir>/owner.key.pub` 暗示 `forged/` 在 demo 包目录内。实际 `forged/`、`tampered/`、`owner.key*` 都是 `demo/` 的**同级**，照抄命令会得到 `error: package dir not found`。

## 三、修法：要演示的教训，也要能跑通的收尾

- `uibc_core/cli.py` 的 demo 改为**篡改副本**：`base/tampered` 由 `base/demo` 复制后追加那一行，第 7 步再从 `tampered` 复制出 `forged`（语义完全不变）。
- 收尾打印三个目录和各自应有的判定：`PASS demo`、`FAIL tampered`、`FAIL forged --pubkey owner.key.pub`。
- `QUICKSTART.md`（中英两段）改为照抄那段输出，并明说 `tampered/`、`forged/` 是同级目录。
- 新增 `tests/test_demo_artefacts.py`：五条用例把"收尾提示说的"与"实际验证结果"钉在一起——原始包必须 PASS、被改包必须 FAIL、伪造包只在钉住公钥时 FAIL。

改完实跑：`verify <parent>/demo` → exit **0**，`verify <parent>/tampered` → exit **1**。

**一个必须写下的限制**：PyPI 上的 0.5.8 仍是旧行为。陌生人今天 `pip install uibc-core` 装到的还是会在最后一步撞墙的版本，直到有一次真发布（`CORE-007` 一号两树，卡在需要发起人授权发布）。

## 四、七件件：提供 ≠ 跑通

令九 §2 列了必须提供的七项。本轮区分两件事，只数"跑通"的：

| # | 项 | 文件 | 本轮跑通 |
|---|---|---|---|
| F1 | Quick Start | `QUICKSTART.md` | ✅ 全程实走 |
| F2 | 在线演示 | `verify.html` | ⚠ 页面验证器无头跑通，页面未在浏览器打开 |
| F3 | 本地运行示例 | `docs/ZERO-INSTALL.md` | ✅ venv+pip+demo 实测 |
| F4 | 最小 SDK | `pyproject.toml` | ✅ 干净进程 import + 一次 canonical 调用 |
| F5 | 示例项目 | `examples/` | ✅ `examples/showcase.py` rc=0，0.45s |
| F6 | 常见错误说明 | `docs/EXIT-CODES.md` | ✅ 两个实现的可达码逐条造错 |
| F7 | 一键生成测试报告 | `docs/ONE-COMMAND-AUDIT.md` | ✅ 实跑 rc=0，1.86s，`VERDICT: OK` |

**7 项提供，7 项跑通**（2026-12-08 第二轮实测，`python tools/five_minute_check.py`）。上一轮是 3 项；差额不是文案改的，是四条命令跑出来的。F2 仍是半项：跑的是页面所用的验证模块，页面本身没有在浏览器里打开——这个差别写在 `governance/five-minute.json` 的 `detail.note` 里，并由一条用例钉住。

逐项判据与输出见 `docs/FIVE-MINUTE-EVIDENCE.md`。**注意：7/7 不等于采用。** 跑通的是我们的入口，用的是我们的机器；深度仍停在「访问」。

## 五、七级尺子：11 项指标的真实读数

令九 §10 要求区分注册、访问、下载、试用、集成、生产使用、独立验证。`governance/adoption.json` 逐项记录数值、深度、依据与计数方法，`tools/adoption_report.py` 检查七条规则（A1–A7），其中最关键的一条是：

> **只有下载量或 Star 作依据的指标，深度不得超过「下载」。**

| 指标 | 值 | 深度 |
|---|---|---|
| 独立贡献者数量 | 0 | NONE |
| 独立维护者数量 | 0 | NONE |
| 第三方实现数量 | 0 | NONE |
| 外部验证节点数量 | 2 | 注册 |
| 外部项目集成数量 | 0 | NONE |
| 外部复现的测试报告数量 | 0 | NONE |
| 活跃组织数量 | 0 | NONE |
| 外部问题与 PR 数量 | 0 | NONE |
| 五分钟入口跑通项 | 3 / 7 | 访问 |
| 真实企业试用数量 | 0 | NONE |
| 复用测试资产数量 | 0 | NONE |

计数方法写在同一份 JSON 里，例如"独立贡献者"是提交作者与 issue/PR 作者去重后剔除 bot 与维护者别名：`git log` 里出现的名字是 `Xinghua Zhao` / `Zhao Xinghua` / `Steven Zhao` / `zhaoxinghua09-cell` 与三个 bot；100 条 issue、100 条 PR 的作者全部是同一人。

**外部验证节点 2 个停在「注册」层**，因为它们与本项目的关系未定性（`ECO-002` BLOCKED）——登记了不等于独立。

## 六、触达，不是采用

| 数 | 值 |
|---|---|
| PyPI 下载（24h / 7d / 30d） | 13 / 170 / 2487 |
| GitHub Star / Fork | 11 / 2 |
| 未结 issue+PR | 16 |

月下载 2487 与 Star 11 的比例本身就说明问题：镜像、CI 与自动安装器会把下载量抬起来。令九 §9 明令不得用下载量与 Star 数代替采用，所以这些数字只进"触达"一栏，且 `adoption_report.py` 会用 A3 规则拒绝它们支撑任何采用级结论。

## 七、五个网络效应循环：全部 NO-SIGNAL

| 循环 | 状态 | 判据与读数 |
|---|---|---|
| 开发者↑ → 案例↑ → 基准质量↑ | NO-SIGNAL | 外部提交的测试案例：0 |
| 验证者↑ → 交叉验证↑ → 公信力↑ | NO-SIGNAL | 无关系第三方的交叉验证：0 |
| 企业使用↑ → 真实需求↑ → 工具完善↑ | NO-SIGNAL | 被采纳的企业需求：0 |
| 研究人员↑ → 公开研究↑ → 规范质量↑ | NO-SIGNAL | 外部论文/报告的引用或反驳：0 |
| 第三方实现↑ → 互操作↑ → 采用成本↓ | NO-SIGNAL | 不同作者实现通过同批向量：0 |

`A5` 规则禁止把一个循环标成 `PRESENT` 除非有「集成」及以上的指标支撑它——所以这五个循环不能靠文案转绿。

## 八、其余各节现状

**§4 贡献阶梯（七级）**：文档修复、测试案例、测试向量、SDK/适配器、独立验证器、核心协议、独立工作组——七级都有对应材料（`CONTRIBUTING.md`、`conformance/`、`vectors/`、`adapters/`、`tools/assert_second_impl.py`、`uibc_core/`、`GOVERNANCE.md`），**但七级上都没有出现过维护者以外的人**。

**§5 任务市场**：八字段（问题、技能、工作量、仓库、复现、验收、是否需审批、是否资助）的三条任务已发布为 #797 / #798 / #799，标签 `good first issue`。任务市场从"0 条"变成"3 条"，但**开单的仍是维护者，应单的外部开发者仍是 0**——这两件事分开记。

**§6 第三方实现激励**：无资助、无语言实现矩阵。现有两套验证器同作者，`ecosystem_selfcheck.py` Q5 判 FAIL。

**§7 互操作活动**：0 次。组织活动需要至少两个参与方。

**§8 社区治理**：`GOVERNANCE.md`、`CODE_OF_CONDUCT.md`、`SECURITY.md`、`APPEALS.md` 齐备；8 个工作组 `dormant · members: 0`（`LGD-003`）。

**§11 中立性**：七条里六条可自查且成立（不强制官方实现、不限第三方、不出售通过、不隐藏失败、不以付费为门槛、公开冲突规则）；第七条"不将官方身份等同于独立认证"在 `docs/INVARIANTS.md` 第十条与 `ECOSYSTEM-TRUST.md` 里写明，但**没有命令能判**。

**§12 90 天目标**：第 1–30 天的三件（Quick Start、贡献指南、任务看板）里两件已有、一件（任务看板）没有；第 31–60 天"招募第一批外部贡献者"与第 61–90 天"首次公开互操作活动"都不是一个人能完成的，不列入承诺。

**§13 最终验收七条**：逐条对照——不依赖核心团队独立运行（**否**，只有一个人持有全部凭据）、独立创建测试案例（**否**）、独立实现验证器（**否**）、复现其他组织报告（**否**，只有自家回执）、对规范提出修改（**否**）、参与公开治理（**否**）、持续维护自己的实现（**否**）。**七条全否**，因此按令九自己的判据，UIBC 还没有"从单一项目走向开放生态"。

## 九、未做

- 在线演示（F2）在真实浏览器里打开——本轮只跑了页面所用的验证模块；
- 退出码 4 EXPIRED / 5 REVOKED / 6 ERROR 的夹具（已作为 #797 开出）；
- 任何形式的外部招募——那不是提交能完成的事。