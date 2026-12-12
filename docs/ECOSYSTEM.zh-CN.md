# 协议经济学、公共利益与生态长期激励

> 本页是 `docs/ECOSYSTEM.md` 的中文副页。英文页由 `tools/econ_gate.py` 生成，逐字对应读数；
> 本页解释这些读数在讲什么，以及哪里不能拿来当保证。

> 结构覆盖：100%（英文源 8 节，本页 9 节；按二级/三级标题计，不按语义计，见 `docs/I18N-DRIFT.md`）。

## 一句话

令二十五问的是"这生态能不能不靠一个人、一家公司、一笔钱活下去"。这类问题最容易用一份政策文件回答，
而政策文件和愿望在机器眼里没有区别。所以这一轮同样只落一件事：**能被机器反驳的说法**。

当前读数：**`ECON PARTIAL: 7 MET / 2 PARTIAL / 2 NOT_MET`（11 条判据、9 项指标）**。

## 公共核心与商业边界

六项公共核心逐个对到仓库里的路径（判据 `PUBLIC_CORE_OPEN`）：规范草案 `docs/SPEC-PROPOSAL-v0.1.md`、
基础向量 `vectors`、参考验证器 `uibc_core/verify.py`、基础一致性测试 `tests`、公开问题与安全公告 `SECURITY.md`、
基础互操作登记表 `INTEROP-REGISTRY.md`。六项全在，代码 Apache-2.0、文本 CC BY 4.0——**许可不是写的，是从 `LICENSE` 与
`LICENSE-TEXT` 里读出来的**，改一个字都会让判据 `LICENSE_LOCKED` 翻转。

商业侧只允许存在五类（企业部署、高级风险分析、私有测试环境、企业审计报告、定制适配与长期支持），
但页面把它们列出来是为了让"没有卖"这件事可见：本项目一项都没卖，也不需要买任何一项才能验证。

八条贡献入口（判据 `CONTRIBUTION_CHANNELS`）也逐条对到真实存在的入口：文档、向量、独立实现、安全研究、
互操作适配、社区维护、研究成果、企业试点——八条全在，外部用了 0 次。

## "验证买不到"是怎么被检查的

不是写"我们绝不收费"，而是扫**决定判决的那四个模块**（`uibc_core/verify.py`/`uibc_core/chain.py`/`uibc_core/canonical.py`/`uibc_core/cli.py`），
这是判据 `NO_PAYWALL_VERIFICATION` 的全部内容：

- 付款词汇（payment / purchase / subscription / paywall …）命中 0 次；
- 网络导入（socket / urllib / http / ssl …）命中 0 次；
- `pyproject.toml` 声明运行时依赖为空列表。

含义要说清：出判决这条路上没有可以拉的杠杆——没有账户、没有服务器、没有许可码。它不能证明
"将来也绝不会有人加一个"，只能证明"今天这棵树里没有"。

一个真实的坑：扫描最初把 `entitlement` 也算成付款词，于是 `cli.py` 里四处"委托链中的授权"被判成
"收费闸门"。这种假阳性最危险的地方不是误报，而是**它会让后来的人去改代码把扫描器哄安静**。所以这个词
被明确排除，并在测试里钉住理由。

## 公平竞争：六条规则现在都由机器回答

| 规则 | 状态 | 靠什么 |
|---|---|---|
| `same-standard-regardless-of-relationship` 不因关系改变测试标准 | MET | 判决路径读的是产物，不是提交者 |
| `no-purchase-of-a-pass` 不以购买换通过 | MET | 判决模块静态扫描 0 命中 |
| `certification-not-for-sale` 不出售认证结果 | MET | 扫 734 份文档：89 份提到证书，**没有一份给证书定价**；判决模块不 import 任何支付或网络路径 |
| `unfavourable-results-not-hidden` 不隐藏不利结果 | MET | 21 个 workflow 里没有未被登记为"有人看着"的 `continue-on-error`、没有 `\|\| true`、没有 `--exit-zero`；已提交的报告里有 10 行非 MET |
| `ranking-is-not-verification` 不以排名代替独立验证 | MET | 对标板用同一套规则给我们和 41 个仓库打分 |
| `conflicts-declared` 公开利益冲突 | MET | `governance/conflicts.json` 点名谁给谁打分 |

表里第一列同时写规则 id 和中文说法：判据 `FAIR_COMPETITION` 认的是 id，读者认的是中文；只留中文，
读这一页的人没法把一句话对回闸门里那一行。

**这一条不是写出来的，是改出来的。** 加上"不隐藏不利结果"的机器检查后，第一次跑就抓到三处真的：

1. `ci.yml` 里 `git config ... || true`——一条永远不可能失败的检查；
2. 同一文件里 `pytest --collect-only ... || true` 与 `grep -c ... || true`——**收集失败会打印堆栈，然后这一步照样往下走**；
3. `security-baseline.yml` 的 zizmor 一直是 advisory，但产物从没离开过 runner——不是"看得见告警"，是"没人看告警"。

前两条直接删掉 `|| true`；第三条保留 advisory，但加了一步 `if: always()` 把整份日志写进 job summary，并在 `governance/econ/swallow-allowlist.json` 里登记"哪一步看着它"。**放行必须点名有人看着，删了那个观察者，闸门自己会红（H5）；登记了却不再 swallow，也会红（H6）。**

扫描器自己也有两次假阳性，都记下来了：第一版用单字词（`payment` / `付费`），结果命中的是我们自己写的"不以付费为门槛"和"ISO 正文付费"；改成短语（`certificate fee` / `认证费`）后归零，且**反引号里的词算提及、不算要约**——否则写这份说明本身就会把自己判红。**一个会把政策原句判成违规的扫描器，最终教人删政策。**

