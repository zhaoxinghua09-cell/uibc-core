# 队列与取消：一个 run 的颜色，和它里面发生了什么

这一页只回答两个问题：**平台为什么把整个 run 涂成红**，以及**我们凭什么替一条没跑起来的腿说话**。

## 两个问题，两个答案

GitHub 给 run 的 `conclusion` 只取它最弱的一环：一个作业被取消，整个 run 就是 `failure`，即使没有任何作业 `failure`、没有任何步骤失败。第 70 轮的 run `48333622025` 就是这样：24 个作业里 20 success、3 skipped、1 cancelled（`test-macos`），载荷里那条腿的 `steps` 是空数组、`runner_name` 是空串，从入队到取消 914 秒。

所以我们不让一个词干两件事：

- **run 的颜色**是平台的读数，记在 `run` 段里，写清 `conclusion`、`red_jobs`、`not_judged_jobs`，以及二者是否一致（`agree` / `disagree` / `platform-only` / `unknown`）。
- **作业的判定**由 `tools/job_verdicts.py` 做，只分四种：green / declared-skip / not-judged / red。

`platform-only` 是这一轮新增的那一格：run 不是绿的，但一个作业都没红——颜色来自没跑起来的腿。把这一格说出来，比把 `failure` 和「有作业失败」混为一谈要好。

## 凭什么说「没跑起来」而不是「回归」

一条被取消、又从未分配过 runner 的作业，只对队列说话。判定它需要一个时间阈值：在窗口内取消，记 `not-judged`；超过窗口仍没有 runner，记 `red`。

这个阈值现在写在 `docs/queue-window.json`（第 76 轮升到 `/3`：数字不再由人挑，由规则算；第 77 轮升到 `/4`：把「不是我们的数」也写进去；第 78 轮升到 `/5`：三条实测逐条标明能不能在盘上复算，并把窗口对着全部载荷里的 313 次等待复算）：

```json
{"schema": "uibc-queue-window/5", "window_seconds": 1200,
 "derived": {"rule": "ceil(1.3 * widest_measurement / 100) * 100", "widest_measurement": 914, ...},
 "platform": {"queue_timeout_seconds": 86400, "requeue_after_seconds": 60, "source": "...", ...},
 "why": "...", "measured": [...]}
```

- **1200 秒不是平台的超时，是我们的怀疑门槛。** 平台自己那条线是 24 小时：GitHub 的自托管 runner 参考文档写着，没有在线空闲 runner 匹配标签时作业就一直排队，**排队超过 24 小时作业才失败**；而分到 runner 却在 **60 秒**内没被接走，会被重新排队。24 小时是这个窗口的 72 倍。两个数字回答两个问题——一个是平台什么时候放弃，一个是我们在什么时候不再把「没有机器」当成代码的问题。把这两个混成一个，就是拿平台的行为冒充自己的判据。
- **规则是可执行的**：`tools/job_verdicts.py::derive_window()` 就是那一条；914 × 1.3 = 1188.2，向上取到下一个百位 = 1200。第 75 轮把数字收到 1200 时，理由写的是「比最宽实测高 286 秒」——真，但 1200 仍是有人挑的圆整数，1188 才是算出来的。
- **读的时候就校验**：`queue_window()` 现在会用同一份文件里的 `measured` 重算数字，不等于文档写的 `window_seconds` 就直接退出（`...its own measurements derive N s - the rule and the number disagree`）。所以手改数字不必等 CI 才发现。
- **上限是数据的 2 倍**：规则加了一条不许越过的护栏——窗口不得宽于最宽实测的两倍（1828 秒）。宽于两倍就不是从数据推的，是估的。

