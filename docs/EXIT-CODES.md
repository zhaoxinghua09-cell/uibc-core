# EXIT-CODES · 退出码与结论对照表（v0.5.1 提案）

> 背景：工具族此前各自定义退出码（LGD-Eval 用 2 表示"对象不成立"，uibc 校验器在缺依赖时用 0 表示"通过"）。
> 同一个生态里两个工具对"没验成"给出相反的退出码，下游无法自动化处理。
> 本表是**统一契约**，两个实现都必须遵守；违反本表的实现不得声称符合本规范。

## 一、四个结论，六个退出码

| 退出码 | 结论 | 含义 | 是否可自动化放行 |
|---|---|---|---|
| `0` | **VERIFIED** | 声明的检查项全部真正执行且全部通过 | 是（仅在声明范围内） |
| `1` | **FAILED** | 至少一项检查确实不通过（含伪造签名、折叠不符） | 否 |
| `2` | **INVALID_INPUT** | 对象不成立：路径不存在、缺 SKILL.md/收据结构、参数矛盾 | 否（重跑无意义，需换输入） |
| `3` | **INCONCLUSIVE** | 无法判定：缺依赖、缺公钥、证据不足、无可执行面 | 否（**必须人看**） |
| `4` | **EXPIRED** | 结论已过期（超出 `valid_until`） | 否 |
| `5` | **REVOKED** | 结论已被撤销 | 否 |
| `6` | **ERROR** | 工具自身异常（未捕获异常、内部不一致） | 否（视为工具缺陷） |
| `7` | **RESOURCE** | 调用方给了内存上限（`--low-resource`），实测峰值越过它——**判决没做出来，不是判决为红** | 否（换机器或放宽上限后重跑；绝不等于 FAILED） |

**唯一硬规则**：`0` 只能出现在"检查真的执行过"的情况下。
"没查"（依赖缺失、公钥缺失、目标无内容）必须是 `3`，绝不允许 `0`。

## 二、机器可读块（stdout 末行或 `--json` 字段）

```json
{"conclusion": "verified|failed|invalid_input|inconclusive|expired|revoked|error",
 "exit": 0,
 "reason": "短句，给下游日志用",
 "coverage": {"checked": ["S1", "..."], "not_checked": ["..."]},
 "engine_version": "0.5.1"}
```

## 三、六个实现的落点

| 实现 | 位置 | 当前状态 |
|---|---|---|
| `tools/verify_rekor_inclusion.py` | `conclusion` + `_exit_for()`；读不到输入 → **2** | 判定三值（0/1/3）成立；**读不到/没有条目 → 2**，此前 `{}` 走成未捕获的 `StopIteration`、**退出 1 并打 traceback**（2026-12-09 实测，已修） |
| `ls/scripts/evaluate.py`（LGD-Eval） | `sys.exit(2)` for INVALID_SUBJECT / no_executable_surface | 已改（2），评分不因"没内容"给出分数 |
| `uibc verify`（CLI） | 包判定 → 0/1/3；路径不存在 → **3**（并照常写一行报告） | **2026-12-09 实测更正**：此前代码是 `0 if PASS else 1`，于是 `INCONCLUSIVE` 的包（如仓里的 `fixtures/clean.uibc`：没有任何检查失败、只缺印章）退出 **1**，被门禁读成"违规"。退出码现在只由 `uibc_core/verify.py` 的 `EXIT_FOR_RESULT` 一张表给出，`--report` 行里的 `exit` 与进程退出码同源；理由见下 |
| `uibc verify-mcp-authz --dir` | 语料符合度 → 0/1/3 | **2026-12-09 实测更正**：读不了的成员原先被 `continue` 掉、不计入分母，于是一份含一个缺失文件的语料打印 `1/1 符合` 并退出 **0**——放行——而它自己给该成员写的那行报告写的是 `exit 3`。现在 `unjudged` 单独计数：有成员没判成 → **3**，判了但与答案键不符 → **1**，只有每个成员都判过且都符合才是 **0**。同一次更正还修了报告行的 `exit`：schema 说的是"对这一条观测的判定"（valid 0 / 拒绝 1 / 未判 3），旧代码按"是否与答案键相符"写，于是答案键期望拒绝时，一行 `FAIL` 挂着 `exit 0` |
| `tools/verify-js/verify.mjs` | `PASS→0 / FAIL→1 / INCONCLUSIVE→3 / INVALID_INPUT→2 / 抛出→6`；路径不存在 → 3 | **已改**：此前任何判定都退出 0，FAIL 也不例外 |
| `uibc verify-revocation-delta --suite / verify-delegation-chain --dir / verify-delegator-right --dir / verify-refusal-reason --dir` | 判定 → 0/1/3 | **2026-12-09 实测更正**：`--suite` 里答案键**期望**拒绝的合规用例，报告行写成 `{"decision":"reject","result":"FAIL","exit":0}`，而它自己的 schema 写着"拒绝永不退出 0"——按行走的门禁把拒绝读成放行；`--dir` 三个读者在语料缺 `MANIFEST.json` 时抛 traceback 退出 1（`verify-refusal-reason` 在成员缺 `record.json` 时同样崩）。现在：行内 `exit` 跟判定走（accept→0 / reject→1 / 读不了→3）；语料装不起来 → **3** 并说明；读不出来的成员留在分母里点名、退出 3。矩阵加四行 | **2026-12-09 实测更正**：语料里的成员是磁盘上的目录，成员缺文件（如 `roots.json` 不在）原先让 `judge_corpus` 抛 `FileNotFoundError`，CLI 打 traceback 并退出 **1**——没人判过的语料被报成 FAILED，还附一堆调用栈；`verify-agent-card-receipt` 已把该成员记成 `ERROR` 但仍退出 **1**。三者现在都按同一口径：判了但不符 → **1**，有成员没判成 → **3**（并在 stderr 点名），每个成员都判过且都符合才是 **0**。矩阵为撤销表语料加两行 |

