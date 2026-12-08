# 五分钟，七项，七个读数

> 上一轮记的是 `7 present, 3 run`。一份文件是主张，一条命令出来的数才是读数。本轮把剩下四项变成读数，并把不能诚实地自动化的那一项标出来。
>
> ```
> python tools/five_minute_check.py            # 只跑，不落盘
> python tools/five_minute_check.py --write    # 跑完并把读数写进 governance/five-minute.json
> ```

## 一、今天的输出

```
FIVE MINUTES, SEVEN ITEMS  (order nine §2 / 令九 §2)

PASS F1  Quick Start                1.29s  docs walkthrough executed end to end
PASS F2  online demo                1.24s  verify.html's verifier, headless (page not opened)
PASS F3  local run, no install      0.20s  import + zero runtime dependencies
PASS F4  minimal SDK                0.16s  one canonical-JSON call
PASS F5  sample project             0.45s  examples/showcase.py
PASS F6  error reference            2.45s  every reachable documented exit code
PASS F7  one-command report         1.86s  tools/outsider_chain_audit.py

run: 7 of 7   failed: 0   skipped: 0
F2 caveat: the page's verifier ran; the page did not load in a browser.
```

**7 项全跑通。采用深度仍然是「访问」，不是「试用」。** 这两句不矛盾：跑通的是我们的入口，不是别人的使用。`tools/adoption_report.py` 的 A2 规则要求「试用」必须有外部当事方与回执或声明，七项读数一个都不满足。

## 二、每一项到底跑了什么

| # | 项 | 判据 | 说明 |
|---|---|---|---|
| F1 | Quick Start | 三个包三个预期码：`demo`→0、`tampered`→1、`forged`（钉公钥）→1 | 照 `QUICKSTART.md` 的顺序走，不跳步 |
| F2 | 在线演示 | 页面所用的验证器：干净包→3、篡改包→1 | **页面本身没有在浏览器打开**，差别写在输出与 JSON 里 |
| F3 | 零安装运行 | 干净进程 `import uibc_core` 成功，且运行期依赖清单为空 | 先读已安装发行版的元数据（`importlib.metadata.requires`），没有安装则读 `[project].dependencies`（3.11+ 用 `tomllib`）；两种读法都没有时记 `SKIP`，不记 FAIL |
| F4 | 最小 SDK | 一次 `canonicalize({...})` 得到 RFC 8785 排序结果 | 一条调用，一个已知答案 |
| F5 | 示例项目 | `examples/showcase.py` 退出 0 且走到 lifecycle complete | 在临时工作区里，不污染仓库 |
| F6 | 错误说明 | 两个实现的可达退出码全一致 | 见下节 |
| F7 | 一键报告 | `tools/outsider_chain_audit.py` 退出 0，`VERDICT: OK` | 四个问题，Python 与 Node 并排给答案 |

## 三、F6 抓到的东西：第二个实现说 FAIL，却退出 0

`docs/EXIT-CODES.md` 立过一条硬规则：**`0` 只能出现在「检查真的执行过且真的通过」的情况下。** 这条规则此前只对 Python 一侧成立。

实测：

```
node tools/verify-js/verify.mjs <tampered-package>     # 报告 "result": "FAIL"，退出码 0
```

也就是说，一个按退出码判定的门禁，会把被篡改的包放行，而给人看的报告上写着 FAIL。按本项目的说法，这不是"实现不同"，这是**两个消费者拿到两个答案**。

同一轮里还查出两处：

- `uibc verify <不存在的路径>` 退出 3（无法判定）。契约 §一 把"路径不存在"归在 2，看起来该改；但 `tests/test_verify_report.py` 与 `test_report_schema.py` 都钉着"ERROR 行退出 3，且 harness 必须拿到这一行"。**先改代码、后被 CI 用两条用例拦下**——结论是这里不该改代码，该改文档：`docs/EXIT-CODES.md` §三 现在写明这处有意偏离与理由（参数矛盾才是 2；"要判的东西不在这里"是 3，并照常写一行）。
- `verify.mjs` 对着不存在的目录报"六项检查失败"——对不存在的东西给了判定。改成 3，与 CLI 同一口径。

**顺带暴露一个一直假绿的用例。** `tests/test_verify_js.py` 里那条断言 S4 的用例写的是 `06-flip-one-byte-in-evidence`，而实际目录叫 `07-`。它此前一直通过：因为验证器会对不存在的目录编出六项失败，S4 恰好在里面。改成"不存在的路径不再被判定"之后，这条用例立刻红了——**假绿不是验证器的 bug，是"对不存在的东西也敢下判断"的 bug**。用例名改正，并加了一句 `assertTrue(os.path.isdir(case))`：下次目录改名，红的是名字，不是运气。