- `window_seconds` 必须同时被 `tools/job_verdicts.py` 读到，并与工具里那个回退常量**相等**。第 75 轮之前两边都写 3600，所以「对齐」这句是空话：两个数字一起错，测试照样绿。现在有一条测试直接比 `NO_RUNNER_WINDOW_S == doc["window_seconds"]`，回退值不能再当第二个答案。
- `measured` 里的每一次实测都必须落在窗口内，否则说明这个数字比实测宽，却没说明为什么。
- 三次实测：`48158889935` 排队 900 秒、`48333622025` 排队 914 秒、`48410666734` 排队 901 秒，均被取消且 `runner_name` 为空。**其中两条现在能在盘上复算**：`48333622025`、`48410666734` 是夹具，从载荷里重算出的跨度与文档写的秒数一致；`48158889935` 没有落在盘上的载荷，它的行自己写 `on_disk: false`，不再和另两条看起来一样硬。
- **被取消的腿，"排队时长"指的是"到平台放弃为止"**。这类作业回来时 `started_at == created_at`，所以判器读的跨度不是"跑了多久"。测试直接断言这条相等关系——不然 901 秒会被读成一次运行时长。
- **窗口现在对着一个分布，不只对着触发它的三条腿**：十五份载荷里共 360 个带时间的作业，其中 **313 个真的拿到了机器**，最宽的一次等待 610 秒（`48308871572` 的 `test-macos`）且随后跑成绿。窗口比这个分布的最宽值宽，这条也在测试里逐份复算；将来某份夹具出现比窗口更长的成功等待，红的是测试，问题是"窗口太窄还是平台变慢"。
- **3600 从来不是量出来的**。最宽的一次实测是 914 秒，一小时在它上面多出 3,686 秒余量，而那些余量背后没有一次观测。第 75 轮把它收到 1200 秒：比最宽实测高 286 秒，仍包住全部三次，同时让「macos runner 二十分钟没来」这类真回归被判红，而不是被写进「队列长」。
- 1200 之外还没有任何一次观测。这一页如实写明这一点，而不是让读者以为窗口是被样本撑出来的。

窗口是可以传的参数，不是世界的属性：同一条 914 秒的记录，`window=800` 时判红、`window=1000` 时判「判不了」。这条差别本身有测试，所以「改阈值会改判定」不再是口头的。

## run 的颜色不在载荷里

夹具存的是 `/runs/<id>/jobs` 的答案——**作业表，不含这个 run 自己的颜色**。所以本页每一次 `agreement`，比的是「作业」对「有人在旁边写下的一个结论」。第 78 轮之前，那半个比较没有任何检查：测试直接写 `run_reading("success", …)`，理由是当年取载荷那轮在网页上看见过绿。

第 79 轮把它变成两道机器检查：

- **sidecar 加 `run_conclusion: null` 与 `run_conclusion_why`**（第 79 轮 schema `/5`，第 83 轮升 `/6` 并加 `run_conclusion_at`）。缺什么写成字段，不写成习惯——将来哪一轮真把颜色记下来，要填一个键、改这一段，而不是让"没人注意到"继续。
- **`possible_run_colours()` 把载荷变成对颜色的约束**：有作业红了，这个 run 不可能是 `success`；有腿从未拿到机器，也不可能是 `success`；全是绿或声明跳过的，不可能是 `failure`。每份夹具都要过这一道。

这是**界限，不是确认**——「可能」与「确认」的差别，正是那个 `null` 存在的原因。跑完全部十六份，结果是**三份排除了绿**：`48198944036`（六个红作业）、`48333622025`（一条腿从未启动）、`48410666734`（红全来自没拿到机器的腿）。我原本写「两份」，载荷说三份。

**第 91 轮把「确认」补上了第一格。** 新增的第 16 份夹具 `48943689271`（head `6271a68b`）是这一轮自己推上去的 run，它的 `/runs/<id>` 答案（`tests/fixtures/jobs/run-48943689271.json`）与作业表一起存进了仓库，sidecar 的 `run_conclusion` 因此第一次不是 `null`，而是 `success`、`run_conclusion_at: 2026-12-12T06:59:23Z`。同一份答案也让 `possible_run_colours` 第一次不是「排除」而是「同意」：24 个作业 21 绿 3 声明跳过，没有红、没有没拿到机器的腿。

## 这个颜色是谁说的

上一节承认了「颜色不在载荷里」。这一节再问一层：**那个颜色是从哪来的，别人能不能复核。**

十六份夹具的声称颜色是一张表，每行有 `colour`、`source`、`claimed_on`、`observed_on`、`observed_on_why`、`rereadable_offline`，机器读的那行另加 `artifact`。`source` 只允许 `run_page` / `readout` / `api` 三种；只有 `api` 才可能是机器读的。

**第 92 轮把整张表都换成了机器读的。** 十六份 `/actions/runs/<id>` 答案逐份取回，各存成 `tests/fixtures/jobs/run-<id>.json`，再用一次 `python tools/jobs_fixture_sidecar.py --write --run-answers tests/fixtures/jobs` 把十六个 sidecar 的 `run_conclusion` 一起写上——十六行全变 `api`，`observed_on` 取答案自己的 `updated_at`，`rereadable_offline` 全 `true`，`artifact` 各指自己的文件。原先靠人眼抄的十五个颜色，机器读回来是 **13 `success` / 3 `failure`**（`48198944036`、`48333622025`、`48410666734`），与当年的抄写一字不差；现在这句「一字不差」是别人能重算的事实，不是要信的说法。

