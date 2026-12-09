# 哪些 CI 步骤自己抄了一份命令，以及为什么不抄的那几个可以抄

第 34 轮把 7 个 job 的命令收进 `Makefile`，因为第 33 轮量出来的是：**本仓 36 个工具调用、0 个走 `make`**，六家里有五家同样是 0。这不是"我们比六家差"，是**没有人做这件事，包括刚花一整轮把统一入口补全的我们**。

后果不是风格问题，是有案可查的：第 32 轮交付了一个不跑 linter 的 `make check`，而 `lint` job 跑 linter——两份列表在写下的那天必然一致，在其中一份被改的那天必然分叉。

## 判据

`tools/ci_entry_parity.py` 只读 `.github/workflows/ci.yml`，把每个 job 分三类：

- **在目标后面**：job 里至少有一个 `run:` 以 `make ` 开头；
- **豁免**：不在目标后面，但在下表的表格里有一行写明的理由；
- **内联**：两者都不是——这是缺陷清单，`--check` 只对它与下表失效报警。

一个 step 算"判决步"，当且仅当它有一行真的在跑工具；`pip install`、`tar xzf`、`mkdir`、`git config` 这些是安装与解包，不算。

## 本轮读数，2026-12-09（`verdict` 到达之后重读）

- job **18**
- 在目标后面 **14**：`generated-in-sync`、`lint`、`docs-claims`、`crosswalk-gate`、`test`、`test-macos`、`test-with-extras`、`second-implementation`、`trust-chain`、`register-self-check`、`reseal-gate`、`pin-recompute`、`chase-nightly`、`verdict`
- 豁免 **4**，理由见下表
- 内联判决步 **0**

第 62 轮（2026-12-09）加的那个 job 是 `verdict`：它是整条流水线的收尾，`needs` 里列了另外 17 个 job，把工作流自己的 `needs` 图交给 `make ci-verdicts`，由 `tools/job_verdicts.py` 判成 green / declared-skip / not-judged / red，退出码写进 `verdicts.rc`（0 绿 / 3 判不了 / 1 红），因为它经过 `make` 之后已经没有 3 可以传了——实测 GNU Make 4.3 把「recipe 退 1」和「recipe 退 3」都压成 2。它走目标而不是豁免，理由和其它 job 一样：那句判据只能有一份。`tests/test_ci_verdict_job.py` 另有一条：`verdict.needs` 必须覆盖除自己以外的**全部** job——加一个新 job 而忘了登记，门就少判一个 job，而这正是「没人减法」的那类漂移。

第 59 轮（2026-12-09）加的那个 job 是 `chase-nightly`：它跑 `make chase` 的全档（十一个写入者、整套测试、一次时间戳请求），只在 `schedule` 上触发。它必须走目标，正因为"夜间跑的东西"是最容易被抄成另一份命令的那种——抄一份，白天和夜里的判据就会各说各话。

第 39 轮（2026-12-08）从豁免里撤下三行，原因不是它们改好了，是它们原先自己抄的那句命令**根本不需要抄**：四处 PR 步骤原来都写「就地封回执」（`outsider_rerun.py --run` + 重渲染板页），而下一条命令是 `rebuild.py --stable`——前一步改写了三个受跟踪文件，后一步就拿这份没人提交的磁盘去比 HEAD，答案必然是 `stale: receipt`。run 47902907358 上六条测试腿就是这样一起红的，红的原因与改动无关。

现在这四处改为 `make receipt-of-this-tree`（一次读：`outsider_rerun.py --check`）。回执与提交同生这件事，由 push 腿和推送前的 `make check` 负责。

## 豁免表

| Job | 为什么不收进目标 |
| --- | --- |
| `sdist-self-check` | 它做的是一次**平台实验**：把档案解到 `/tmp/sd`，在解开的树里装依赖、跑套件、再单独断言收集到的用例数 ≥500。`make sdist-check` 做的是同一件事的另一半（在本地建、解、跑），两者的差异正是这轮不想抹掉的那部分——"档案里到底有没有整套测试"是这台机器上验不出来的。 |
| `windows-clone-bytes` | 用 Git-for-Windows 的默认 `autocrlf` 重新检出，再逐文件比工作树与 blob 的差异。没有人在自己的机器上这么跑。 |
| `windows-probes` | 把 probe 字符串交给平台 shell，验的是引号与路径。Windows 专属。 |
| `fuzz-smoke` | 驱动 libFuzzer 跑 30 秒。它是定时器，不是判决。 |