第二、三、四、五、六、七行都是 2026-12-08/09 加的。第三行是这张表存在以来最严重的一处：JS 验证器对篡改包打印 `"result": "FAIL"` 却退出 `0`，按退出码判定的门禁会把篡改包放行。第一行同一天被同一个判器抓到另一处：`{}` 让 `next(iter(...))` 抛 `StopIteration`，于是"读不到输入"被报成"证明不成立"（退出 1 + traceback）。第四、六、七行是第三行同一类缺陷在别的入口上的复发——**把没有判定当成判定**，被丢掉的从"唯一那条"变成"分母里的一个成员"，再变成"整个语料直接崩掉"。

改动与钉住它的判器见 `docs/FIVE-MINUTE-EVIDENCE.md` §三；`tools/exit_matrix.py` 对**六个**实现的可达码逐条实测（19 行），不一致即非零退出。

**一处有意的偏离，写清楚比藏起来好。** §一 把"路径不存在"列在 `2 INVALID_INPUT`。`uibc verify` 与 `verify.mjs` 都返回 `3`，理由：参数矛盾（`--did` 与 `--pubkey` 同时给）才是输入无效；"要判定的东西不在这里"是"无法判定"，而且 CLI 在这种情况下仍会写一行报告给 harness——`tests/test_verify_report.py::test_an_unreadable_input_still_gets_a_line` 钉的就是这个形状，"exit 2 且没有行"正是外来 rail 曾报过的 external-output-absent。要改回 2 的话，需要同时改契约、两个实现与 harness 的消费方式，不能只改一处。

**为什么 `verify_rekor_inclusion.py` 在这一行上不跟着偏离、仍判 2**：它的参数是**一个要读的输入文件**，不是一个要判的包；读不到就没有任何东西可判，也没有报告行要交给谁。`uibc verify` 的偏离靠的是"harness 仍需一行"这个具体需求，这里不存在这个需求，跟着改成 3 只会让"文件写错了"变成"需要人看一眼"。矩阵里这两类行是分开记的，正是为了让这个差别在读数里可见。

## 四、兼容性说明（必须随发布写进 CHANGELOG）

- 旧行为：缺 `cryptography` 时 `verified=True, exit=0`；
- 新行为：`verified=False, conclusion="inconclusive", exit=3`；
- **这是对下游的破坏性变更**：任何把 `exit 0` 当绿灯的流水线，会在升级后从"静默通过"变成"明确阻塞"。这是有意为之。
- 迁移建议：下游改为判定 `conclusion` 字段而非退出码；若必须用退出码，把 `3` 当"人工复核"，不要当失败重试。

## 五、测试要求

| 用例 | 期望 |
|---|---|
| 有公钥 + 签名合法 | 0 / verified |
| 伪造签名 | 1 / failed |
| 折叠不符 | 1 / failed |
| 无公钥 | 3 / inconclusive |
| 缺 `cryptography` | 3 / inconclusive |
| 路径不存在 | 2 / invalid_input |
| 空目录（LGD-Eval） | 2 / invalid_subject |
| 只有文档无可执行面 | 3 / inconclusive |