**第 93 轮把这一轮自己的 run 也收了进来。** 第 17 份夹具是 `48952901011`（head `70ba2bf7`），就是让十六行颜色变成机器读的那次推送：24 个作业 21 绿 3 声明跳过，答案 `run-48952901011.json` 与作业表一起入仓，声称行 `source: api`、`observed_on: 2026-12-12`。窗口读数按 17 份载荷重算：**408 个作业带时间戳、355 个真正拿到机器、最宽等待仍是 610 s**（`48308871572 test-macos`），窗口 1200 s 不动。

**第 94 轮第一次在第二台机器上读这批夹具。** 在 `DESKTOP-IGJBTUB`（Windows，Python 3.12.10，全新 venv）用 `git worktree add` 取出 `cffe563c` 跑 `test_job_verdicts_fixtures.py`：**225 passed / 1 skipped**，而云主机上是 226 passed。那一跳的理由是「an sdist has the payloads but not the history」——可那棵树既有 `.git` 也有全部历史。原因是一行判定：`os.path.isdir(ROOT/".git")`。链接工作树里 `.git` 是**文件**（内容 `gitdir: ...`），于是它被读成了源码档。改成问 git 自己（`rev-parse --is-inside-work-tree`）之后，同一棵树 228 passed / 0 skipped。这个 bug 只在第二台机器上现形，云主机上永远是绿的——这就是「换一台机器读」买到的唯一东西。

**第 95 轮把「整仓」这件事变成了一个能被打断的读数。** `pytest tests` 在这个仓里被试过四次，四次都在七成左右被杀，四次什么都没留下——一个进程死了就什么都不说。`tools/second_machine_suite.py` 改成每模块一个进程、每写完一行就重写 JSON：被杀掉的代价是最后一行，不是整次。它同时把每个模块分成四种颜色之一：`green`、`red`、`env_gap`、`timed_out`——同一台机器上缺一个库（`cryptography`）不是仓库失败，把两件事记成一个词就是 `RED_LOCAL` 那个老问题的新版本。

第二台机器上第一遍读到的东西里，只有一条是仓库自己的错：五个工具用 `tar -x -C <dir>` 从 stdin 解包。GNU tar 没有 `-f` 就从 stdin 读，Windows 和 macOS 自带的 bsdtar 会去开默认磁带机，报 `Failed to open '\\.\tape0'`。`-f -` 补在五处，解出来的字节不变。

同一个位置加了一条体积预算：`tests/fixtures/jobs` 的载荷加答案合计 **289,613 B**，上限 **320,000 B**（约再放一对），到线就该停手加夹具，而不是悄悄抬数字。

补这一份时，上一轮那条「答案文件数必须等于声称数」的断言先红了——`17 answer files for 16 claims`。它抓到的是「先放证据、后填声称」这个顺序：孤儿答案不是错，但是必须立刻登记，否则证据就变成了没人指的东西。

一次写入而不是十六次写入，是这一轮最该记住的教训：`--run-answer` 每次调用都从载荷重新推导全部 sidecar，所以十六次调用互相擦掉对方写下的颜色——第一次循环跑完，十六个文件里只有一个有颜色。工具因此加了 `--run-answers <dir>`：一个答案目录、一次推导、十六行同时落地；目录里出现不属于任何载荷的答案会被拒绝，没有答案的载荷仍留 `null` 并写明理由。

`rereadable_offline` 那一栏是这十五行为什么不能回答"复核"的原因：颜色在网页上，盘上的字节到作业表为止。**十六行，一个可在盘上复核**——这句是数出来的，不是感觉，而且测试现在要求「恰好一行」：再有一行变成 `api`，就得再多一份答案文件，改一个布尔值过不了。

试过把它补上，两条路都堵着，记在这里免得下一轮重试：

- `api.github.com/repos/UIBC/uibc-core/actions/runs` 从这台 VM 匿名读回 **403, `API rate limit exceeded for 101.47.175.200`**（共享出口 IP，配额早被用光）。没有 token 读不到。
- 退一步去抓 run 网页（`/actions/runs/<id>`，HTTP 200、约 210 KB），页面里**没有结构化的 `conclusion` 字段**——它是客户端渲染的，静态 HTML 里那句 `Success` 是界面文案，不是数据。拿它当机器读数就是在拿按钮文字冒充答案。