`reseal-gate` **不在**豁免表里，尽管它是从 `main` 来的：它的整个 job 只有一句工具调用，写成豁免就等于承认「一句命令也可以各写一份」。它现在跑 `make reseal-check`，与人在本地跑的是同一行。这条改写不改变 CI 执行的东西，只改变它经过哪个入口。

这四行的共同点：**它们不是一个人在本地会重复的那条命令**。它们是一次实验、一个平台、或一个计时器。收进目标不会减少分叉，只会让"`make X`"这个名字变得不可信。

## 这条规则不管什么

- 不管理由写得好不好。它管的是"**有没有一行字**"，且那一行必须指向一个真实存在的 job。
- 不管其他 workflow（`publish`、`docker-verify`、`codeql`）。它们驱动的是别人的 action，不是人机之间会分叉的地方；把它们算进分母只会让数变大、意义变小。
- 不管 job 里的**断言**是否成立——那是各自测试的事。这里只问命令放在几个地方。

## 与第 33 轮那条轴的关系

第 33 轮的轴 C 是跨仓的读数（本仓 0/36）。本轮之后，同一条轴在本仓变成 **7 个 job 走目标、7 个有书面理由、0 个内联**。对六家做同样的分类需要一个判官去读它们的 workflow，那是下一轮的事，不是这一轮的数。

## 这一轮自己撞的墙（2026-12-07，同一个提交内）

把 `crosswalk-gate` 的那步从 `python tools/recheck.py` 换成 `make ci-recheck` 之后，`make check` 红了 6 条，其中两条不是"测试写死了旧字符串"这么简单：

`crosswalk/tool-contract.json` 的 **TC-4** 子句探针**就是** `tools/probe_platform_matrix.py`，而那个探针判的是"同一个命令在两个平台上都跑得到"。它比的是**步骤文本**，所以 Ubuntu 改写后它报 FAIL → 交叉表重跑把这一行读成 OVERCLAIM → `tool-contract` 的 `verdict_sha256` 变了 → `recheck` 退出码 3。

也就是说：**一次纯排版性的 YAML 改动，能改掉一个已发布交叉表的裁决摘要。** 这不是测试太严，是这个耦合一直存在，只是直到入口被统一才被走到。

处置不是把 Ubuntu 改回字面量（Windows 那条腿存在的理由就是跑 cmd.exe，假定它有 `make` 是新增的未声明依赖），而是让探针**顺着 `make` 解析**：读到 `make ci-recheck` 就去 `Makefile` 里看这个目标是否真的跑到 `tools/recheck.py`，并把每条腿的写法打印出来。同时把断言**从"同一个字符串"降级为"同一个工具"**，并在输出里写明降级：

```
same-tool: PASS
spelling ubuntu-latest: make ci-recheck
spelling windows-latest: python tools/recheck.py
not asserted: that the two shells execute the same string, only the same tool
```

降级之后 `recheck` 回到 0，交叉表字节不变——**没有重新生成任何已发布结果**，因为要改的是"谁在跑它"，不是"它得出什么"。

同时被这一改动撞出来的还有三条写死旧字符串的测试（`test_lint_is_in_the_entry_point`、`test_reseal_plan_gate::test_the_workflow_actually_calls_it`、`test_ci_gate_commands` 的两条参数），都改成"允许字面量或允许 `make <target>`，再回查目标体里有没有那个工具"。只放宽到能识别这一种间接，不放宽到"随便有个 make 就算数"。

## 第三类：有的入口 CI 根本不该跑

`make merge-check` 判的是「合并中，冲突的文件是不是生成件」。合并一旦完成提交，`MERGE_HEAD` 就没了，CI 读到的树永远不在这个状态里——所以一个在 CI 里跑它的 job，每次都会打印「not in a merge」然后通过。**一个永远通过的 job 比没有这个 job 更糟**，因为它会让看板显示绿色。

于是它不进 `make check`、不进 `ci.yml`，只做给人用的目标。这是本页的第三个类别：不是「在目标后面」，不是「豁免」，而是**它判的状态在 CI 里不存在**。

这条也解释了为什么这一轮之前没发现它：前两个类别都是「命令写在哪里」，这一类是「这条命令有没有意义」。