## 九项指标：没有数据的不写 0，自己写的数不冒充审计

| 指标 | 值 | 状态 |
|---|---|---|
| `unofficial-contributor-share` 非官方贡献者比例 | 0% | 实测（台账 1 人） |
| `independent-maintainers` 独立维护者数量 | 1 | 实测 |
| `third-party-implementations` 第三方实现数量 | 1 | 实测（互操作登记表） |
| `public-test-asset-growth` 公共测试资产 | 5 | 实测（`vectors/*.json`） |
| `issue-handling-efficiency` 问题处理效率 | 0% | 实测（快照 `as_of=2026-12-12`：13 个 issue，**0 个曾有作者以外的人回复**） |
| `funding-transparency` 资助透明度 | 0 | **NONE**（没有任何资助记录） |
| `maintenance-concentration` 维护集中度 | 99% | 实测（台账最忙作者占比） |
| `external-participants` 外部参与者 | 0 | 实测（`governance/participation/ledger.json`：每行要有一份收据，闸门逐字节重算 sha256） |
| `commercial-support-of-core` 商业收入对核心的支持 | 0 | **DECLARED**（自述，`governance/econ/commercial.json`，`audited=false`） |

"问题处理效率"这一格原来写 UNKNOWN，理由是闸门不做 API 调用。现在它仍然是**离线读数**，但不再是空格：
判据 `ECOSYSTEM_METRICS` 现在数的是"9 项里有几项带着一个来自已提交文件的数"——今天 7 项，1 项 NONE，1 项 DECLARED，0 项 UNKNOWN。
**这一段的数字是算出来的，不是抄来的**：上一版把"两项 UNKNOWN、一项 NONE"写死在句子里，和把"4 of 6"写死在验收行里是同一个毛病——数字跟不上它自己的数据。
`tools/issue_stats.py --fetch --write` 抓一次快照存进 `governance/econ/issues.json`，闸门只读这份带日期的文件，
**超过 180 天自动退回 UNKNOWN**——一个没人刷新的数字是历史，不是测量。

读数本身不好看，照写：13 个 issue、8 个还开着、最老的开着 17.4 天、**没有任何一个收到过作者以外的回复**。
所以"中位响应时长"是空的——从零个样本算中位数，会得到一个能显示、但谁也核对不了的数字。
这里记的是**覆盖率 0%**，这才是数据支撑得起的说法。

把剩下两格写成 0 会好看得多，也会假得多。**空账本不等于公开账目。**

### 外部参与者：一个可核的零

外部参与者这一格是 0，但它不是"断言为零"，是"可核为零"。规则写在 `uibc_core/participation.py` 里：

- 每一行必须点名一个**产物**（树里的某个文件）和一份**收据**（那个人自己跑出来的文件）；
- 闸门把收据的 sha256 重算一遍，和行里记的比，**不一致就是问题，不是计数**；
- 阶梯固定在这份代码里（`doc-fix` / `test-case` / `bug-report` / `compat-run` / `independent-impl` / `security-report` / `spec-proposal` / `maintainer`），台账里自己编一个名目会被判红；
- 声称"独立实现"却把产物指向一个 Markdown 文件，也会被判红——**阶梯是靠做了什么爬的，不是靠填了什么爬的**。

所以这个数字要涨，只能靠别人留下一份文件。**加一需要别人动手，这就是它和"我们自己写个 1"的区别。**

## 资产、许可与退出

五类资产（协议、测试数据、文档、工具、研究）在 `CODEOWNERS` 里都有主人（判据 `ASSET_OWNERSHIP`）——主人是同一个人，
这条判据只说"有人负责"，不说"责任分散"。商标边界另有一条判据 `TRADEMARK_BOUNDARY`：`TRADEMARK.md` 写明名义使用、
把标记排除在许可之外，并承认没有任何注册。

许可锁：两个许可文件的 sha256 记在 `governance/econ/license-lock.json`。要改许可，必须
`--relock --why "<理由>"`，理由进历史；不这么做，`--check` 直接红。这是"我们不会悄悄改许可"
唯一能被机器执行的版本。

退出与继任：`SUCCESSION.md` 在，bus factor 1，**没有指定继任者**——文件自己这么写的。所以判据 `EXIT_AND_SUCCESSION` 判 PARTIAL。

## 两条不可能被说成 MET 的

- **`SINGLE_ENTITY_CONTINUITY` = NOT_MET**：一个组织、一个出资人、一个维护者。代码在这个实体停止后
  仍然能验证，**除此之外没有别的会继续**，也没有第二方答应接手。
- **`INDEPENDENT_PARTICIPATION` = NOT_MET**：八个入口都开着，外部用了 0 次——0 个补丁、0 个向量、
  0 次评审。

这两条正是令第二、七、八节要的东西，也是这一轮唯一没变的读数。

## 本页不能主张什么

1. 不能主张生态已独立于本实体；
2. 不能主张有外部参与；
3. 不能主张财务透明超过"一份空账本"；
4. 不能主张利益冲突登记是独立的——登记冲突的人和冲突当事人是同一个人；
5. 不能主张公平已被验证——六条里四条靠我们自己写的文档；
6. 不能主张指标是实时的——它是手工刷新的台账，浅克隆里算不出来。

## 这一轮的坑

1. **指标不能从 git 历史算**：CI 浅克隆只有一个提交，任何历史派生的数字都会让本机绿、CI 红。
   所以贡献者数据落成committed台账，页面明说"这是台账不是测量"。
2. **假阳性会被"改代码哄扫描器"化解**：`entitlement` 那次如果当时没想清楚，代价是把一个正确的术语改名。
3. 新增 `uibc_core/econ.py` 使模块数 133 → 134，`paper/paper.md` 的计数必须同步。