**日期也错过一次。** 第 80 轮给每行加的那把日期叫 `read_on`，十五行一律写 `2026-12-10`——那是**我写这张表的那天**，不是谁看过网页的那天。一个字段回答没人问的问题，而真正的问题（什么时候看见的）留空。第 81 轮拆成两个键：`claimed_on` 是这条声称进入仓库日，`observed_on` 是有人看见网页日。后者十五行全是 `null`，理由随行携带（`observed_on_why`），因为当年只留下了那句话，没留下那个时刻。测试里写死：`observed_on` 为空就必须有理由，非空则必须 `source: api` 且不许再带理由。

所以这一栏的现状要这样读：十六行颜色全是机器读的，`possible_run_colours` 从「约束」变成「同意」——两份独立的证据（作业表能允许什么、GitHub 自己说是什么）指同一个方向。**但这不等于颜色被第三方验证过**：取答案的是我，存进仓库的是我，能离线重读的也只是同一份字节；一个陌生机器可以复现「仓里这份答案说的是 failure」，不能复现「GitHub 当时真的这么说」——后者要么靠签名，要么靠第二个人的取数。

**这 80 个模块的读数是一段，不是 509 个全部。** 按文件名序的前 80 个，在 Windows 上（Python 3.12.10，`verify` 额外依赖已装）跑完：`852 passed / 1 failed / 22 skipped / 0 errors`，分桶 `78 green / 1 red / 1 timed_out / 0 env_gap`，墙钟 927.7 秒。最慢四个是 240.2s（超时）、162.8s、99.3s、59.9s。

唯一那枚红色是 `test_build_from_commit.py`，原因正是这一轮修的 `tar -f -`——读数取自修之前的 tip（`05169889`），修完同一条 6 passed。所以这份读数证明的不是「仓里没有红」，而是「这台机器能把红一条一条点出来，并说清它是仓库的错还是这台机器缺东西」。超时那条 `test_absence_orphans_table_is_true.py` 跑满 240 秒不给结论：它不是失败，是没跑完；同类模块在 CI 的 21 分钟窗口里过，本机更慢，把两者记成一个词就是旧的 `RED_LOCAL` 问题。

读数与生成它的脚本一起落盘：`docs/SECOND-MACHINE-SUITE.md`（人读的表）、`docs/second-machine-read80.json`（机读，`schema uibc-second-machine-suite/1`，逐模块秒数、条数、超时与最后两行输出）。剩下 429 个模块仍未在这台机器上读过。

**「用 `--resume` 分段跑」这句建议本身就是错的，而它当场被自己证明。** 第 95 轮结尾写的是「用 `--resume` 分段跑，每段 40 分钟，断了从那一段续上」。照这句话开跑第二段，日志里只出现一行汇总——`modules=80`，和上一段一模一样。原因是 `--limit` 先把自己截成列表前 80 个，再把这 80 个全部按「已经读过」跳过：第二段一个模块都没启动，退出码 0，打印的是第一段的读数。**一个什么都没干的运行和一个跑完的运行，在屏幕上长得一模一样。** 这条现在这样记：`--limit` 数的是「这次真正启动的模块」，不是「拿到的列表的头 80 个」。

同一个位置补了 `--retry-bucket timed_out`：超时模块此前只能用 `--force` 重跑，而 `--force` 会把整个文件重跑一遍。分桶的意义就是让重跑也能只碰一格——一条 240 秒跑不完的模块，不该逼着另外 79 条再跑一次。

**同一个选项的第一个版本又错了一次，而且错在更大的地方。** 在 160 个模块的读数上按 `red,timed_out` 重跑，它把「还没读过的 353 个」也排在了那三格后面：重跑变成第四轮整仓扫，排队第一行就跑了四分钟，我在第二行之前把它停了。一个名叫「重跑这几格」的开关不该顺手开始 353 个新东西。现在的规则是：给了 `--retry-bucket` 就只重跑点名的那几格，未读模块这一次不启动；要开新的一轮另起一条命令。

**那条超时的模块，定性了。** `test_absence_orphans_table_is_true.py` 在这台 VM 上单独跑：**12 passed / 62.4 秒**。同一条在 Windows 上跑满 240 秒不给结论。所以它不是「不收敛」，是**这台机器的文件系统比那台慢四倍以上**；把它记成红色就是把机器的速度算成仓库的缺陷。这条判据可以再用一次：任何 `timed_out` 先在大预算下单独跑一段，跑完就改判，跑不完才谈「不收敛」。

