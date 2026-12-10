# 独立验证者网络与全球信任治理（中文页）

英文页（生成件）：[VERIFIER-NETWORK.md](VERIFIER-NETWORK.md)。判器：`python tools/verifier_gate.py --check`。
数据：`governance/verifier-network.json`。实跑记录：`governance/verifier-probe.json`。

执行令第十九条最后一句是全部设计的约束：**UIBC 的可信度不能由 UIBC 自己宣布**。

## 一、现在的真话

```
TRUST OK: 1 participant(s), 1 record(s), 0 node(s) (0 independent),
          external reproduction UNDEFINED, accepted=FALSE,
          network_established=FALSE, 5 open finding(s)
```

四个数说明了全部：

- **参与者 1**：仓库维护者本人，`independence: NOT_INDEPENDENT`。
- **记录 1**：同操作者的一次干跑，`dry_run: true`。
- **节点 0**：没有外部节点。
- **network_established = FALSE**：不是"正在推进"，是**尚未建立**。

结构检查（`ok: true`）与网络成立（`FALSE`）是两件事，判器把它们分开打印，因为把
"格式合规"说成"网络已建立"正是这一条令要防的事。

## 二、四角色与"官方不得自动独立"

`ROLES = implementer / verifier / researcher / governance_participant`。角色之外的人写
`INDEPENDENT` 不算数：只要 `affiliation` 等于官方组织，判器直接出
`OFFICIAL_CANNOT_BE_INDEPENDENT`。这条不是文案，是一条测试。

## 三、八项记录，缺一项就不是证据

验证者身份、组织关系、验证器版本、代码来源、协议版本、测试向量及版本、原始运行结果、
失败与异常、复核记录、利益冲突声明（列表里前八项为令面要求，复核与利益冲突是令面
"必须记录"的另外两条）。

三条硬约束：

1. `failures` 可以是空列表，但**必须出现**——没写等于没报告。
2. `raw_result` 指向的文件必须真实存在；写成内联字典则必须带 `sha256`。
3. 干跑（`dry_run: true`）必须自认 `NOT_INDEPENDENT`，否则判 `DRY_RUN_CLAIMED_INDEPENDENT`。

## 四、反官方特权：等级看不见说话人

`grade()` 只吃记录内容，不接收 `source`。`source_blind()` 会把 `source` 换成
official / third_party / anonymous / 空 / None 各重算一次，有任何一次不同就返回 False。
这条既有单元测试，也有一次"故意写坏的 grade"被抓住的测试（monkeypatch 注入读 source
的实现，断言 `source_blind` 返回 False）。

令 §四.4 与 §四.5 因此不是承诺，是一个每次跑都会执行的不变式。

## 五、节点数不是独立性

一个节点要算独立，必须同时满足：控制关系不是官方、代码来源不是官方仓、最近一次运行
有记录。缺一条就分别是 `NODE_CONTROLLED_BY_OFFICIAL`、`NODE_RUNS_OFFICIAL_CODE`、
`NODE_NEVER_RAN`。一百个节点归一个控制者，仍然是一个节点——指标里 `node_count` 与
`independent_node_count` 分开列，就是为了不让人拿前者当后者。

## 六、争议七步：没有复现就没有裁定

`filed → evidence_registered → reviewer_assigned → reproduced → basis_published →
minority_kept → rules_revised`，顺序按记录先后与令面步序比对；出现"复现早于提交"判
`DISPUTE_STEP_OUT_OF_ORDER`；在 `reproduced` 之前给 `UPHELD/OVERTURNED/PARTIAL` 判
`RULING_WITHOUT_REPRODUCTION`；发布了裁定依据却没有 `minority` 字段判
`MINORITY_OPINION_FIELD_MISSING`。

本轮争议 0 例，因此这些分支只有测试在跑，没有真实案例。写清楚：**这是未被使用过的流程**。

## 七、六权分离：现在是 6/6 归一人

协议维护、测试规则维护、测试执行、证据审核、发布批准、争议裁决——六项全部由
`UIBC maintainers` 持有。判器输出 `SINGLE_SUBJECT_CONTROL` 与
`ADJUDICATION_BY_OFFICIAL`。

处理方式不是改松判据，而是登记为 **OPEN finding**：写明 owner（发起人）与下一步
（任命至少一名与实现无关系的复核者，移交证据审核与争议裁决）。`split_exceptions` 只
接受 `status: OPEN`；写 `RESOLVED` 而无证据的，缺口原样留在 gaps 里。

这也是本页最重要的一句话：**结构绿、成立红、权力仍未分**。

## 八、八项全球指标（算出来的，不是报出来的）

独立实现数、独立组织数、外部复现成功率、独立发现问题数、争议处理周期、利益冲突披露率、
官方与第三方结果差异、已修复与未解决数。分母为 0 的一律 `UNDEFINED`：

| 指标 | 值 |
|---|---|
| 独立实现 | 0 |
| 独立组织 | 0 |
| 外部复现成功率 | `UNDEFINED` |
| 独立发现问题 | 0 |
| 争议处理周期 | `UNDEFINED` |
| 利益冲突披露率 | `UNDEFINED` |
| 官方与第三方差异 | `UNDEFINED` |
| 已修复 / 未解决 | 0 / 0 |

`UNDEFINED` 不是 0.0：0/0 是未知，写成 0.0 就是把"没人做过"说成"做了但都失败"。

## 九、这一轮真正跑过的唯一一件事

`tools/verifier_probe.py`：`git archive HEAD` 到临时目录（无 `.git`、无缓存），在那里
跑已发布的 `tools/five_minute_check.py`。

```
PROBE OK: rc=0 files=3124 export=96d10b868a9d
```

它证明的是"只靠文件就能跑通快速开始"，**不证明**任何外部组织跑过。记录里
`independence: NOT_INDEPENDENT`、`dry_run: true`、`operator: audit-20261208 (same
operator as the authors)`，并且不进入外部复现率的分母。

## 十、验收（令 §九）为什么 accepted = FALSE

四项能力——独立运行、复核、质疑、公开报告——要求 `by_external: true` 且证据路径存在。
现在四项全是 `false`：运行是我们在跑、复核是 `outsider_rerun`（同操作者干跑）、质疑
通道存在但没有外部反例、报告看板由本项目发布。

这四项登记为 OPEN finding，归属发起人。**只有当外部组织能够独立运行、复核、质疑并公开
报告，而且本项目能够透明处理不利结果时，才能说独立验证网络建立了。** 现在没有。