改法只有一张映射表：`PASS→0 / FAIL→1 / INCONCLUSIVE→3 / INVALID_INPUT→2 / 抛出→6`；JS 侧从"永远 0"改成这张表，Python 侧只把"路径不存在"与 JS 对齐到 3（文档同步说明理由）。`tools/exit_matrix.py` 是把它钉住的判器：

```
ok  py     0 VERIFIED         0  pristine package verifies
ok  py     1 FAILED           1  tampered package is refused
ok  py     3 INCONCLUSIVE     3  path does not exist (a harness still gets a line)
ok  py     2 INVALID_INPUT    2  usage error (unknown subcommand)
ok  rekor  2 INVALID_INPUT    2  entry file does not exist
ok  rekor  2 INVALID_INPUT    2  a JSON document with no entry in it (was: traceback, exit 1)
ok  rekor  2 INVALID_INPUT    2  usage error (--consistency without --from)
ok  node   1 FAILED           1  tampered package is refused
ok  node   3 INCONCLUSIVE     3  path does not exist
ok  node   3 INCONCLUSIVE     3  sound package, signatures out of scope
FAILURES: 0
```

第三行实现（`tools/verify_rekor_inclusion.py`）是 2026-12-09 加进矩阵的，加上它当场抓到一处：`{}` 让 `next(iter(...))` 抛 `StopIteration`，"读不到输入"被报成"证明不成立"（退出 1 + traceback）。现在读不到/没有条目一律 2，并与另外两个实现"路径不存在 → 3"的偏离分开记——它的参数是一个要读的文件，不是一个要判的包。

**改前这张表会有两行 `NO`**（node 侧对篡改包与不存在路径都返回 0）。修复之后才全绿——判器先抓到的仍是我们自己。

`4 EXPIRED` / `5 REVOKED` / `6 ERROR` 三个码本轮**没有造**：造它们需要过期与撤销的夹具，凑一个假夹具来"证明"契约成立，正是契约本身禁止的事。这三行在输出里写成"not exercised here"。

## 四、F2 为什么只能是"页面验证器无头跑"

`verify.html` 是浏览器页面。脚本能跑的是它加载的那个验证模块（`tools/verify-js/verify.mjs`，同一个文件），跑不了"一个陌生人在浏览器里打开它"。把无头跑记成"在线演示已验证"，就是本轮一直在防的那类折算。

所以 `governance/five-minute.json` 里 F2 的 `detail.note` 固定写着 `the page did not load in a browser`，`tests/test_five_minute_check.py` 有一条用例专门断言这句话还在。**有人把这句话删掉的那天，就是要开始把无头运行当浏览器使用的那天。**

## 五、这七项读数改变了什么，没改变什么

**变了**：`governance/adoption.json` 的第九项从 `3 of 7` 变成 `7 of 7 run`，依据从"文件存在"变成 `governance/five-minute.json`（机器生成）。`docs/ADOPTION-FUNNEL.md` §四的表格不再需要"本轮未跑"这样的注。

**没变**：`at 试用 or deeper: 0 of 11`。七项跑通是**我们的**入口在**我们的**机器上走通，它证明入口没有坏，不证明有人用过。选这条路的动机写在 `ADOPTION-FUNNEL.md` 开头：先把"提供"和"跑通"分开，再谈"采用"。

## 六、复算

```bash
python tools/five_minute_check.py            # 七项，只输出
python tools/five_minute_check.py --write    # 七项，并记进 governance/five-minute.json
python tools/exit_matrix.py                  # 退出码契约，两个实现
python -m pytest tests/test_five_minute_check.py tests/test_exit_matrix.py -q
```

**F3 在 3.10 上曾判红，红得没道理**：CI 的 3.10 job 里没有 `tomllib`，旧写法在“读不到表”的情况下直接返回“依赖非空”，于是 7 项变 6 项、三项用例跟着红（2026-12-09 实测，`6 of 7 failed: 1`）。现在先读发行版元数据——`pip` 看到的就是它，比解析 TOML 更贴近“零依赖”这句话——再退到 `pyproject.toml`；两样都拿不到时才 `SKIP`，并在 `detail.skipped` 里写明缺的是什么。本机用 `python3.10 tools/five_minute_check.py` 复跑是 `7 of 7`。

**为什么写文件要加 `--write`**：每次跑的秒数都不一样，而 `governance/five-minute.json` 在树摘要覆盖范围内。默认落盘的话，任何一次跑测试都会改到它，于是“收据对得上本提交”在每个跑过套件的机器上都变成假话——2026-12-09 实测就是这么发现的：全量套件里 `test_five_minute_check` 改写了文件，紧接着 `test_outsider_rerun` 红。现在默认不写，`test_a_plain_run_leaves_the_tracked_file_alone` 逐字节钉住这一点；要记录读数的人显式 `--write`，并在同一个提交里重封收据。

要求 Node 在 `PATH` 上才能跑 F2/F7；没有 Node 时这两项记 `SKIP`，不记 PASS。