**修正之后读到了第 160 个模块。** `docs/SECOND-MACHINE-SUITE.md` 现在是 160 个模块的读数：`1476 passed / 3 failed / 33 skipped / 0 errors`，分桶 `159 green / 1 red / 0 timed_out / 0 env_gap`，墙钟 2200 秒；没读的还有 350 个（`tests/test_*.py` 一共 510 个文件）。

两枚红都靠按桶重跑定性，两次都改了结论：

- `test_build_from_commit.py`：在旧 tip 上红、在新 tip 上 25 秒 6 passed——那是第 95 轮修的 `tar -f -`。
- `test_absence_orphans_table_is_true.py`：240 秒超时，给足预算后 284 秒 12 passed；同一模块在 Linux 上是 62.4 秒。**这不是「不收敛」，是这台机器慢四倍。**
- `test_ci_gate_commands.py`：240 秒超时，给到 900 秒跑完，18 passed / 1 failed。失败的那条是 `[python tools/rebuild.py --stable]`，它要求在被测的树里连跑两次 `rebuild.py --stable` 都是绿的——这只有在「干净签出、`.git` 是真目录」时才成立。在 git worktree（`.git` 是文件）里不行，在带未提交改动的树上也不行；推上去的 commit 在 CI 里是全新 clone，所以 CI 上它是绿的。**它被记成红，不是被开脱**：在这台机器上，被测的树不是这条测试描述的东西。

**第 96 轮竞品轴问的是「谁把测试耗时写成一个陌生人能读的文件」。** 五仓（cosign、rekor、trivy、in-toto、slsa-verifier）的 workflows 里，`--durations`／`--timing`／`-jsonfile`／`gotestsum`／`junit`／`--profile`／`slowest` 全 0；Makefile 的 test 目标就是一句 `go test ./...`（cosign 加了一句 `grep -v third_party`）。所以 0/5 有落盘的按模块计时表。但这不等于他们的测试快：`go test -v` 会把每个用例的耗时打进 CI 日志（`--- PASS: TestX (0.05s)`），耗时存在，只是活在日志里、不在交付物里；而 `go test` 按包并行，一个包跑多久本来就不是他们的决策单位。**这一格比的是「陌生人离线能不能读到分布」，不是「谁跑得快」，而我们的样本只有 80 个模块——写进文档也不许说成整仓分布。**

## 取那份载荷现在是个命令

前几轮取载荷是手工作业：浏览器里点 run、抄 URL、另存、上传、下载、再核字节。三次下来就是三次抄错号的机会，而 sidecar 只核字节与 sha256——它没法核"这真是你要的那个 run"。

第 82 轮把它写成 `tools/fetch_run_jobs.py`：

```
python tools/fetch_run_jobs.py <run_id> --endpoint jobs|run --out <file>
```

- 两个端点分开：`jobs` 是作业表（`job_verdicts.py` 读的），`run` 是 run 自己（含 `conclusion`，第 79–81 轮一直想要的那个字段）。
- token 从 `GITHUB_TOKEN` / `GH_TOKEN` 取，空串算没有；有没有带 token 会打印出来，后来的人能分清"机器读的"和"没人读"。
- **失败不落文件**。403 / 401 与断网都以退出码 3 结束，并把 GitHub 自己那句话原样带出——"rate limit for <某个 IP>" 和 "Bad credentials" 都是凭据问题，但方向相反，不该被压成一句"取不到"。

本机实测（匿名，2026-12-10）：`403 API rate limit exceeded for 45.78.224.20`，退出码 3，目录里没有半份文件。同一件事 20 分钟前从另一个出口 IP 得到的是 `101.47.175.200`——共享出口地址会变，配额总是别人的。

## 那个 `null` 现在有填进去的路，只是还没有一次填

第 83 轮把「填颜色」这件事做成可执行的：`tools/jobs_fixture_sidecar.py --write --run-answer <file>`。给一份 `/actions/runs/<id>` 的答案，它会写 `run_conclusion` 与 `run_conclusion_at`（读的那一刻 = `updated_at`），并把 `run_conclusion_why` 清空——没有东西需要再解释了。

两条拒绝，都是同一类错误换皮：**答案不是这个 run 的**（证据挂在错名字下），以及**这个 run 还没有结论**（`conclusion: null`、`status: in_progress`）。「还没跑完」和「绿」是两件事，不许存成一件。

同时新增一条跨文件规则：sidecar 里一旦有颜色，`CLAIMED_COLOURS` 对应行必须 `source: api` 且 `observed_on` 非空——两个文件不许对"谁看见的"各说一套。**今天这条规则是空真的**：15 份 sidecar 全是 `null`，两边都在说"没有"，所以它成立得毫无内容。测试把这一点数出来（`filled == []`），将来第一次有机器读到的颜色时，它变成一个要对齐的约束。

## 这一页不管什么

- 不管**日志**。作业日志要跨域授权，至今没有一次直读成功；本页只用 `/actions/runs/<id>/jobs` 的作业表。
- 不管**并发取消造成的自我打断**。本仓没有 `concurrency` 块，也就没有 `cancel-in-progress`；别处的这种做法会让一次 run 的颜色在代码没变时改变，本页不评价它，只把它记进竞品读数。
- 不管**步骤级超时**。`timeout-minutes` 只在两个作业上有值，队列时长与步骤时长不是一件事。

## 怎么核对

```
python tools/job_verdicts.py <jobs.json> --declare-from docs/volatile-jobs.json \
    --ignore verdict --run-conclusion failure
```

退出码不因 `--run-conclusion` 改变：0 全绿、3 判不了、1 有红。run 的结论只是一句话，不参与定价，因为平台的红色和作业的红色本来就不同价。

## 第 97 轮：超时留下的是孤儿，不是读数

第 96 轮把「一个什么都没干的重跑」修好了，留下的账是另一条：跑超时的模块被 `subprocess.run`
杀掉时，只死父进程。第 96 轮那次工具调用超时因此留下四个孤儿（`refs_check.py --run`、
`converge.py --check`、`diagnose.py --check`、`number_check.py --check`），下一轮再跑就与幽灵抢机器。

修法：`one_module` 让 pytest 在自己的会话里起（POSIX `start_new_session=True`），超时后
**杀整个进程组**（POSIX `os.killpg`，Windows `taskkill /F /T`），再读残缺输出。测试种一个会
spawn 长命子进程并写下 pid 的模块，超时后断言那个子进程已死；用 `subprocess.run(timeout=)` 时
这条测试是红的——这正是它存在的理由。

同一个 `--stable` 类的老问题也在本轮收口：`tests/test_ci_gate_commands.py` 在 worktree 里
（`.git` 是文件）会把副本与**另一个 clone 的 HEAD** 比对，于是刚封好板的树被报三处 stale。
第 96 轮把它记作红并写明机制；本轮改成 `WORKTREE` 守卫下带理由 skip，CI 与干净 clone 仍跑。
读数（第三段，60 个模块，tip `6984415e`）：**18 passed / 3 failed**，三处失败同因。

第三段读数：220 / 510 个模块，**2058 passed / 3 failed / 51 skipped**，219 绿 / 1 红 / 0 超时，
本段墙钟 648.6 s（累计 2609.0 s）。仍然只读了 220 个，**290 个未读**。

## 第 97 条轴：CI 里有没有别人的判断

问法：陌生人在 CI 配置里能不能看到「这套测试不归被测者自己出题」。

五仓（2026-12-12，`/home/user/work/c91`）逐仓数 `.github/workflows` 里的外部测试套件：

| 仓 | workflow 数 | 外部测试套件 | 测试里提到第二种实现 |
|---|---|---|---|
| cosign | 18 | `sigstore/sigstore-conformance`（`conformance.yml` 钉到 v0.0.29 的 commit，另有 nightly 跟 main） | 4 个文件 |
| rekor | 10 | 无 | 30 个文件提到 cosign，全在 `release.yml` 给自己签名 |
| trivy | 32 | 无 | 0 |
| in-toto | 4 | 无 | 0 |
| slsa-verifier | 14 | 无 | 0 |

读数：**1/5 在 CI 里跑不归自己维护的套件**（cosign，出题人是 sigstore 项目）；**0/5 在 CI 里让
两套实现互相对表**。本仓：0 个外部套件；仓内三套实现（`uibc_core.canonical`、
`independent_verifier.iverify`、`tools/verify-js` 的 jcs）由 `tools/canonicalize_threeway.py`
出同一张表，但**这张表不在 CI、也不在 Makefile**，只有 `tests/test_canonicalize_threeway.py`
会跑它——有工具、没有门。这一格 cosign 领先，不给我们自己记分。

## 第 98 轮：一封没人读的表，和一句说窄了的话

第 97 条轴写完当天就该补的一句：**CI 里其实有一个比两套实现的作业。** `ci.yml` 的
`second-implementation`（25 步）里有「Two implementations, one set of failing checks」
「The line of anchors, judged by both implementations」「The second implementation must not drift」。
第 97 轮写的「本仓没有两套实现互校的门」把范围说窄了——不在 CI 的**只有 canonicalisation
的三方表**。这条更正记在这里，不改上一轮的措辞，让两句话并排放着。

同一件事的另一半：那张三方表 `docs/canonicalize-threeway.json` 是 2026-12-03 写的，
`js_source_sha256` 记的是 `9bc8c678…`。**2026-12-08 的 `verify.mjs` 改动（经 main `2f25e855`）
之后，表上的摘要就与代码不符了，五天里没有任何一步会注意到。** 第 98 轮加了 `--check`
（忽略 `date` 字段，逐字段比对，不符退 3 并点名），挂进 `make test`。
**它第一次跑就抓到这张表已漂移**——不是假想中的护栏，是当场发现的一处陈旧。

## 每个作业现在都说了自己能跑多久

第 96 轮数出 39 个作业没有 `timeout-minutes`（第 98 轮重新数是 40 个，45 个作业里 5 个有）。
没有上限的作业可以一直占着 runner 到平台六小时的天花板；跑不完就没有读数——第 97 轮修的是
「进程组」，这一条修的是「作业本身」。现在 44 个作业各有一条上限，值取 60（测试与构建类；
原有 5/10/15/20/45 的五处保留），另有一个 `uses:` 复用调用 `lgd-ci.yml` 按规则豁免。
`tests/test_every_job_declares_a_timeout.py` 四问：有没有缺的、值是否在 5..120、豁免名单是否
仍只有那一个、**同一个作业里有没有两行同名键**。

第四条是补上来的，因为前三问漏过一次真的。插入时把 `timeout-minutes: 60` 写在了
本来就带 `timeout-minutes: 10` 的作业上方（`one-click` 的 `run`、`publish-mcp` 的 `publish`、
`repro-build` 的 `two-builds`、`ci.yml` 的 `chase-nightly` 与 `verdict`，共五处）——
**PyYAML 读重复键不报错，只留后一个**，所以三条测试全绿、本地 `make test` 全绿，
而 GitHub 直接拒收这四份 workflow：CI 那次运行 0 个作业，`ci.yml`、`one-click.yml`、
`publish-mcp.yml`、`repro-build.yml` 全部报红。这是第 98 轮自己制造的假绿：
工具说「45 个作业全部有声明的时长」，而其中五份文件在平台上根本跑不起来。
用 `yaml.compose` 走节点树查同名键（结构化，不是正则），五处重复已删、原有取值保留
（10/15/20/45/5），四条测试现在 4 passed。

## 第 98 条轴：失败之后机器上还剩下什么

五仓 `upload-artifact` 逐条看条件：cosign 1 处（SARIF）、rekor 6 处（**全部 `if: failure()`**，
E2E/sharding/docker compose 日志）、trivy 4 处（canary 发行件）、in-toto 1 处（发行件）、
slsa-verifier 4 处（1 处 `dist` 在 diff 失败时上传）。**1/5 有真正的失败现场并落盘**。
本仓 11 处、7 处 `if: always()`，但 `junit` / `test-results` / `--json-report` **一处也没有**：
测试失败时传的是别的报告，不是按模块的测试结果。这一格我们与 cosign/trivy/in-toto 同档，落后 rekor。

## 第 99 轮：跳过账在五个对手里是唯一一份，测试腿开始留现场

**两处修正。** ① CI 的测试腿现在同时写一份按用例的结果文件（`--junitxml=.ci-junit/junit.xml`），
并在 `if: always()` 下上传、保留 7 天——第 98 条轴读出来的差距（rekor 六处失败日志，我们十一份
报告却没一份是测试自己的结果），这是补上的那一份。`tests/test_ci_ships_its_own_results.py`
同时钉住两半：参数必须在，上传必须无条件。② `tools/anchor_ots.py` 的 `signal_name()`
在 `os.path.relpath` 抛 `ValueError`（跨盘）时退到绝对路径——第 5 段在 D: 盘的工作树上跑、
pytest 的 `tmp_path` 在 C: 盘，两个 outsider 测试就死在这一行「打印证明的名字」上。

**第 98 轮写错的数字，本轮更正。** 第二台机器第 4 段那张桶行我写成了 `279 / 1 / 0 / 0`，
工具自己的摘要写的是 `278 / 1 / 1 / 0`，并把 `test_makefile_parses.py` 列在「只缺这台机器上
的依赖」下面（这台 Windows 没有 GNU `make`）。更要紧的是我随后写了一段「runner 分不清
环境缺口与真红」——它从第 94 轮起就在分，而且这一段里确实分了。两个数现在都是从生成的摘要
里抄的，不是手打的。第 5 段同理按 `read.json` 重算：336 绿 / 3 红 / 1 环境缺口 / 0 超时，
累计 5835.8 s，340/510。

**第 99 条轴：谁把「不跑的决定」写成一张能核的表。** 五仓按原生语法数跳过点：cosign 7 处
`t.Skip`、rekor **126** 处、trivy 27 处、in-toto 8 处 `pytest.mark.skip`、slsa-verifier 0 处；
**成页的跳过账 0/5**。本仓 `docs/SKIP-LEDGER.md` 由 `tools/skip_ledger.py` 从源码 AST 生成，
165 处 / 95 个文件，`--check` 只判一件事：不许沉默——没有理由或理由短于 25 字符直接红，
且红进 `make check`、因此也进 CI。它**不判理由对不对**，这句写在表头里。
口径：领先的是「把沉默变成红」，不是「跳过更少」——数量那一栏不比，Go 的 `t.Skip` 与
Python 的 skip 也不是同一种东西。

**同一次试验里的两个错，都记在这里。** ① 改了 `ci.yml` 的测试腿却忘了重算
`tests/fixtures/jobs/ci-workflow-digests.json`，四条矩阵腿和 `test-with-extras` 一起红：
`step 6 of test changed its digest: 'f1f02ed0' -> '4036f836'`。摘要文件本来就是「改了就重算」，
`--digests` 一条命令的事，漏了。② 目录起名 `.ci-junit`，pytest 确实写了文件，
上传步骤却报 `No files were found with the provided path`——`upload-artifact` 的
`include-hidden-files` 默认 false，点开头的目录整份被当成隐藏文件。改成 `ci-junit`，
并加了一条测试钉住「不许用点开头的目录名」。

## 第 100 轮：那个 90 KB 的文件自己会说话，以及两份卡不再靠手比

**上轮的缺口是「产物躺在那里」。** 第 99 轮让测试腿写出 `ci-junit/junit.xml` 并上传，
USER 打开能看，但程序不能。`tools/ci_case_file.py` 把这份文件读成三句话：
一共多少条、红的是哪几条（带各自的耗时）、最慢的十条；`--check` 只判它「是不是一个文件」——
不是 XML、一条用例都没有、或者一条真跑过的用例没有 `classname`，就红。
它不判套件好坏，只判这份文件能不能被点名。

**真产物教了两件事，两件都写进工具的判词里。** ① 在收集阶段整模块跳过的，pytest 写出的
`<testcase>` 是**空 `classname`** + `<skipped message="collection skipped">`——它不能被名字点名，
也不需要，因为什么都没跑；判它红会惩罚一个正确的跳过。② `<testsuite tests="N">` 的 N **含 subtest**，
而文档里一个用例只落一行：CI 那份 `tests=5067`、实际 4786 行，差 281 就是 subtest。
差不是缺陷，**沉默的差**才是，所以它照样打印出来。这两条不是我读文档读出来的，是拿第 99 轮
真实上传的那份 XML 跑出来的——第一次跑 `--check` 直接红了 5 条，五条里没有一条是工具的错，
全是工具不该管的东西。

**第 100 条轴：谁把「每个用例的结果」做成一个陌生人能下载的文件。** 五仓 `.github/workflows`
里所有 `upload-artifact` 逐条看：cosign 只有 scorecard 的 `results.sarif`；rekor 六处全是
E2E 的 Docker Compose 日志；trivy 是发布产物 `trivy_*_Linux-64bit.tar.gz`；in-toto 工作流里
没有 upload-artifact；slsa-verifier 是 `dist`、`event_name.txt`、`changes.patch`、SARIF。
**逐用例结果文件 0/5，我们是 1/5。** 三句必备的话：领先的是「有或没有」不是「做得好不好」
（junit 是五十年的宽格式，谁都做得出来）；日志与逐用例结果是两件事，rekor 在「失败留现场」
上仍比我们强（第 98 条轴）；GitHub 自己显示作业时长，所以「有耗时」不算独有，
独有的是「按用例落进文件、失败也上传」。

**两份状态卡不再靠手比。** 第 99 轮收尾时我自己读了两个 sha256 用眼睛比。`tools/status_card_append.py`
把这件事变成机器判：先确认两份**在追加之前就相同**（不同的两份不许被一次追加「抹平」，
那会把漂移变成看不见），再把**同一串字节**一次写两份，最后打印共享 sha256；
`--check` 只比不写；空白条目不写——一张长了一行的空卡看起来像写过了。
