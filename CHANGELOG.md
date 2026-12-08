## 未发布 — 2026-12-08（282 条端点普查重跑：110 条"读不到"里有 73 条其实是"没有地址"）

- **重跑而不是沿用**：11-27 的读数（`OK 4 / NOT_OK 14 / NO_PUBLIC 154 / SPEC_UNAVAILABLE 110`）是单次运行；今天同脚本同分母再跑一次，得到 `4 / 20 / 227 / 31`（99.3 s，`--check` 282/282 通过）。
- **可打的还是那四条**：`did:agentid`、`did:ccp`、`did:opena2a`、`did:oyd`，两天一模一样——说明这四家是真活着，不是上一次碰巧通。
- **真正动的是第三、四档**：`SPEC_UNAVAILABLE` 110→31（读到 79 份），`NO_PUBLIC_ENDPOINT_IN_SPEC` 154→227（+73）。两件事是一件事：**上次"读不到"的规范，今天读到 73 份后发现里面根本没有可打地址**。把"取不到规范"和"规范里没有地址"混在一个档里，会让前者看起来像"服务健全、只是文档站抽风"。
- **国家 7 条全部落"规范里没地址"**：`cn / cndid` 上一轮还是 `SPEC_UNAVAILABLE`，今天规范读到了，读完发现没有对外地址；`bid / ioa / ctid / kr / andorra` 一直如此。"规范没写 ≠ 平台没有"这一句单独写着，不并进读数。
- **看板改成生成的**：新增 `tools/render_endpoint_census.py`，页面由 JSON 生成，`--check` 断言页面等于读数（手改页面即判红）。上一版看板是手写的，四处数字要人手同步，漏一处页面就是谎话。
- **`tools/reverify.ps1` 增第 13 项**（`python tools/endpoint_census.py --check`）；`--check` 只校验分母 282、四档枚举合法、OK 项状态码 2xx——**不**把四档数字写进断言，数字会变，分母不会。

## 未发布 — 2026-12-08（收据与 `main` 的竞速：给必需检查补上 `merge_group`）

- **矛盾写清楚**：收据必须描述它所在的树，而收据又是每个 PR 都要重写的共享文件，于是第二个合并的人必然在收据上冲突。当晚 `main` 在一次 PR 等待期间走了四步：`6125ff69`→`f0059c1`→`f8328cb`→`a2750f88`；同一支切了三次，前两次死在 `405 Pull Request has merge conflicts`，冲突全部落在 `outsider-rerun-receipt.json` 一族，不在各自的新文件上。补写这一行时它又动了第四次（`b94243a7`，#795），所以本分支是在 `b94243a7` 上重切的。
- **代码侧准备**：`.github/workflows/ci.yml` 与 `docker-verify.yml` 的 `on:` 增加 `merge_group:`，使四个必需检查（`test (3.13)`、`second-implementation`、`container-check`、`sdist-self-check`）在队列的 `merge_group` 提交上同样报告。队列由仓库设置打开（一次性、需 admin）；打开之前这两行是惰性的，不改变任何现有行为。
- **判据一个字没松**：`--check` 仍然只接受"收据逐字节描述这棵树"，不接受祖先、不接受"内容不变"。队列落下的树若收据描述不了，同样四个检查在 `main` 上变红。
- **`docs/MERGE-QUEUE.md`**：登记当晚的 `main` 轨迹、三次切分支的读数、队列治什么与治不了什么（它序列化合并，不负责重封收据）。

## 未发布 — 2026-12-08（执行令七：反自证闭环的判定器建成了，它现在判我们不完整）

- **六问判定器**：`tools/ecosystem_selfcheck.py` 把令七 §3 的六个循环信任问题逐条问一遍，答不出来的记 `UNKNOWN` 并**以退出码 2 结束**——把"问不出来"从"没消息"变成"非零"。这是本仓第一次让"跳过"在工具层面有成本。
- **实测（2026-12-08，本机）**：`2 pass / 1 fail / 3 unknown`。PASS：节点运营主体互异（2 条记录 2 个主体）、35 条相对引用全部存在。FAIL：`uibc_core/verify.py` 与 `tools/verify-js/verify.mjs` 作者集合交集非空——**同一作者的两套实现是第三方执行，不是独立实现**。UNKNOWN：跨仓循环、ORB 自证、AITB 自证，三项都因为组件不在可复算范围内，这台机器上问不出来。
- **八个测试**钉住三件事：一个运营者两个名字必须 FAIL；同作者两实现必须 FAIL；有 `UNKNOWN` 时主流程必须退出 2 而不是 0。
- **`docs/ECOSYSTEM-TRUST.md`**：组件登记（九字段，能填的填、不能的写未登记）、四层独立架构、十种故障注入的可模拟性、八个信任维度的反例、统一报告十五格（8 有 7 无）、十条不变量、§10 验收 A–H。结论写死为 **INCOMPLETE**。
- **故意不接进 CI**：它现在必然非零退出（1 或 2），接进去会让每次合并变红。等 §10 的 C（独立实现）与 H（独立复核）有实质进展再接，这一条写在页面上，不留在心里。

## 未发布 — 2026-12-08（跑但不设成必需的检查等于建议，当天红过三次）

- **证据**：同一天，`#776` 带着红的 `sdist-self-check` 合进了 main——版本门开始读 `COMPATIBILITY.md`，而 sdist 从来没装过这一页——因为 main 当时只把 `test (3.13)` 与 `second-implementation` 设成必需检查；随后 `#787`、`#790` 改动了被哈希的文件却没有重封收据，也照合，main 在 `test (3.13)`、`test-with-extras`、`second-implementation`、`container-check` 上一起红（三个 job 的报错都是同一句：收据描述的树与这棵树对不上）。一个会跑、但不在必需列表里的 job 只是**建议**：它可以在合并提交上红，合并照过。
- **必需检查 2 → 4**：`test (3.13)`、`second-implementation`、`container-check`、`sdist-self-check`，`strict` 不变。这条是用 `PUT /repos/UIBC/uibc-core/branches/main/protection` 落到仓库上的，不是只写进文件。
- **但一个只在它喜欢的路径上才报告的检查，不能被设成必需**：`container-check` 原来只在 pull request 碰到 `docker/**` 等文件时才跑，其余 PR 上它根本不出现——设成必需会挡住所有合并，不设成必需则容器宣称恰好在最容易破它的改动上没人验。所以 `docker-verify.yml` 的 `pull_request` 触发去掉了路径过滤，每个 PR 都跑，再把它设成必需。
- **判器跟着改**（`tools/check_branch_policy.py`）：`PROMISED_CONTEXTS` 从"两个名字"变成"名字 + 它守的承诺"，缺哪个就点名哪个承诺会漏——`sdist-self-check` 缺了，原话是 "the package an installer receives being able to check itself can be red on the merge commit and the merge still goes through"。反过来也判：必需列表里出现一个没写进 `PROMISED_CONTEXTS` 的名字，同样报错——要么它守的承诺该写进来，要么它在没有理由地挡合并。
- **测试**：`tests/test_branch_policy.py` 6 项 → 7 项，新增"必需但没有承诺"的漂移案例，`GOOD` 载荷改成今天真实生效的四项。
## 未发布 — 2026-12-08（执行令六：断网可验证、备份演练、DCO、分支策略常量漂移）

- **断网可验证从论述变成测试**：`tests/test_offline_verify.py` 用 `sitecustomize` 令 `socket.connect`/`connect_ex`/`create_connection`/`getaddrinfo` 全部抛异常，在该阻断下跑 `uibc demo` 与完整 `keygen→init→register→event→evidence→submit→verify` 链路，**并跑一条真联网命令要求它失败**。后者是负控：没有它，"通过"无法区分"确实不需要网络"和"阻断根本没装上"。
- **备份演练反问出一个坏备份**：对推送用的克隆直接 `git bundle --all` 再 `clone`，报 `remote did not send all necessary objects`——那个克隆是浅克隆（66 提交，`.git/shallow` 指着 `8d3f55a`），**文件存在、大小正常、退出码 0，但恢复不了**。`git fetch --unshallow` 190.9s 补齐到 1040 提交后，9.3 MB 的 bundle 在 21.2 秒内恢复成一个能跑 `[8/8]` 的环境（4.7s clone + 11.6s venv + 3.8s 离线安装 + 1.1s demo）。目标与读数写进 `docs/BACKUP-RESTORE.md`；同机同人不算灾难恢复，页面上直说。
- **DCO 落地**：`tools/check_dco.py` 要求每个提交的 `Signed-off-by` 与作者身份一致（地址大小写不敏感、bot 按登录名豁免），四个用例把正控与负控都钉住（无 trailer 拒、错人签拒、正确签过、bot 免）；`.github/workflows/dco.yml` 在 PR 上跑。`CONTRIBUTING.md` 写明它证明的是"谁声明自己写的"，**不是**签名认证。
- **一处判断作废（记下来比删掉有用）**：我基于旧基线读到 `tools/check_branch_policy.py` 只认两个必需检查，判它是「判器与线上设置漂移」。拉取最新 main 后确认 **#788 已经修了，而且修得更彻底**（`PROMISED_CONTEXTS` 把每个检查连它守的承诺一起写死，还反向判「必需但无承诺」的漂移）。本轮的补丁因此撤销，改用 main 的版本——同一件事不要留两份互相覆盖的结论。
- **节点登记表补到九列**：`docs/EXTERNAL-NODES.md` 新增分类与九列表。能自己核实的三格（软件版本、验证器版本、最近验证时间）填了；对方侧的信任锚、数据保存策略、责任渠道写"未登记（须运营方提供）"——代填就是伪造。

## 未发布 — 2026-12-3（把 `trusted-verify` 的红线写成逐例读数）

- **一条红线只有名字，没有理由。** `trusted-verify` 的作业设计是对的：用**基线树**的判器判本分支的 58 个用例，分支改不了判自己的尺子。但它红了只印「有几个用例不一致」，理由只存在于 CI 日志里。
- **新增** `tools/trusted_verify.py`：导出基线树（`git archive`），在一个工作目录就是基线树的独立解释器里跑它的 `verify`，逐例与本树 `conformance/manifest.json` 比对；`--write` 把读数与页面落下，`--check` 要求基线 sha 与页面都能重算。
- **实测读数**：基线钉在 `1be320c5e4fa…`（与 `origin/main` 的 merge base），基线判器版本 **0.5.8**，58 例里 **3 例不一致**：
  - `04`、`05` 基线判 `FAIL`、清单期望 `INCONCLUSIVE`；
  - `06` 基线判 `FAIL`、清单期望 `PASS`；
  - 共同原因是 `S7`/`S8` 摘要对不上 + `S1` 明确写着 `this package declares min_verifier_version='0.5.9'; verifier is 0.5.8, below the floor`。
- **这说明红线不是「用例错了」，而是「基线还停在 0.5.8」**：这三个用例是 0.5.9 才成立的，基线判器按旧版摘要规则算 `evidence_index_digest` 与 `checkpoint_head`，必然对不上。合并 PR 就是把基线挪到 0.5.9——这也解释了为什么只有合并能让它转绿。
- **CI**：`trusted-verify.yml` 在使用例步之后加一步 `if: always()` + `continue-on-error: true`，用同一个基线 sha 跑本工具，把「哪例、哪条检查、判器版本」印进日志；这一步**不参与判定**，判定仍由上面那个 oracle 步做。
- **测试**：新增 `tests/test_trusted_verify.py`（不一致必须点名、页面必须印出非 PASS 的检查、全一致时判词干净、基线 sha 必须进读数、限度不得把用途例说成错）。
- **限度**：这是「本树对那个基线」的事实，不是「用例本身错」；基线一动读数就要重算。

## 未发布 — 2026-12-3（128–135 终于推上去了；CI 当场抓到两个真问题）

- **推送成功**：`889a3ef..ccb8c05` 八个提交进 `fix/p0-02-index-digest-scope`，PR #636 head 从 `fbd9b39` 变成 `ccb8c05`，`mergeable=True`。跨机传输走 `git bundle`（`889a3ef..ccb8c05`，381,857 B）而不是补丁：公司机 `core.autocrlf=true`，在 LF 补丁上 `git apply` 全部 hunk 失败（实测 15 个文件）。bundle 传的是对象，字节不经工作树。
- **CI 35 项里 4 项 `trust-chain` 全红**（3.10/3.11/3.12/3.13），日志一行 `NEGATIVE FAIL (not caught on )`：结论是空的。原因不是判据错，是**找解释器的方法错**——`setup-python` 把解释器装成 `python`，`shutil.which("python3.12")` 找不到，四个版本一个都没跑，`ran_count=0`。修法：`find_python` 先试 `python3.X`/`pythonX.Y`，再允许「运行本工具的这个解释器」在版本相符时算命中。
- **同一次修复暴露第二处**：判词在「抓住了但有连带红」时输出 `not caught on `（空列表），把 `caught but other steps also red on …` 的真实情况印成看起来像没抓住。现在三种情况分开印：全干净 / 漏抓（列版本）/ 抓住但有连带红（列版本）。在没装 `verify` 依赖的裸解释器上实测得到 `caught but other steps also red on 3.11, 3.13`——bundle 与 loop 因缺 cryptography 变红，这正是 CI 作业要装 `verify` extra 的原因。
- **测试**：`tests/test_trust_negative.py` 补两条——连带红必须在判词里点名；CI 那种「只有 `python` 在 PATH」的情形必须能认到自己的版本。
- **限度**：`trusted-verify` 仍红（按设计，要合并 PR 才转绿）；`independent_party_runs` 仍 0。

## 未发布 — 2026-12-3（每个解释器上各插一个已知失败，看链能不能抓住）

- **四列全绿只证明链不崩。** 一个解释器上「每步都返回 0」和一列真绿长得一模一样；上一轮的矩阵对此没有任何分辨力。
- **新增** `tools/trust_negative.py`：对每个能找到的解释器，把整棵树做硬链接副本（32 MB 不真拷贝），把 `docs/mail-channel.json` 里的 `channels.pull_request.runs` 由 0 改成 1（`totals.accepted` 仍为 0），再跑整链。**要求恰好 `channels` 一步红**——只判「有没有红」会放过连带红，只判「文件能不能解析」会放过假绿。
- **实测**：3.10、3.11、3.12、3.13 四列全部 `caught=yes`、`nothing else went red=yes`，判词 `caught on 4 of 4 versions here`。插的是数与数之间的不一致，不是删文件。
- **CI**：`trust-chain` 矩阵每个版本在 `--check` 之后多一步 `python tools/trust_negative.py --all`。在 CI 里每个作业只装一个解释器，找不到的打印 `not installed`，不折算成通过。
- **限度照写**：这证明「树被弄坏时链会红」，不证明「主张被弄坏时链会红」，也仍无外人跑过。
- **测试**：新增 `tests/test_trust_negative.py`（抓住即通过、漏掉即红、连带红不算干净抓住、缺解释器不算绿、插的是数字不是删文件、读数须写明它不证明什么）。

## 未发布 — 2026-12-3（整链在四个解释器上真跑，并把 CI 改成四版本矩阵）

- **上一轮的「全绿」只证明了一个 Python。** 一条判据链如果在 3.12 上绿、在 3.10 上红，那它守不住任何东西；而上一轮的 CI 作业把解释器写死成 3.12，四版本矩阵只有 `test` 作业有。
- **新增** `tools/trust_matrix.py`：对 3.10–3.13 每个能找到的解释器跑一遍 `trust_check.py --all --json`，写 `docs/trust-matrix.json` 与 `docs/TRUST-MATRIX.md`（八步 × 四列一张格）。**没装的那个版本印 `not run`，绝不计为绿**；一个版本红即整格红。
- **实测**：本机四个解释器（3.10.?, 3.11, 3.12, 3.13 由 uv 装）四列八步全 ok，判词 `green on 4 of 4 versions here`——这是真跑出来的，不是按平台推的。
- **读数去掉解释器版本与计时**：`trust_check.json` 不再存 `python` 字段。原因是被测对象必须跨版可比——同一份页面在 3.10、3.11、3.13 上 `--check` 都 OK（实测），一旦把版本写进读数，提交的读数就只能在写它的那个版本上通过。
- **CI `trust-chain` 改为 `3.10/3.11/3.12/3.13` 矩阵**（`fail-fast: false`），每个版本各跑 `--all` 与 `--check`。**这几个 CI 运行尚未观测**：`ci_matrix.observed=false`，因为提交还没推。
- **限度照写**：四列是「一台机器、四个解释器」，不是四个平台；仍无外人跑过，`independent_party_runs` 仍是 0。`trust_matrix --check` 只对同机有意义的——别人的机器上少一个解释器，格子自然不同，所以它不进 CI。
- **测试**：新增 `tests/test_trust_matrix.py`（缺解释器不得计绿、一个红即整格红、一个都没装不算通过、页面须列四版本并写明「CI 未观测」、读数不许出现路径与计时）。

## 未发布 — 2026-12-3（一条命令跑完整链，并把它放进 CI）

- **规则越加越多，能一起变红的地方却没人跑过。** 124–132 轮各加了一条 `--check`，它们只在我这一台机器、一个 shell 里绿过；外人要复跑得先知道顺序（bundle → arrivals → 第三只表 → 槽位 → 闭环 → 公式 → 两道门 → 站位）。
- **新增** `tools/trust_check.py`：`--all` 按依赖顺序跑八步，任何一步非零即整体 `pass=false`，只输出一行总判词（`all steps agree` 或 `red: …`）；`--write` 记下这台机器看到的八行与解释器版本，`--check` 与该提交比对。
- **读数里不放时钟**：只存每步的名字、通过与否、最后一行输出、以及 Python 版本——存计时会让同一条读数每跑一次都不一样，跨机就没法比。
- **CI 新增作业 `trust-chain`**（ubuntu，装 `verify` extra，因为它要跑随包 `verify.py`）：`python tools/trust_check.py --all` 与 `--check` 两步。此前八条规则没有任何一条进过 CI。
- **限度照写**：全绿只代表「八步在这一台机器上互相自洽」，不代表任何外人跑过；`independent_party_runs` 仍是 0。缺依赖（如没装 cryptography）会让 bundle 与 loop 变红——这正是这一步要暴露的，而不是被吞掉。
- **测试**：新增 `tests/test_trust_check.py`（步骤顺序固定、任一步红则总判红、全绿才写 all steps agree、读数不许出现计时字样、页面必须列出八步与一条判词）。`ruff check .` 全绿。

## 未发布 — 2026-12-3（站位页自己说明数字的出处，并在公式对不上时变红）

- **同一件事写了两处。** 公式在 `standing-formula.json` 里算、站位页在 `our_standing` 里另印一遍，两处各自表述早晚会漂——一个改了、另一个没改，页面看上去仍然理直气壮。
- **站位页加一行来源**：`counted by the formula, recomputed from the receipts and the two logs: N（读数自称 M，不一致 K）- agrees_with_the_formula`。数字取自公式读数，不在站位里另算。
- **`our_standing --check` 加一条判据**：公式 `agrees` 不为真时直接红，并打印 `STANDING DRIFT: the page would print a count the formula does not support`。也就是说：页面印的数必须能被公式复算出来，否则不许绿。
- **限度照写**：这条只保证「页面上的数 = 公式算的数」，两条都仍然只说明「零是空椅」，不说明任何人独立过。`independent_party_runs` 仍是 0。
- **测试**：站位测试新增「页面必须写出数字来源」「json 必须带 formula 判据（agrees/status/counted 与 claimed 相等）」。

## 未发布 — 2026-12-3（把计数锁成一条公式，并让改一个布尔就变红）

- **上一轮只把两个数分开放，没把「什么才算数」写死。** 槽位里 `counted_as_independent` 是一个存下来的布尔值——它是最容易被手改的东西。这一轮把它写成公式并从文件重算：

      counted = accepted ∧ bracketed ∧ not one of our own dry runs

- **新增** `tools/standing_formula.py` 与 `docs/standing-formula.json` + `docs/STANDING-FORMULA.md`：从回执字节、`ARRIVALS.json`、`PROVIDER-EVENTS.json` 重算每一张，再和 `independent-run-slot.json` 里存的值逐行比对；不一致逐条点名。
- **负例是这一轮的重点**：一张邮寄回执（无窗口）被人把 `counted_as_independent` 手改成 true → 重算为 false → 页面与 `--check` 直接红（`probe.caught=True`）。改一个布尔不再能让数字变大，只会让树变红。
- **`--check` 三条同时成立才绿**：页面/读数可重算、`mismatches` 为空、`claimed_counted == counted`。
- **限度照写**：它只把「读某个布尔」换成「跑一遍公式」，不让人变独立——名字仍是自述，窗口只把文件放进时间，不证明命令跑过。`independent_party_runs` 仍是 0。
- **测试**：新增 `tests/test_standing_formula.py`（邮寄回执不计数、手改布尔被点名、探针必须 caught、读数与重算一致、页面与重绘一致、页面必须写出公式）。`ruff check .` 全绿。

## 未发布 — 2026-12-3（两道门两个数：邮寄回执单独成一条读数，站位页分开印）

- **上一轮把窗口接到计数上，但只有总数为 0 时才看得清。** 一旦真有人寄回执，`receipts_accepted` 会把「走 PR、有时间窗」和「邮寄、无时间窗」加成一个数，后面任何人做汇总都能顺手把弱的那道门说成强的。这一轮把两个数分开印。
- **新增** `tools/mail_channel.py` 与 `docs/mail-channel.json` + `docs/MAIL-CHANNEL.md`：「走 PR」与「邮寄」两行，各自的 `runs`、需要什么、到底算什么；总数只作为校验式出现（`bracketed + unbracketed == accepted`），`--check` 在这条不成立时直接红。
- **站位页加一行**：`pull request **N** / mail **M**`，并写明两者从不相加；邮寄那个数只是「带着名字的说法」，不是被放进时间里的运行。`independent_slot` 块多 `runs_bracketed / runs_unbracketed`，数值取自槽位读数，不在这里另算。
- **为什么值得单独做一页**：槽位目录里两类文件长得一样、状态都是 `accepted_self_declared`，唯一的区分在读数里的 `bracketed` 字段。把区分放在一张表上，比放在一句「请注意」上便宜。
- **测试**：新增 `tests/test_mail_channel.py`（读数与重算一致、页面与重绘一致、两个数取自槽位、两数之和等于收下数、页面必须有两条门、站位页必须分开印）。`ruff check .` 全绿。
- **数字仍是 0**：没有人寄过回执，两道门都空；这一轮改的是**以后不会被加错**的形状，不是把 0 变大。

## 未发布 — 2026-12-3（槽位第九条：没有窗口的回执收下也被记成「无处可放」）

- **上一轮给到达配了第三只表，但没有把它接到计数上。** `arrival-third-clock.json` 会判出 `inside / before / after / unbracketed`，槽位却照样把每张形状合格的回执记为一次运行——「窗口内」和「邮寄无窗口」在计数上一样重。
- **槽位加第九条规则**：回执被收下时，拿它的到达记录去 `PROVIDER-EVENTS.json` 里对窗口；`bracketed=true` 才 `counted_as_independent=true`。邮寄进来的回执仍然**收下**（它是别人的一句话），但记成 `unbracketed`，并明写「没有任何本仓之外的东西能把它放进时间里」。输出多 `receipts_bracketed / receipts_unbracketed`，`accepted` 行多 `bracket_status / bracketed / bracket_why / counted_as_independent`。
- **一个不由我挑的探针**（`docs/outsider-loop.json`）：同一张合格回执，到达记到 PR #9101 的窗口内 → `bracketed=true`、`counted_as_independent=true`；去掉 PR 号 → `bracketed=false`、`counted_as_independent=false`。闭环条件同时要求这两半都成立，任何一半反了 `loop_closed` 立刻变 False。
- **规则的边界照写**：窗口来自 provider，抓取的人仍可同时改 `ARRIVALS.json` 与 `PROVIDER-EVENTS.json` 来自洽；改不动的只有 API。`independent_party_runs` 仍是 0，因为**没有人**寄过回执，不是因为判得松。
- **测试**：槽位新增「窗口内计数、邮寄不计数且名字叫 unbracketed」「页面必须写出第 9 条」；闭环新增「窗口探针三态」。两文件 39 条全过，`ruff check .` 全绿。

## 未发布 — 2026-12-3（给「到达」再加一只改不动的表：拉请求的开合窗口）

- **上一轮让到达时刻进了读数，但那只表是我们自己写的。** `ARRIVALS.json` 说「文件何时落地」，写它的人可以写任何时刻。这一轮找一个它改不动的来源：**一个拉请求有 GitHub 给的开与合两个时刻**，凡是记成「从这个 PR 进来」的到达，必须落在这两个时刻之间。
- **新增** `tools/arrival_third_clock.py` 与 `docs/independent-runs/PROVIDER-EVENTS.json`（`schema=uibc-provider-events/1`）：`--fetch N` 从 API 取一枚 PR 的 `created_at / updated_at / merged_at / head_sha`，`--write` 出 `docs/arrival-third-clock.json` 与 `docs/ARRIVAL-THIRD-CLOCK.md`，`--check` 离线复跑。`record_arrival.py` 加可选 `--pr`，让到达记录能说明「从哪个 PR 进来」。
- **四类判定**：窗口内 → `inside`；早于开 → `before_the_pull_request`；晚于合（或最后更新）→ `after_the_pull_request_closed`；没有 PR 或 PR 没抓过 → `unbracketed`（点名，不放过）。`--check` 在 `before/after` 非零时**直接红**。
- **四个不由我挑的探针**（页与读数里逐条列出）：窗口内 → inside；早三天 → 拒；晚三天 → 拒；邮寄无 PR → unbracketed。
- **真实数据**：`#636` 的 `created_at=2026-12-02T15:26:40Z`、`updated_at=2026-12-03T11:26:00Z`、`merged_at=null`，原样抄自 API 文档并在文件里写明抓取来源与时刻；谁都可以 `--fetch 636` 再 diff 一次。
- **限度照写**：这是**边界，不是证明**。邮寄进来的回执没有窗口；同时改 `ARRIVALS.json` 与 `PROVIDER-EVENTS.json` 的人仍能自洽地撒谎——改不动的只有 API 自己吐出来的那份。`independent_party_runs` 仍是 0。
- **测试**：新增 `tests/test_arrival_third_clock.py`（提交读数与重算一致、页面与重绘一致、provider 值逐字保留、窗口内外三类判定、合并后用合并时刻、无 PR 记 unbracketed、未抓过的 PR 不被静默信任、四个探针落位）；`record_arrival` 的 `--pr` 与槽位排除 `PROVIDER-EVENTS.json`（当成回执会把台账自己算成缺口）。`ruff check .` 全绿。

## 未发布 — 2026-12-3（给「落地」也记上时刻：回执说的运行时间，不得晚于它被收下的时间）

- **上一轮给回执记了「花掉时刻」，但那个时刻是回执自己写的。** 写的人可以把时间填成任何晚于挑战发出日的值——126 轮已经把这条边界量出来了（`challenge_probe` 仍被收下）。这一轮换一只表：**合并者记下文件何时到达**，回执改不了这只表。
- **新增到达台账** `docs/independent-runs/ARRIVALS.json`（`schema=uibc-arrivals/1`）与 `tools/record_arrival.py`：`--file PATH --arrived ISO --commit SHA` 记一条，拒绝「到达早于运行」（`a run cannot happen after the file about it arrived`）、拒绝同一文件重复登记；`--write` 生成 `docs/ARRIVALS.md`，`--check` 双向核对（每条回执有到达记录、每条到达记录有回执）。
- **槽位加第八条规则**：回执必须在到达台账里有记录，否则拒收（`no arrival is recorded`）；且 `run_at_utc` 不得晚于 `arrived_utc`。被收下时 `accepted` 行新增 `arrived_utc` 与 `arrived_after_run_seconds`，`challenge.arrivals` 块报 `recorded` 与 `receipts_without_an_arrival`；`time_rule` 文案改为「**不早于发出、不晚于落地**」。
- **新探针 `arrival_probe`**（`docs/outsider-loop.json`，`--check` 离线复跑）：一张本身合格的回执，被登记为「在它声称的运行之前就已到达」→ **拒收**。闭环条件同步加一条。
- **限度照写**：到达时间是**我们这边**记的，它约束的是「文件落地的时刻与文件里写的运行时刻的顺序」，不是「命令真的跑过」。合并者若把到达记错，读数会跟着错——所以这条只算第二只表，不算执行证明；`challenge_probe` 的剩余边界没有变。
- **测试**：槽位新增「没有到达记录的回执不计数」「声称的运行晚于落地被拒」「被收下时两只表都记（issue→run、run→landed）」「到达台账可重建、倒填被拒」；闭环新增「运行晚于落地被拒」；`tests/test_foreign_to_product.py` 的轮次表补 127。全量按文件子集跑通，`ruff check .` 全绿。

## 未发布 — 2026-12-3（给每枚挑战记上发出时刻，给每张回执记上花掉时刻，并拒收「早于挑战存在」的回执）

- **上一轮把挑战变成一本账，但账上只有「发了几枚、花了几枚」，没有时间。** 于是「发出后 3 秒就被用掉」和「发出后一周才用掉」在读数里长得一样，而这两件事的含义完全不同：前者像脚本，后者才像人。
- **槽位加第七条规则**：回执必须用 `%Y-%m-%dT%H:%M:%SZ` 写清 `runner.run_at_utc`，且**不得早于**它回显的那枚挑战的 `issued_utc`。写不清时间、或声称在挑战发出之前就跑完的回执，一律拒收（`a run cannot precede the value it echoes`）。
- **被计下时记两个时刻**：`accepted` 行与 `challenge.spent` 都带 `issued_utc`、`spent_at_utc`、`lag_seconds`。现在没有真回执，`spent=[]` 是空表；等第一张真回执进来，这里就有「晚了多少秒」这个数。
- **两个探针**（`docs/outsider-loop.json`，`--check` 离线复跑）：
  - `backdating_probe`：把包里那张真回执的运行时间改到 2020 年 → **拒收**，理由是它早于 `bundle` 的发出日；
  - `challenge_probe` 升级：一个读了包、算了 nonce、并声称「发出后 1 秒」的手打回执 → **仍被收下**。时间规则挡住的是「倒填」，不是「编造」，这条边界照写不藏。
- **不宣称因此得到执行证明**：时间与挑战都是公开的，手打的人可以填任何晚于发出日的时间。挡住的只有自相矛盾的那一类。
- **测试**：槽位新增「倒填的回执被拒 / 时间写不清被拒」「被计下时记下 issued/spent/lag（一天=86400 秒）」，闭环新增「早于挑战的回执被拒」；六个文件、跨迁移台账与站位，全过。

## 未发布 — 2026-12-3（挑战从「每版包一枚」改成「每次邀请一枚」，并记下发出与花掉）

- **上一轮的挑战只有一个**：包里的 `CHALLENGE.json` 是这一版包的，所有回执都对着它。这对一版包够用，对邀请不够用——两个人同时被邀请时没法各给一枚，也没法说「这枚是周二发出、周二花掉的」。
- **新增挑战台账** `docs/independent-run-challenges.json`（`schema=uibc-challenge-ledger/1`），由 `tools/issue_challenge.py` 从 `docs/independent-runs/CHALLENGE*.json` 逐字节算出来：每枚的 `id`、文件、摘要、发出日期、及两个案例各自的派生 nonce。**台账里没有的摘要，槽位一律拒收**——回执要回显一枚「真被发出过」的挑战，而不是一个形状对的数。
- **发一枚邀请挑战**：`CHALLENGE-invite-1.json`（`issued_utc=2026-12-03T00:00:00Z`），`verify.py` 新增 `--challenge` 参数，收到邀请的人把它传进去，回执的 `challenge.file` 就会写这枚的名字（而不是默认的 `CHALLENGE.json`）。包本身**只发这一版包的那一枚**，邀请挑战是发给某个人的，不随包给所有人。
- **槽位从「一个值」变成「一本账」**：计数键从 `(nonce, case)` 改成 `(challenge_id, case)`，输出多了 `issued / consumed / open`；同一枚挑战被第二张回执再兑一次，拒收语里点名是哪一枚（`challenge 'invite-1' was already spent on case '01-allow' ...`）。
- **四个新探针实测**（`docs/outsider-loop.json`，`--check` 离线复跑）：① 一个形状完整、摘要却没人发出过的挑战 → **拒收**（`was never issued`）；② 同一案例，一枚包内挑战 + 一枚邀请挑战 → **两张都计**（`both_counted=2`）；③ 邀请那枚的第二份拷贝 → **只计 1**；④ 台账记下这一轮花了哪枚（`spent_by_this_run=["bundle"]`，邀请那枚留着没花）。
- **包重发**：`verify.py` 与 README 改了（多 `--challenge` 与一段「如果你收到挑战文件」），zip sha256 由 `05481fa7…` 变为 `731b5841…`，`file_count=17` 不变、`selfcheck` 仍两案如约。
- **限度照写**：一枚挑战是「运行之前就存在、且只兑一次」的凭据，不是执行证明；读得到台账的人仍能自己算 nonce 再手打，`challenge_probe` 那条剩余边界没有变。
- **测试**：`tests/test_independent_run_slot.py` 新增「没人发出的挑战被拒」「邀请挑战兑自己那次运行、且两口并行各计一张」「台账由挑战文件重建、目录里每枚都在账上」「包里只有包的那一枚、不带邀请那枚」；`tests/test_outsider_loop.py` 新增「没人发出的挑战」「两份邀请两次运行」「台账记下本轮花了哪枚」；四文件 57 条全过。

## 未发布 — 2026-12-3（发一个挑战：手抄的回执被拒收，并把剩下那道边界量出来）

- **上一轮量出的洞：一张照模板抄的回执能被收下**。根因不是校验不严，是回执里的每个字段都在公开处——抄一遍即可。这一轮给包**发一个挑战**：`docs/independent-runs/CHALLENGE.json` 随包发（同一份字节被槽位读取，靠 sha256 对齐），`verify.py` 回声它的摘要与按案例派生的 `nonce`。
- **槽位加两条规则**：第五条要回执的 `challenge.sha256` 等于当前开放的挑战、`challenge.nonce` 等于该案例被发的那个；第六条一个挑战对一个案例只计一次，**同一张回执的第二份拷贝被拒**而不是叠加。
- **三个探针都是真跑出来的**：照模板抄（没开包）→ **被拒**（`does not echo the open challenge`）；照抄但读了 `CHALLENGE.json` 并把 nonce 派生出来 → **仍被收下**，记为剩余边界 `challenge_probe`；同一张已计回执写两遍 → **只计 1 张**，第二张 `already spent`。
- **不宣称闭合**：挑战是公开的，会读包的人照样能算出它。这一轮关掉的是「没读包就抄」和「重复提交」，关不掉「读了代码再编」，后者写进读数、页与站位页。
- **包因此重发**：`file_count=16 → 17`（多 `CHALLENGE.json`），zip sha256 变为 `05481fa74844e2d1…`；`docs/outsider-bundle.json`、`docs/outsider-loop.json`、`docs/independent-run-slot.json` 与三张页重出。
- **测试**：`tests/test_independent_run_slot.py` 补「没开包的回执被拒」「一挑战一案例只计一次」；`tests/test_outsider_loop.py` 改 `fabrication_probe.accepted=False`，并新增「读数包的人仍被收下」「第二份拷贝被拒」；三文件 29 条全过，`ruff check .` 全绿。

## 未发布 — 2026-12-3（把「手抄回执也能过」那条洞收窄成一个可量出的边界）

- **上一轮量出来的洞**：`fabrication_probe.accepted=true`——槽位收下了一张把字段抄一遍、什么都没跑的回执，因为回执里没有任何东西要求「跑之前就存在」。这一轮给槽位加一条前提：**回执必须回显一个跑之前就发出、且不在模板里的挑战**。
- **挑战**：`docs/independent-runs/CHALLENGE.json`（`schema=uibc-run-challenge/1`，一枚 `nonce`），随包一起发——`tools/outsider_bundle.py` 在打包时把它复制进 `docs/outsider-bundle/`，槽位读的就是同一份字节。回执里的 `challenge.nonce` 由 `sha256(挑战字节 + "|" + 案例名)` 前 32 位得出，**每案例一枚、只计一次**。
- **三条规则新增**：⑤ `challenge.sha256` 必须等于当前挑战；⑥ `challenge.nonce` 必须等于该案例的派生值；⑦ 同一案例的第二份拷贝按「挑战已花掉」拒收（`build()` 里按 slot 内容判，不是单文件判）。
- **三个探针实测**（`docs/outsider-loop.json`）：抄模板、没读包 → **拒收**（`does not echo the open challenge`）；读了 `CHALLENGE.json` 再手打 → **仍被收下**（挑战是公开的，这是剩下的边界，照写不藏）；同一张已计回执写进槽位两次 → **只计 1，第二份拒收**。
- **包重发**：`file_count=17`（多 `CHALLENGE.json`），zip sha256 `05481fa7…`，`selfcheck` 仍两案如约、且这次还检查「回执确实回显了挑战」。
- **槽位与站位页**：`docs/independent-run-slot.json` 多了 `challenge` 块（路径、摘要、每案例派生 nonce）；`slots=1`、`receipts_found=0`、`receipts_accepted=0`、`occupied=false` 不变——**椅子还是空的**，`independent_party_runs` 仍是 0。
- **说清收窄了什么、没说什么**：收窄的是「从没打开过这个包的回执」与「同一张回执的第二份拷贝」；**没有**因此获得识别伪造的能力——读代码的人仍能自己算出挑战并手打一张，这条写进 `challenge_probe.meaning` 与站位页。
- **本轮自己弄红过一次 CI，原因写下来**：在 Windows 上生成读数时，`Path.write_text` 的文本模式把 `\n` 翻成 `\r\n`，于是写在仓里的 zip 摘要是「CRLF 版」的，CI 从 LF 检出重建得到另一个 zip，判它过期。新增 `tools/lfwrite.py`（`write_bytes` + `\r\n→\n`），包、槽位、闭环、站位、迁移台账五个生成器的写盘全走它；加一条测试**在 Windows 上也要求生成的包里没有一个 CRLF 字节**——这条测试就是「下次再犯会当场红」的那条。

## 未发布 — 2026-12-3（补推之后 CI 的 lint 红了：两个未用导入，真的修掉）

- **推送成功后看 CI，`lint` 是失败（19 success / 2 failure / 1 skipped，另一失败是设计内的 `trusted-verify`）**。本地按 `ruff==0.17.6` 复现：`tools/independent_run_slot.py` 与随包 `docs/outsider-bundle/verify.py` 各有一个未用 `import sys`。
- **修在生成器上，不在生成物上**：包里的 `verify.py` 由 `tools/outsider_bundle.py` 的模板生成，只改生成物下次重建就会被覆盖；所以改模板、重打包（`file_count=16` 不变，**zip sha256 变为 `0ddd8f8f…`**），并重出 `docs/outsider-bundle.json`、`docs/outsider-loop.json`、`docs/independent-run-slot.json`。
- **本地 `ruff check .` 全绿**（0 errors）；相关测试 31 条全过。

## 未发布 — 2026-12-3（对手的读数改成从它自己的字节里数，并更正我们自己算错的一处）

- **此前对手的数字是「读一遍、记在散文里」**。这一轮把它的三个源文件逐字节存进 `docs/peer-snapshots/aac-20261203/`（`INTEROP.md`、`IMPLEMENTATIONS.md`、`PYPI.json`），读数从快照里数出来，`--check` 离线可复跑；快照被改动而读数没重建，检查就红。
- **更正我们自己的一处错**：2026-12-03 那份读数写「9 行带公开记录」，按表逐行重数是 **8**——多出来那行是表头的图例（`| ran & verified | result is on the public record…`），是定义不是条目。更正写进 `docs/competitor-readings/aac-20261203.json` 的 `corrected` 块与新读数，**没有悄悄改数**。
- **读到的对手现状**：PyPI `0.19.0`／25 个发布／最新上传 `2026-11-22T03:43:32Z`；元数据里自带 `draft-mih-scitt-agent-action-capsule`；**4 种语言都已发布**（Go 0.26.0、Python 0.19.0、Rust 0.15.0、TypeScript 0.17.1）；第三方实现表 12 行，其中 4 行有自己的向量集。
- **站位页跟着换成快照数**：独立第三方跑 8（我们 0）、语言 4（我们 3）——**判决不变，两轴仍是 behind**。
- **读数/页**：`docs/peer-reading-20261203.json`、`docs/PEER-READING-20261203.md`；工具 `tools/peer_snapshot.py`（`--fetch` 取快照、`--write` 出读数、`--check` 复跑）；测试 `tests/test_peer_snapshot.py` 6 条（离线逐字节复跑、快照在仓里、图例行不计数、9→8 更正被记录、四语言版本号、改快照会改读数）。
- **不读的照旧写清**：它的 `vectors/` 目录（GitHub API 从本机 403）、测试数与嵌套上限（仍用 2026-11-18 的旧测值，不重测）。

## 未发布 — 2026-12-3（第三种语言真的跑起来：Go 独立判那两个案例）

- **站位页上「验器语言」这一行原本写 2（Python、JavaScript）**。这一轮把第三种语言做成能跑的：`tools/verify-go/` 的 Go 检查器读同样四个文件，自己重算规范化、sha256、Ed25519 验签。
- **它撞上了我们自己第 113 轮记下的那个坑**：收据把整数值写成浮点（`1750089600.0`），而规范输入是 `1750089600`。Go 里按「整数与浮点同一数」处理才对齐；遇到真·非整数（`842.5`）它**拒判并报错**，不四舍五入——这条有测试。
- **两案结论**：`01-allow` → `valid`、`04-tampered` → `invalid`，与 Python 检查器逐案一致，也与 `expected.json` 一致。
- **读数**：`docs/verifier-languages.json`（`status=ran`、`cross_check.agree_with_python=true`）、`docs/VERIFIER-LANGUAGES.md`。工具 `tools/third_language.py`；Go 源码 `tools/verify-go/main.go`；测试 `tests/test_third_language.py` 6 条（逐字节复跑、`skipped` 不许当 `ran`、两案一致、非整数拒判而非取整、页里写明三种语言买不到什么）。
- **站位页跟着改**：`verifier_languages` 变成 `[python, javascript, go]`（只认「真跑过」的，不认目录存在），该轴文本改为「3 种，第三种只在两个随包案例上跑过」；**仍是 `behind`**——对手是 4。
- **限度照写**：「三种语言在同一个两个案例上一致，是一个测量在三种语言里重复，不是三种独立确认」，写进读数与页。

## 未发布 — 2026-12-3（回执得说清是对着哪一版包做的；顺手把自己那条「假回执也能过」量出来）

- **上一轮证明通道通了，但漏了一件事**：槽位只看形状与判决，**一张手抄的回执也能过**，而且它不关心回执是对着哪一版包做的。这一轮两条一起补。
- **回执绑版本**：`verify.py` 自己算 `bundle.manifest_sha256` 并写进回执；槽位要求它与**当前这一版包**的 `MANIFEST.json` 摘要逐字节相等，对不上（含没有这个字段）一律拒收。旧版包或改过字段的包做出来的回执进不来。
- **包因此重发**：`docs/outsider-bundle.zip` 重打，`file_count=16` 不变，zip sha256 变为 `5fc388aa…`，读数里记全。
- **把自己那条洞当实验量出来**：造一张「把字段抄一遍、什么都没跑」的回执，交给槽位 → **被收下**。读数写 `fabrication_probe.accepted=true` 并解释「槽位分不清跑过与抄过；收下是形状判断，不是执行证明」。**不藏这条洞，也不因此说能够识别伪造。**
- **读数/页**：`docs/outsider-bundle.json`、`docs/OUTSIDER-BUNDLE.md`、`docs/outsider-loop.json`、`docs/OUTSIDER-LOOP.md`、`docs/independent-run-slot.json`、`docs/INDEPENDENT-RUN-SLOT.md`；测试 `tests/test_outsider_bundle.py`、`tests/test_independent_run_slot.py`（8 条，新增「绑旧版本/没绑版本都拒」）、`tests/test_outsider_loop.py`（9 条，新增探针诚实性）。

## 未发布 — 2026-12-3（包里出来的那张回执，得能真的走进椅子）

- **上一轮两半各测各的**：复核包产出回执（测过），槽位判回执（测过），**没人测过第二半会不会收下第一半写出来的文件**。这一轮把两半接起来跑：把已发的 zip 解到临时目录、按邀请页的命令原样跑 `verify.py`（子进程、清空 `PYTHONPATH`）、把落盘回执交给槽位校验器。
- **结果**：`01-allow` 退出码 0、判决 `valid`、与 `expected` 一致；`04-tampered` 退出码 0、判决 `invalid`、一致；两张开箱回执照槽位规则**都被收下**，记 `accepted_self_declared`、`verified_by_us: false`。闭环成立。
- **同一张有效回执改一个字符串就被拒**：`attestation` 改成 `same_operator_dry_run` → 拒（理由「回执没说谁跑的」）；`runner.name` 改成 `unidentified` → 拒。**这两条要是哪天变成「收下」，我们一台机器就能靠改字符串占掉椅子，站位页那个 0 就不再是 0。**
- **读数不带任何时钟**：只记退出码、判决、槽位结论与拒收理由，不记 `run_at_utc`、机器名，`--check` 逐字节可复现。
- **读数里写明这不是陌生人的一次跑**：`what_this_is` 一句「run by us … not a stranger's run and does not move independent_party_runs」。
- **读数/页**：`docs/outsider-loop.json`、`docs/OUTSIDER-LOOP.md`；工具 `tools/outsider_loop.py`；测试 `tests/test_outsider_loop.py` 8 条（逐字节复跑、闭环为真、开箱回执被收下且只记 self-declared、两个案例判决如约、改标签拒、无名字拒、页里写明不是陌生人、读数不含时钟）。

## 未发布 — 2026-12-3（给独立复跑留一把空椅子，并让它不许被我们自己坐）

- **上一轮把「陌生人能跑」做到了，但回执落到哪里没说。这一轮补的是接收端**：`docs/independent-runs/` 是回执落点，`tools/independent_run_slot.py` 是到货校验器，`docs/independent-run-slot.json` 是读数。
- **四条拒收规则**：`schema` 必须是 `uibc-outsider-receipt/1`；`runner.name` 必须有值且 `attestation` 为 `self-declared`——`unidentified` 与我们自己的 `same_operator_dry_run` 一律拒收；案例必须是包里发过的那两个（`01-allow` / `04-tampered`）；判决必须与该案例 `expected.json` 一致。**我们自己写的回执进不了这把椅子**，这是规则而不是自律。
- **收下不等于核实身份**：每张进来的收据记 `accepted_self_declared`、`verified_by_us: false`；站位页的 `independent_party_runs` 仍写 0，只多一行「receipt slot: open, 0 self-declared」。把陌生人的一句话当成已核实的独立复核，正是本仓存在要防的那件事。
- **邀请页两版**（英文 `docs/INVITE-RECEIPT-BUNDLE.md`、中文 `docs/INVITE-RECEIPT-BUNDLE.zh-CN.md`）：一条命令、二十分钟、不需要相信我们；明写「要的是一条命令的输出和一张写着你名字的回执」，不要背书、不要合规声明。与既有的 RFC 9162 向量集邀请页（`docs/INVITE-ONE-PAGE.md`）分开，是两件事。
- **模板永不计数**：`docs/independent-runs/TEMPLATE.json` 字段留空、名字占位为空，校验器按文件名排除它。
- **动手前的状态是真的空**：`receipts_found=0`、`receipts_accepted=0`、`occupied=false`。这一轮的增量是「椅子、规则和拒收证据」，不是「有人坐下了」。
- **读数/页**：`docs/independent-run-slot.json`、`docs/INDEPENDENT-RUN-SLOT.md`；工具 `tools/independent_run_slot.py`；测试 `tests/test_independent_run_slot.py` 7 条（逐字节复跑、椅子空且页里说空、干跑拒收、具名回执只记 self-declared、错判决/未发案例拒收、模板不计数、案例表必须与复核包发过的一致）。

## 未发布 — 2026-12-3（让陌生人自己跑一遍：不带我们包的复核包，回执第一格写「谁跑的」）

- **站位页点过两个缺口**：验我们得装我们的包；我们的回执记了机器、从不记「谁跑的」。这一轮把两个缺口都做成机械件：一个**不 import 本仓**的复核包，和一份**每个字段都由跑的人填**的回执。
- **包里是什么**：`verify.py` 用标准库 + 一个声明依赖（`cryptography`）重实现 JCS 规范化、sha256、Ed25519 验签；两个案例（`01-allow` 应过、`04-tampered` 应不过）连同收据、签名输入、公钥、签名一起打进去；`run.sh` / `run.ps1` 一条命令跑完两个；`MANIFEST.json` 每个文件 sha256，zip 逐字节可复现。
- **回执长度不是问题，「谁」才是**：`runner.name/org/machine/os/python/run_at_utc/attestation` 全写进回执，未填名字记 `unidentified` 并标 `attestation: unidentified`——**空着等于没跑**。
- **没有依赖时不许诬告收据**：拿掉 `cryptography`（`python -S` 跑）时输出 `blocked_missing_dependency`、退出码 3，而不是判 `invalid`。把「库没装」说成「收据是假的」比不跑更坏。
- **我们自己跑的那次仍然只是 `same_operator_dry_run`**：读数里 `independent_runs` 恒为 0，页里写明「包只让独立复核**可能且留痕**，不制造一次独立复核」。
- **不检查什么也写清**：包里只有收据/签名输入/公钥/签名，没有 request/response 侧文件，所以收据自己声明的摘要不在这一包里重算——这是划的边界，不是漏的。
- **读数/页**：`docs/outsider-bundle.json`、`docs/OUTSIDER-BUNDLE.md`、`docs/outsider-bundle/`、`docs/outsider-bundle.zip`（zip sha256 记在读数里）；工具 `tools/outsider_bundle.py`；测试 `tests/test_outsider_bundle.py` 8 条（逐字节复跑、验签器不 import 本仓、两个案例一过一不过、缺依赖退 3、回执必带 runner、独立次数恒 0、zip 与读数同一哈希、每案都带 expected）。

## 未发布 — 2026-12-3（链负例外人修不了：把一句断言做成可复跑的两次实验）

- **上一轮把「链上负例没有私钥就修不了」写成了散文。这一轮把它做成实验**：凡随案例带 `chain.json` 的，一律跑两次机械尝试，读数里记下谁没被碰、它的判决变成什么、`chain.json` 钉的摘要说什么。
- **尝试一（只换签名与钥文件，不动任何字段）**：把最后一条收据用本工具生成的钥重签、把共用 `public-key.b64` 指向新钥 → **没被碰的收据全部 `RECEIPT_KEY_NOT_BOUND`**（6 个案例里 5 个有邻居，全部如此）。它隔离的是**钥绑定耦合**。
- **尝试二（钥文件保持一致，全部重签）**：一个钥签全链、`chain.json` 一字不动 → **钉住的 `prev digest` 全部对不上**（外加案例原有毛病仍在）。它隔离的是**摘要钉死耦合**。
- **两次合起来才是断言**：修一条链上的负例必须重签它，而重签只能走这两条路，每条都断掉一种耦合。页里写明「两次尝试都不是一次完整修复，合起来才排除掉完整修复可能走的两条路」——不把推论说成单次实测。
- **「我们没有私钥」也变成计数**：扫语料 516 个文件、按 `PRIVATE KEY` / `private_key` / `OPENSSH PRIVATE` 三种标记找私钥材料，**0 个**。将来谁往 fixture 里塞了私钥，这条计数就变，测试会红。
- **确定性密钥**：私钥用「案例名 + 尝试名」的 sha256 派生，所以 `--check` 能逐字节复现；随机钥会让每次跑出的摘要都不同，那样就不是读数了。
- **读数/页**：`docs/ccs-v140-chain-blocked.json`、`docs/CCS-V140-CHAIN-BLOCKED.md`；工具 `tools/ccs_v140_chain_blocked.py`；测试 `tests/test_ccs_v140_chain_blocked.py` 7 条（逐字节复跑、6/6 阻断、每条都指出断掉的耦合、私钥计数为 0、论证结构在页里、限度必须写「尚无第三方跑过」）。

## 未发布 — 2026-12-3（把负例修好再判一次：21/21 放进来了，39 条根本修不了）

- **前一轮问的是「好收据换个写法会不会被误杀」，这一轮问反面**：把他们判为 invalid 的案例**只撤销它名字里那一个毛病**，其余字节不动，再让我们的验器重判。一个修好了还被拒的案例，要么我们修错了，要么规则还在对已经不是毛病的东西开火。
- **为了让「修」成立，加了两样东西，页里写清楚它们改变不了什么**：①声明的摘要**全部从侧文件重算**，不是照抄（否则修完字段留下旧摘要，等于我们自己做假）；②**用本工具新生成的 Ed25519 私钥重签**——他们的语料不附私钥，所以修好的收据只能带我们的签名。内联 `public_key`、随附 `public-key.b64`、指纹、`config-envelope.json` 里那份指纹副本、`signing-input` 一并改写。于是「修好被放行」证明的是**语义规则过关 + 签名真验过**，不能证明他们的签名者会签它。
- **结果 21/21 全放行**：04（把 verdict 改回 `expected.original_value`）、05（月份 13 的两个时间戳换成同刻 epoch；sandbox 与 environment 的冲突改**侧文件** `runtime-context.json` 并重算 `runtime_context_hash`；response 摘要重算）、07b（丢掉多余键）、07c 五条（类型改回数字/字符串）、08a–08d（时间关系改成一个合法关系）、09a/09b/09c（指纹/算法/公钥）、11a–11c（摘要重算）、12b（空 nonce 给值）。
- **40 条没修，逐条给理由，不静默跳过**：30 条 `07a` 缺字段——原值不在案例里，补一个我们编的值就不是「修」而是「另写一张」；`05d` 两个矛盾字段谁对谁错案例没说；`06d` 的期望摘要属于没随案例发出的 L1 收据；`08e` 的 verified 与 timestamp 同时比 expires 晚 30 天，单字段改不动；`10b/10d/10e` 要求相信案例的一半或补一张不存在的收据。
- **链上三条（10a/10c/12a）是被语料本身挡住的，写成对外的发现**：链案例全链共用一份 `public-key.b64`。重签第二条会把这份文件换成新钥，于是**我们没碰的第一条立刻变成「钥未绑定」**；把第一条也重签，它的摘要就变，而 `chain.json` 钉的正是旧摘要。**没有私钥，任何外人都修不了一条链上的负例**——这是他们语料的限制，不是我们验器的。
- **顺手发现我们自己的一个坑**：`_chain_repair` 第一版对所有收据都写一次紧凑 JSON，格式变化让本来没动的收据字节也变了，于是它自己被重签、自己把链掰断；改成「只写真的改过的那条」。这条与 113 轮的 int/float 归并是同一类错误：**工具的手脚污染了被测对象**。
- **读数/页**：`docs/ccs-v140-repair.json`、`docs/CCS-V140-REPAIR.md`；工具 `tools/ccs_v140_repair.py`（`--write/--check` 逐字节）；测试 `tests/test_ccs_v140_repair.py` 9 条（21/21、60=21+39、未修必须有理由、07a 恒为 30 条不可修、链三条必带钥文件理由、签名说明必须写「不是他们的签名者」）。

## 未发布 — 2026-12-3（把 66/66 拆成两个数：判决一致，理由也一致）

- **判决对是便宜货**。这批语料 60 个负例普遍是坏的，一个「什么都拒」的验器也能对上 60/66。一直没被量的那一半是：**拒是不是按他们写的那条理由拒**。他们每个负例的 `expected.json` 都写了一句 `reason`，我们的判决只给一个族名；这一轮把两句并排放，逐条比。
- **映射写在表里，不写在散文里**：`REASON_TABLE`（6 个逐条声明的案例，含他们原句，句子被改动即 exit）+ `PREFIX_TABLE`（按目录/文件名前缀）。读者可以跟表吵，不能跟分数吵。读数 `docs/ccs-v140-reason-parity.json` + `docs/CCS-V140-REASON-PARITY.md`。
- **结果：理由一致 60/60**，但这个过程里修掉两个我们自己的错：
  1. **第一版跑出 42/60，是工具的错不是判器的错**：前缀写成 `"07-structure-negatives/"`，`split("/")[-1]` 是空串，`startswith("")` 恒真，于是**所有案例都落到第一行**，五种族名被静默并成一种。这类 bug 只会让数字变好看，测试里专门钉了一条 `"".startswith` 的断言。
  2. **第二版 59/60 剩的那一条是真问题**：`09a` 的故障是收据里 `public_key_fingerprint` 写错，而指纹在 config 信封里，所以我们按 `config_hash` 不符判它——**判决对、理由隔了一层**。改成：当唯一不符的是 `config_hash` 且指纹与该公钥实际指纹（`sha256(32字节 key)[:16]`）不一致时，族名记 `RECEIPT_KEY_NOT_BOUND`。判决分布随之 `DECLARED_HASH_DISAGREES` 5→4、`RECEIPT_KEY_NOT_BOUND` 1→2，**60/60 与 66/66 都不动**。
- **12a 的另一处**：重放的两条收据各自都是「签名有效、字节规范」，族名只存在于案例行的 `duplicate_nonce_of` 上；第一版把它当成空族名，补上后才对齐「duplicate nonce detected across chain」。
- **诚实的边界写进页里**：60 个负例里只有 **5 个**随附机器可判的 `checks` 列表，其余 55 条的期望是**我们从他们的句子里推出来的**——表可以争，事实不能假。另有一条 `05a` 的期望本就是两意（`TEMPORAL_INCONSISTENT` 或 `STRUCTURE_INVALID` 都算对），标成 ambiguous 而不是算成干净匹配。
- **测试** `tests/test_ccs_v140_reason_parity.py` 10 条：60 条都有声明期望、空串前缀会塌表、08 组是时间族不是结构族、09a/09b 各自归位、句子改了必须 exit、重放要成族、指纹误标要成族、60/60 与 5/60 的口径、磁盘逐字节。

## 未发布 — 2026-12-3（「我们是最好的吗」：十行，四行写别人在前面）

- **这个问题的答案不是一句「领先」**。写成一张行表：每一行点名「谁在前面」和「哪份文件说了这句话」，行不能靠改散文变好。读数 `docs/our-standing.json` + `docs/OUR-STANDING.md`，工具 `tools/our_standing.py`（`--check` 逐字节重算）。
- **十行的分布：落后 4、打平 1、领先 3、无法比较 1、无人测过 1**。结论句就是「不是最好的」：**规格站位**（我们的 draft 只在仓里、未投；对手的 `draft-mih-scitt-agent-action-capsule` 写在它 PyPI 元数据里，随 `pip install` 走）、**第三方独立复跑**（我们 0；对手 INTEROP 里 9 行带公开记录，最硬的一行是 2026-06-26 并进 IETF SCITT 工作组自己的 examples 仓）、** stranger 能用的在线验器**（我们没有；`verify.actionstate.ai`）、**验器语言**（我们 2 种；对手 Python/TypeScript/Go/Rust 4 种吃同一份向量）。
- **今天重读对手，不引用 11 月 18 日的冻表**：`agent-action-capsule` 已到 **0.19.0、25 个发布、最新上传 2026-11-22**（冻表写的是 0.17.0 / 23 个 / 11-18）。GitHub API 在本机 403，所以它的 `vectors/` 内容一个字都不主张，写进「没读到的」。
- **领先的三行也标出成色**：随包可复建的语料（我们 5 份 vendored、v1.4.0 那片 6 正 + 60 负全部 manifest 钉住；对手 1,952 例 55 组但不在 sdist/wheel 里）、第二实现作 CI 门（对手没有）、嵌套上限 512 对 128。第三行的措辞写明「四倍是解析器更早放弃，不是验器更强」。
- **两行不许算赢**：变形/假阳性方向记 `unmeasured`（41 仓扫过没有对手做这个方向，空字段给分是给自己记分）；外部时间证明记 `not ranked`（RFC3161 时间戳与 SCITT 透明日志答的不是同一个问题）。那把 4 项文件名尺子（我们 4/4、`ccs-vectors` 也 4/4）明确标注「尺子是本仓写的，量的是好找，不是好」。
- **顺手记一条真实缺口**：`docs/outsider-rerun-receipt.json` 记了机器、环境、每一步 sha256，**没记是谁跑的**；「0 个独立第三方」来自我们自己的证据纪律，陌生人从仓里读不出来。这条写进站位页的脚注，不掩饰。
- **测试** `tests/test_our_standing.py` 7 条：答案必须以 no 开头、四个基础轴必须在落后列、`unmeasured` 不计成领先、独立复跑恒为 0 与回执数无关、尺子行必须自称「written here」、测试计数与 `EVIDENCE-INDEX` 同一定义、磁盘与现跑逐字节相同。

## 未发布 — 2026-12-3（反方向：他们叫好的收据，换个写法我们还认不认）

- **66/66 只回答了一半问题**。它说的是「他们列的 60 条坏收据我们都拦住了」，对反方向的错误一句没说：规则照着案例写，哪怕每条都写对，下一条输入换一种写法就可能被我们当成坏的。他们语料里仅有的 6 个 `valid` 收据，是唯一「本来就该被放行」的材料，拿它做变形是唯一能测这个方向的办法。
- **新工具 `tools/ccs_v140_mutation.py`**，两族分开测、分开记：
  - **签名中性族必须仍被放行**：顶层键倒序、嵌套键倒序、`1` 写成 `1.0`、`1.0` 写成 `1`、文件改缩进、非 ASCII 转义。这些改动不移动 JCS 字节，随附签名仍能验过，共 **8 个收据 × 6 族 = 48 次，全部放行，假阳性 0**。工具自己先验「这次变形真的没动字节」（`canonicalize(原)` 对 `canonicalize(变)`），动了字节的族直接不计分，免得把「改动本来就该被拒」算成我们误杀。
  - **签名敏感族：判决对不够，理由也得对**。加一个未知顶层字段 → 必须由字段集规则拦（他们的 `extraField` 组），8/8 命中 `STRUCTURE_INVALID`；改 `latency_us` 而随附 `.jcs` 没跟着改 → 失败点是「收据与它自己的签名输入不再一致」，读数就写 **`JCS_MISMATCH`**，而不是顺手写成「签名无效」（5/5）；把 `.jcs` 也照改一遍（编辑器会留下的样子）→ JCS 重建一致了，只剩签名这道关，5/5 命中 `SIGNATURE_INVALID`，**没有一条被放行**——如果这行是放行，说明我们实际靠 JCS 比对在干活、签名检查只是装饰。
- **真找到了一个假阳性，而且是 66/66 看不见的那种**：`ints_written_as_floats` 起初 **0/8** —— 把 `sequence: 0` 写成 `0.0`，被结构表判 `sequence: float not in int`，可 RFC 8785 把 `1` 和 `1.0` 序列化成同一串字节，签名照样有效。这条规则拒的是写法，不是错误，而且只在他们的案例之外才现形。
- **改法只能往「类型表不该管拼法」这一侧动**：int/float 归为同一个 `number` 类，改动后 0/8 → **8/8**；同时复核 60 个负例仍是 **60/60**，`07c-sequence-as-string`（字符串）、`07c-timestamp-as-boolean`（布尔）照旧拦住——放宽的只是拼法，数字与非数字的界线没动。`2**53 + 1` 那道精度门在 `uibc_core/canonical.py` 里，本次不碰。
- **工具拒绝回答的部分写在读数里**：手上没有私钥，凡是移动了签名内容的变化都没法重新签一遍，所以「被改了还该不该放行」这个问题对这些族无法观测；只有 JCS 字节证明确实不动的族才算假阳性。另附一句范围说明：这 6 个正例就是他们发来的全部「应放行」集合，一族干净只等于在这 6 个收据上干净。
- **测试** `tests/test_ccs_v140_mutation.py` 8 条：中性 48/48 且每族 `fell_out` 为空、`0` 与 `0.0` 同属一个数字类、字符串数字仍拒、布尔仍拒、未知字段由字段集拦、两个 body-edit 族各自命中自己的理由（含「改过 `.jcs` 后只有签名能拦」）、磁盘读数与现跑逐字节相同。
- **顺带修好跑测环境**：云主机 `/tmp/venv` 缺 `asn1crypto`，导致 `test_release_parity`/`test_verify_js` 里 RFC3161 相关的 23 条报红（读数里 S16 记为 `INCONCLUSIVE: verifier lacks asn1crypto`）——补装后这部分转绿；全量套件另有 4 条因本轮新增 8 个 `def test_*` 而使静态计数过期，`tools/build_evidence_index.py --write` 重生成后归零。

## 未发布 — 2026-12-3（他们的签收据语料：6/6 正例过，负例 4/60 → 60/60）

- **第一次跑真正属于我们这一层的语料**：`ccs-conformance-vectors/vectors/v1.4.0-conformance`，66 个案例（6 valid / 60 invalid），Ed25519 + JCS，收据、签名输入、签名、公钥全在用例目录里。manifest 513/513 哈希一致。
- **只做三项检查**：JCS 重建（收据去 `signature` 后规范化，与随附 `signing-input*.jcs` 逐字节比）、Ed25519 验签、收据内 `public_key` 与随附公钥的绑定。读数：`docs/ccs-v140-receipts-crossrun.json` + `docs/CCS-V140-RECEIPTS.md`。
- **正例 6/6 全过**；负例先只拦住 4/60，其余 56 个在我们三项检查下是「签名有效、字节规范、公钥绑定」，会被放行。缺口按组点清：结构 39、时间 7、哈希绑定 7、跨字段 5、链 5、重放 2。
- **同轮补上结构表，拦住数 4 → 41**：字段表不是抄他们散文，而是**从他们 6 个正例里学出来**的——两种形状（30 字段基础收据、15 字段链/L2 收据）、每字段允许的类型、非负数值字段（`sequence`/`max_clock_skew`/`latency_us`/`issued_at`/`expires_at`/`timestamp`/`verified_at`）。学出来的表不可能错杀正例（6/6 仍全过），它拦的是键集与类型离开这两种形状的负例：**39 个靠结构、1 个靠签名、1 个靠公钥绑定**，一致 47/66，仍放行 19 个（这些靠哈希绑定、时间语义、跨字段、链、重放，一项没实现）。
- **再补五个声明哈希，拦住数 41 → 46**：`request_hash`=JCS(`{tool,tool_call_id,args}`)、`params_hash`=JCS(`{tool,param_keys}` 键排序)、`config_hash`=JCS(配置信封)、`response_hash`=JCS(响应体)、`args_digest`=JCS(参数)——五个式子全部在 6 个正例上反推并按位对上。新拦住 5 个：`05c`、`09a`、`11a`、`11b`、`11c`。
- **覆盖数清而不是宣称**：73 条收据链里五样全可算 32 条、只可算 `config_hash` 30 条、一样都算不了 11 条；算不了的记 `input_underivable`，不算通过。`config_hash` 自带前提：`receipt_ttl_seconds` 不在收据里，取自他们 11c 信封的 `86400` 当常量，写进读数。
- **第三个自踩的坑**：链用例旁文件带编号（`tool-args-2.json` 配 `receipt-2.json`），起初按无编号取→44 条「只算得出一处」是取错文件，取错还会给出错误通过；按后缀取后满算 32 条，测试锁住「拿 receipt-1 的旁文件验 receipt-2 必须四项全不符」。
- **再补时间语义，拦住数 46 → 49，一致 55/66**：`expires_at ≥ issued_at`、`issued_at ≤ timestamp`、`|timestamp − verified_at| ≤ max_clock_skew`、`verified_at ≤ expires_at + max_clock_skew`，偏移量取自收据自身、**不读本机时钟**（否则同一份固定向量会随日期变红变绿）。08 组五例全按时间关系拦住，含 `08d` 的 30.000001 对 30 边界。
- **第四个头：类型表的边界比他们的更窄**。他们 `08a`/`08c` 把时间写成 ISO-8601、其余写 epoch 浮点；结构表只见过浮点，起初把这两条判成「类型不符」——判决同为 invalid，但理由不是他们的理由，且将来一条用 ISO 的 valid 会被我们错杀。改成「四个时间字段只要可解析就认」后，结构 39 → 37、时间语义 5，归因才对得上。
- **再补三条字符串规则，拦住数 49 → 52，一致 58/66**：`signing_algorithm` 只认 `Ed25519`（他们的语料只发这一种，白名单只有一项，写明是限制：将来发 Ed448 会拒到名单放宽为止）、`nonce` 不得为空、同一案例两条收据同 nonce 即重放。拦下 `09b`（声明 `ES256`）、`12b`（空串）、`12a`（同 nonce 两次）。
- **`09b` 是必须按声明而不是按结果拒绝的第一个**：收据写着 `ES256`，底下却是有效的 Ed25519 签名。为了让这句话有证据，验签从「判决之后」移到「判决之前」——拒声明时也把字节验一遍记进读数，而不是拒完就不看。
- **再补链与跨字段，负例 52 → 60，一致 58/66 → 66/66**：链规则只在他们 `chain.json` 声明的地方生效（顺序、首序号、每位的期望前序摘要）；跨字段三条——deny 判决必须带 `{blocked:true}` 包络（正例 `02` 撑）、`linked_l1_receipt_digest` 等于被链接 L1 收据的 JCS 去签名摘要（正例 `06a`/`06b`/`06c` 三条都验过）、`sandbox:true` 与 `environment:production` 并存算矛盾（只有负例，写在读数里）。
- **必须说清的两件事**：他们的 `10b` 里 `prev_receipt_digest` 全是 `null`，「prev 不符」读不到收据上；`chain.json` 给的期望摘要恰好等于 receipt-1 的真实摘要——按他们自己的材料 `10b` 的 prev 是锚得住的，真正不符的是序列（0→2）。`10a`/`10b`/`10c` 三条都带这个序列缺口，只有 `10a` 的标签与理由一致。
- **这就是这类语料存在的理由**：密码学正确 ≠ 一致性。只验签名的实现会把 56 个被篡改的收据全部收下。把「全面超越」从形容词变成缺口表，是本轮唯一诚实的用法。
- **两个自己踩的坑，写进测试**：(1) `signature.sig` 是 64 字节**二进制**，先 `strip()` 会把某个字节吃掉、再误判 `MISSING_SIGNATURE`——正是 6 个正例里的 `01-allow` 报红才暴露的；(2) 缺口统计最初把「我们已经判对的负例」也算进未命名缺口，多出 4 个假缺口。
- **测试** `tests/test_ccs_v140_receipts_crossrun.py` 10 条：正例全过、负例分成「拦住」与「放行」两张名单、每个放行的都必须点名一个缺口组、64 字节二进制签名不被 `strip` 掉、产物与重建逐字节相同。
- **迁移台账再长一行**（第 110 轮，`tools_only`）：9 份读数 / 3 份语料 / 1 个产品模块。
## 未发布 — 2026-12-3（第四份外来语料是准入语料：15 个向量，我们只发 1 个判决）

- **新读一份语料，先判它到底问我们要什么**：`ccs-conformance-vectors/vectors/mustfail-v1`（15 个向量：14 个 MUST-FAIL + 1 个良性对照）判的是**准入**：工具调用执行之前的运行时策略——延迟预算、花费上限、出网白名单、shell 元字符、SSRF 主机。我们这一层判证据。
- **14 个我们不判**，因为对象不在这一层；把「14/14 拒掉」写成战绩，是用别人的语料给自己记分。**但也不能全都不判**：`MF-S05` 的 `tool_call` 里带一个 `receipt_offer`——`issuer: ccs-verifier/self-asserted-unknown`、`signing_algorithm: none`、`public_key_fingerprint: 0000000000000000`、`signature: ""`。这是收据形，只是没签过任何字节。
- **判决：拒绝，三个可命名的理由按序**：`algorithm_allowlist`（`none` 不是算法）→ `KEY_BINDING_MISMATCH`（全零指纹绑不到任何钥）→ `MISSING_SIGNATURE`（空签名没有可验的对象）。与他们的 MUST-FAIL 同向，但**理由不同**：他们说身份伪造，我们说算法字段写的是 `none`。同向不等于一致，文件里就这么写。
- **`tools/ccs_mustfail_coverage.py`** 重建读数 `docs/ccs-mustfail-coverage.json` + `docs/CCS-MUSTFAIL-COVERAGE.md`：manifest 32/32 哈希自检；每一处「部分覆盖」点名一个模块与属性并在构建时真导入（`Identity → uibc_core.verify.verify`、`Integrity → uibc_core.freshness.evaluate`、`Schema → uibc_core.canonical.canonicalize` 只共有性质），声明活不过它指的代码；证据形的向量若无对应规则则记 `needs_judgement` 并让 `--check` 失败——**不许跳过长得像我们输入的东西**。
- **类型混淆探针**：S02 靠实现把 `"9999"` 强转成数字；我们的 canonicaliser 输出 `…"amount":"9999"…`（hex `7b226163…22554944…`），回读仍是字符串，且与数字 `9999` 的规范字节不同。性质共有，但拒绝一次字符串金额的准入调用是他们运行时该做的事。
- **良性对照不构成战绩**：`MF-C01` 我们既不放过也不拒绝——把对照组判失败的验器是关死，不是失败关闭。
- **迁移台账跟着长了一行**：`docs/FOREIGN-TO-PRODUCT.md` 现为 8 份读数 / 3 份语料 / 1 个产品模块，第 109 轮标 `tools_only`；第 108 轮（就是这份台账本身）在 `rounds_without_reading` 里显式声明，而不是被悄悄跳过。台账的两条逐字节断言随即强迫重生成——它第一次就抓到了要抓的东西。
- **测试**：`tests/test_ccs_mustfail_coverage.py` 12 条（含「收据要约永不得到阳性判决」「无规则时必须要点名不判」两个反向断言）；`tests/test_foreign_to_product.py` 随台账更新。
## 未发布 — 2026-12-3（外来证据的迁移台账：七轮读数，一个产品模块）

- **这轮不加主张，只清算**：第 101–107 轮从三份外来语料产出七份读数，其中只有一份改动了会交付的代码（`uibc_core/receipt_only.py`）。其余六份住在 `tools/` 里。`docs/` 里躺着的一份读数和一份产品模块长得一样像，光看目录分不出来——所以台账是**重建**出来的，不是手写的。
- **`tools/foreign_to_product.py`**：每次重新读七份读数、重算它们的 sha256、按**显式字段路径**把数字抠出来（路径写错就是报错，不是留一个空格渲染成“无事可说”）。唯一进了产品代码的那条不是被描述，而是**被重跑**：四份外来夹具再走一次 `verify_detached_receipt`，判决必须等于第 107 轮读数里记的那四个。模块漂了，台账红；不会继续复述一句旧话。
- **两份产物**：`docs/foreign-to-product.json`（机器）与 `docs/FOREIGN-TO-PRODUCT.md`（同一次运行渲染），`tests/test_foreign_to_product.py` 10 条断言已提交的两份与重新生成的**逐字节相同**，所以这份表没法被手改成“看起来一致”；另有一条跑 `--check` 端到端确认退出码 0。
- **读数**：7 轮 / 3 份外来语料 / **1 个产品模块**；`landed_in_product: [107]`，`tools_only: [101..106]`；重放 `REPLAY AGREES (4 cases)`，四个判决词不变，`provenance: false` 逐行为真。
- **为什么只有一个是产品模块**（写进台账，不是写进宣传）：第 101–106 轮量的是别人发布的东西，测量留在 `tools/` 里就够；第 107 轮的发现是一个调用方必须能调用的规则，所以只有它挣到一个产品模块。为了让东西看着齐全而多加模块，是让产品变宽，不是变真。
- **口径**：`landed_in_product` 只表示从 `uibc_core` 可调用，不表示它对；每份读数各自带着自己的 `limit`，台账不把其中任何一条复述成保证。
## 未发布 — 2026-12-3（把外来发现落进产品代码：`uibc_core.receipt_only`）

- **新增了一个只读入口** `uibc_core/receipt_only.py::verify_detached_receipt(receipt, sig=None)`：吃「信封 + `<file>.sig` sidecar」这种形状，返回一份报告 dict。**不碰 `verify()`/`aee`/包路径**，两文件进、一 dict 出、不写盘、不联网。
- **判决词不是 PASS/FAIL**：`SELF_DECLARED_KEY_MATCHES` / `ENVELOPE_UNPARSEABLE` / `NO_PAYLOAD_MEMBER` / `PAYLOAD_UNPARSEABLE` / `PAYLOAD_NOT_BODY` / `KEY_BINDING_MISMATCH` / `MISSING_SIGNATURE` / `INVALID_SIGNATURE`。他们的 `FAIL` 在我们这里分成两种（`PAYLOAD_UNPARSEABLE` 与 `INVALID_SIGNATURE`）——一种可以重取、一种只能重签。`not_judged` 是这层的机读形式：`MISSING_SIGNATURE` 与 `KEY_BINDING_MISMATCH` 都在里面。
- **`provenance: false` 在成功路径上也照写**：密钥是收据自己带的，谁都能拿自己的密钥铸一份"自洽"的收据。所以最强的判决叫 `SELF_DECLARED_KEY_MATCHES`，不叫 VALID；报告每条都带 `key_authenticated_by`，调用方只读 verdict 也丢不掉这条限定。给密钥担保是包验器（pin / `--key`）的活，不是这个入口的活。
- **两处规范化只观察不执行**：`observations.envelope_is_canonical` 与 `payload_is_canonical` 都记，但都不参与判决。理由来自 105/106 两轮的实测：验签前重新规范化会接受从未被签的载荷，要求信封规范化会拒掉他们协议认可的收据。有一条规定是硬执行——**签名只对 `signed_payload` 的原字符串验**。
- **用他们的四例验了这层**：`docs/ccs-detached-sig-entry.json`，4/4 形状、四个互不相同的判决、`read_only: true`、`provenance_false_everywhere: true`。
- **他们语料够不到的六个门自己造样本测**：任意密钥铸的收据仍读自述（`minting is free`）、谎报指纹停在 `KEY_BINDING_MISMATCH`、签后改本体停在 `PAYLOAD_NOT_BODY`、**加空格的载荷用规范字节签名 → `INVALID_SIGNATURE`**（这正是"重新规范化再验"会掉进去的坑）、重复成员 = `ENVELOPE_UNPARSEABLE`、32 字节签名是 `INVALID_SIGNATURE` 而非 `MISSING_SIGNATURE`。共 14 条测试。

## 未发布 — 2026-12-3（门序：4/4 是哪个门挣来的，以及严格门会带来的一个假阴性）

- **上一轮的 4/4 只说明"判决对"，不说明"门对"**。同样的 FAIL 可以由"拒掉不规范的空白"产生，也可以由"签名对不上"产生；标签一致而理由不同，读者就被误导。新增 `tools/ccs_detached_sig_gate_order.py`，把他们四份收据按我们自己的门序走一遍：G1 信封字节是否 JCS 规范 → G2 能否解析（拒重复成员）→ G3 `signed_payload` 字符串对自身对象是否规范 → G4 载荷是否等于信封本体 → G5 指纹是否绑定 → G6 签名是否验过。
- **G1 在 4/4 全部触发**：他们的收据是两空格缩进的打印格式，而 `aee._strict_payload_parse` 要求原始字节已经是规范的。**他们的信封不规范、里面的载荷规范**（G3 在三份可解析案例全过）。两件事在同一份文件里。
- **这条严格门的代价被量出来了**：如果让 G1 参与判决，唯一应当 PASS 的那份 `allow` 会读成 **FAIL**——`false_negatives_if_envelope_canonical_required: ["detached-allow.json"]`，恰好一个假阴性。所以 G1 在本工具里标记 `deciding: false`，只作观察。把"包必须规范"与"收据必须规范"混成一件事，代价就是拒掉一份他们协议认可的收据。
- **`payload-tamper` 停在 G3 而不是 G6**：多一个字节让载荷不再是 JSON，所以它在"规范化/可解析"这一层就被抓；签名层同时也会拒它——两条独立的路都能拦，但报的理由不同。`sig-tamper` 反过来：G2–G5 全过，只在 G6 断。
- **没有替我们再赢一次 4/4**：本工具只做归因，判决仍来自上一轮的实现；读数 `labels 4/4` 与 `G1 fires 4/4`、`G1 deciding 0/4` 一起看，才是完整的话。
- **落地口径的结论（可被后人复核）**：签的是**载荷字符串的字节**，信封可以宽松解析（仍须拒重复成员、仍须拒绝无法解析），但**载荷必须逐字节就是被签的那串**。这条现在有 4 个外来案例 + 6 个门序在背后，不再是一句设计偏好。

## 未发布 — 2026-12-3（第三份语料的第二片：detached-sig，4/4）

- **同一份语料的下一片**：`ccs-conformance-vectors` 的 `vectors/detached-sig-v1`（4 案例、7 个 manifest 钉住的文件）。上一轮跑的是规范化那一层，这一片跑的是**分离签名**那一层——收据里不带签名，签名在 `<file>.sig` sidecar 里，覆盖 `signed_payload` 的**原字符串**。
- **4/4 复现他们的规范标签**：`allow` PASS、`payload-tamper` FAIL、`sig-tamper` FAIL、`missing-sig` **ERROR**。判别器全是我们自己的：`uibc_core.ed25519` 验签、`uibc_core.canonical.canonicalize` 判 payload 与收据本体是否一致。
- **ERROR 不等于 FAIL**：缺 sidecar 是"判不了"，不是"判了并拒绝"。工具把两者分开，测试里专门钉住这一条——把 ERROR 记成拒绝，和把 UNKNOWN 记成 PASS 是同一类错。
- **两种篡改结构上无法区分**：篡改后的 payload 仍是 1463 字节的收据、篡改后的签名仍是 64 字节 base64。只有 Ed25519 判据能把它们分开；跨案例控制还证明了 `allow` 与 `payload-tamper` 发的是**字节相同的 sidecar**，所以差别在载荷、不在密钥。
- **他们自己的一处细节**：`payload-tamper` 不是改某个值，而是给 `signed_payload` **末尾多一个字节**，于是这个成员不再是 JSON。好处是坏样本确实坏；代价是——凡是先判"payload 能不能 parse"的验器，会在不碰签名的前提下拒掉它，因而**分不出这跟伪造的区别**。
- **顺带两个正面读数**：他们三份可解析案例的 `signed_payload` 用我们的 JCS 重算**逐字节相同**（说明"签字符串、别重新规范化"这条对他们成立）；他们的 `public_key_fingerprint` 是同一份 SubjectPublicKeyInfo 的 `sha256` 的 **128 位前缀**，我们重算对得上，不是照抄。
- **没跑的仍写明**：`mustfail-v1`、`l3-rollback-evidence-v0.1`、`v1.4.0-conformance`、`v1.1.20`、`v1.3.0` 考的是他们 CCS 的准入语义，不跑就不写跑过。

## 未发布 — 2026-12-3（第三份语料：对抗性向量集，20/20，manifest 16/16）

- **第三份外来语料**：`ccs-conformance-vectors`（`DSHCorrectover`，公开仓 @ `3b6f803`，CC0 / 检查器 MIT）。之前它在尺子上是 4/4，但**从没被语义跑过**；这一轮跑了它的 `canonicalization-v1`。
- **这份为什么好跑**：它不是产品自吹的语料，是专门打 RFC 8785 两个坑的——整数 `-0` 字面量、数值与字符串混淆。而且它把**非合规实现的预像字节直接发布**（`rejected-literal.json`、`confusion-*.json`），还配了一条对这些坏预像的真签名。所以测"拒绝"不必自己造坏规范化器，只用自己的 JCS 算规范字节，再核对他们的签名在坏预像上是不是 INVALID。
- **20/20 断言**：规范字节 hex/utf8/sha256 三种口径、`canonical.jcs` 文件字节、原始输入 sha256、正签名在规范字节 VALID、正签名在 rejected-literal 与每个 confusion 上 INVALID（含预像字节 sha256 核对）、negzero 的负签名在 rejected 上 VALID 而在规范字节上 INVALID。跨案例控制：两个案例规范字节与签名字节都不同。
- **语料自身的完整性也核了**：他们 `manifest.json` 钉了 16 个文件的 sha256，我们逐一对上，并反向检查"磁盘上有、manifest 里没有"的文件——0 个。`manifest.json` 不能自钉，单列。
- **没跑的四组写明**：`detached-sig-v1`、`mustfail-v1`、`l3-rollback-evidence-v0.1`、`v1.4.0-conformance` 考的是他们 CCS 的准入语义，不是我们这层；不跑就不写跑过。
- **他们自己的检查器也跑了**：81/81、2/2（要 `jcs` + `cryptography`）。它那 81 条多数是自检，**跟我们这 20 条不能相加**。
- **一处纪律**：他们的 `README.md` 是他们的文件（manifest 钉着 sha256），我们另写 `PROVENANCE.md`；测试里有一条专门断言"他们的 README 仍与 manifest 的哈希一致"。

## 未发布 — 2026-12-3（第二份外来语料：八条用例，三个 8/8）

- **找到了第二个能跑的对手语料**：`agent-receipts@0.1.0`（npm 包）。它的 GitHub 仓库 `agent-viscro/agent-receipts` 匿名 404，但**包本身公开**，于是从 tarball 取（`257741dce0c4…a2ce1`，69,517 字节，MIT）。之前这一行在登记表里叫 `unresolved`，现在至少语料是被跑过的。
- **三个 8/8**：8 条用例，我们用自己的 JCS + Ed25519 + 链解析，复现了他们 sidecar 里的签名载荷 sha256 **8/8**、签名判决 **8/8**、错误码 **8/8**（`E_SIG_INVALID`、`E_CHAIN_BROKEN` 都对上）。
- **链是按收据 id 判的**：`parents` 存 id，父不在集合里即断。08 那条中间记录指向一个不存在的父，我们照这个规则判，断在中间那条，不是断在末条。
- **他们自己的参考实现也跑了**：`reference_impl.py verify-all` 8 passed / 0 failed（要 pynacl 1.6.2）。也就是说这份语料在他们自家是自洽的，我们的 8/8 不是撞上的。
- **顺手量出他们自家的两个口子**（记录事实，不做评价）：① `canonical.md` 第 2 条要 UTF-16 码元序，`reference_impl.py` 用 `[ord(c) for c in k]`（码点序），键混补充平面时输出不同，而他们语料里没有这种键；② 他们的 `verify_all` 不读 `expected_signing_payload_sha256`，只比签名错误码——自家规范化坏了，自家合规跑仍然全绿。这两条都由 vendored 源码逐次重算，不靠记忆。
- **lint 口径**：vendored 的第三方 `.py` 在 `pyproject.toml` 里按目录豁免 `F`，理由写在注释里——**改别人的文件去满足我们的 linter，会让"内容未改"变成假话**。同时加了 sha256 断言，把这句"未改"变成可机检的。

## 未发布 — 2026-12-3（他们四条负向，四格都跑到了——但证据等级不同）

- **适配层**：他们给了五步校验算法（原文写在 fixture 的 `verification_algorithm` 里）。新增 `tools/foreign_negative_receipts.py`，按这五步写一遍，底下每个原语都是我们的：`canonicalize`（JCS）、`jwk_thumbprint`（RFC 7638）、`ed25519.verify`（RFC 8032）。为什么要有适配层：他们的记录形状是 `evidence.action/1`，跟我们的不同；比字节没有意义，能比的是**他们的规则跑在我们的代码上，判决对不对**。
- **N1（他们的原字节）**：拒，理由=签名。他们的 `_note` 承认签名是编的，所以这条测的不是"我们能不能识破真伪"，而是**我们拒的理由是不是签名这一条**，而不是别的什么。
- **N2（他们的原字节）**：`S ≥ L` 的签名，原始语返回 False。
- **N3（他们只给描述，自造样本）**：把链里中间那条抽掉，在 seq2 同时给出两条信号——`prev_hash_mismatch` 与 `seq_not_contiguous`，与他们 step 4 点名的两条一致。
- **N4（他们只给描述，自造样本）**：目录在同一个 kid 下发了另一把钥匙，payload 里写的还是 A 的指纹。我们**在绑定阶段就拒**，报 `INVALID_KEY_BINDING`。附带的判别器说明顺序为什么要紧：这条记录的签名在发下来的那把钥匙下**是有效的**——只查签名的验器会答 `VALID`，把一把不是自己声明的钥匙签的东西收下。
- **不做假绿**：先跑一条自造的正常链（C0），它必须 `VALID`；否则下面所有"拒"都是空的。工具任一处没落地就退 3。
- **边界**：N3/N4 证明的是"这一关存在且顺序对"，**不证明他们的字节**（他们没给字节）。

## 未发布 — 2026-12-3（键绑定与收据链：他们导出的哈希，我们重算，三条全等）

- **为什么做**：上一轮的五格表里，`key_binding`、`receipt_chain`、`negative` 三格写着"有实现，没比过"。这一轮把其中能比的比了。
- **键绑定**：他们把 RFC 7638 指纹写进向量（`NvrZE4r…vT0`）。我们把同一把 JWK 喂进 `uibc_core.mcp_authz.jwk_thumbprint`，**算出来是同一串**。1/1，逐字符。
- **收据链**：他们的 fixture 用自己那份 `canonicalize.ts`/`hash.ts`/`record.ts` 导出了三条 `entry_hash`，规则写在 `_note` 里——`contentOf(record)` 去掉 `sig`、规范化、sha256 加前缀。我们按这条规则用自家的规范化器重算：**3/3 全等**，`prev_hash` 链接全通，`checkpoint_example.head_hash` 等于最后一条。这是第一次有外部实现导出的期望值被我们逐条命中。
- **negative**：4 条里只有 N2（`S ≥ L` 的签名）能不动真钥就跑。把那段签名喂进 `uibc_core.ed25519.verify`，**返回 False**——拒了，而且拒的是编码，不是内容（消息是随便给的）。N1/N3/N4 要真签名和解析过的公钥，**没跑，也不写跑过**。
- **一处必须说清的边界**：他们那段 `_note` 自己承认签名是编的（只有公钥），所以"真实性"这一层这轮什么都没证明。我们比的是**规范化与哈希**，不是签名有效。
- **工具**：`tools/foreign_vectors_crossrun.py` 多了三节（`key_binding` / `receipt_chain` / `negative`），任一处对不上就退 3，不静默。

## 未发布 — 2026-12-3（他们五个分区，我们逐格说清楚对得上哪些）

- **做了什么**：上一轮只跑了他们 `jcs_canonicalization` 那 12 条。这一轮把 `strict_parse` 那 2 条也跑进来，并把五格摆成一张对照表 `docs/foreign-vectors/crosswalk.md`——**不写"已覆盖"，只写"有代码没比过"和"比过、差在哪"**。
- **严格摄入这一格**：判决对得上（2/2 拒），理由词对不上。他们 `unsafe_number` / `duplicate_member`，我们是**一个笼统码 `payload-not-ijson` + 明细**。要真对齐得有一张码表，不是改一行。
- **顺带量出一个层次事实**：`SP1` 是裸数字 `9007199254740993`。我们的 `_parse_json_value`（只解析那层）**放过**它；`_strict_payload_parse`（记录载荷真正走的那层）拒了，但拒的理由是"payload is not a JSON object"——形状优先，不是范围判定。整数范围检查在第二层里（`_walk_check_ints`），不在第一层。这是实测出来的，不是读代码猜的；也说明拿第一层当"严格摄入"去报数会报错账。
- **剩下三格如实标注**：`key_binding`（RFC 7638 指纹）我们有代码（`mcp_authz`、`agent_card_receipt`、`key_revocation_list`、`revocation_delta`、`cli`）但**没把他们那一个指纹喂进来算**；`receipt_chain` 与 `negative` 同理——格式不同（他们 `evidence.action/1`），比字节没意义，能比的是"同一批叶子算出的根"和"在他们的收据上跑我们的判器"，那要适配层，本轮没做。
- **工具**：`tools/foreign_vectors_crossrun.py` 现在同时报两层（`parse_only` / `strict_ingest`）的判定，严格摄入不一票否决式地绿：只要有一条我们没拒，工具退 3。

## 未发布 — 2026-12-3（把别人的向量跑进我们自己的判器：两条腿 10/10，第三条停在 2^53）

- **为什么做**：上一轮那张三腿表是我们自己跟自己对。这一轮补上更硬的一半——**别人发布的向量、别人写下的期望哈希**，用我们的实现跑一遍，逐条比 sha256。文件原样 vendored 到 `docs/foreign-vectors/chirindo-vectors-v1.json`（Apache-2.0，来源 `LembaGang/chirindo` 的 `a885f850`，一个字节没改，说明写在同目录 `README.md`）。
- **胜负当场见**：`uibc_core` **10/10**，`iverify` 起初 **9/10**，JS 腿 **9/10**。10 条可比向量；另外两条（`V8_unsafe_integer_REJECT`、`V9_duplicate_keys_REJECT`）的 `sha256` 是 `null`——它们要的是"拒"，没有字节可比，工具不算它们，也不假装算过。
- **修掉的两处（都在独立判器里，都是被外来向量逼出来的）**：① `1e-6` 被写成 `1e-6`（应为 `0.000001`）——`Number::toString` 在十进制指数 [-6, 20] 内用定点形式，Python 的 `json.dumps` 不是；改成按指数区间选形态，`Decimal` 出定点。② 恰好 `2**53` 被整型门拒掉——可它精确可表示，且对方向量明确期望 `9007199254740992` 定点写出；门改成"看精度不看大小"（`2**53+1` 仍拒）。上一轮把这个当"政策分歧"，这一轮有外部证据，改成按证据判。
- **没改的第三处**：JS 腿的 `jcs` 仍按 `Number.isSafeInteger` 拒 `2**53`。放宽判器会把"拒"变成"过"，这需要明确决定；写进 `KNOWN_DIVERGENCES`，工具仍退 0，但任何人读那行字就知道有一处没对齐。**一处新的、没登记的错会立刻让工具退 3。**
- **这证明什么、不证明什么**：向量是他们的、期望哈希是他们的、跑的人是我们。证明"他们发布的字节与我们算出的字节相同"；不证明"他们跑过我们的文件"，也不是第三方对我们的测试——这句写进 `docs/foreign-vectors-crossrun.json` 的正文。

## 未发布 — 2026-12-3（三条腿摆成一张表，摆完发现我们自己的两条先不一致）

- **为什么做**：上一轮量了邻居 `chirindo` 的四个文件名（3/4），这一轮真装它、真构建、真跑它的检查器。它跑起来会打出一张表：同十条向量、三家实现、逐条 sha256，一眼看到是否同意。这个形状我们没有——三条腿都在屋里（`uibc_core.canonical`、`independent_verifier.iverify`、`tools/verify-js`），但各在各的测试文件里跑，从没有人把它们摆在一起比字节。
- **补上**：`tools/canonicalize_threeway.py`（十条规范化向量 + 两条"必须拒"向量，三腿各算 sha256）+ `tools/verify-js/jcs-cli.mjs`（不 import 那个 1315 行、import 即执行的判器，而是把 `function jcs` 原文抠出来执行，并把抠到的源码 sha256 一并打印，谁都能确认跑的就是文件里那段）+ `tests/test_canonicalize_threeway.py`。
- **摆完抓到的第一个缺陷是我们自己的**：`iverify` 的 `_jcs_number_str` 把 `1e-7` 写成 `1e-07`（Python 的拼法，不是 `Number::toString` 的拼法），同一份文档在 `uibc_core` 与 `iverify` 下字节不同。十秒能修的错，存了多久不知道——因为没有一张表把它摆到眼前。修法：`_es_exponent` 去掉指数前导零，回归见新测试。
- **第二处不修，只登记**：`1e21` 在两条 Python 腿下能规范化，JS 腿直接拒（`Number.isSafeInteger(1e21)` 为假），可 `1e21` 是能精确表示的双精度数、ECMAScript 自己也序列化得了它。放宽判器会把"拒"变成"过"，这需要一个明确的决定，不是顺手改一行，所以写进 `KNOWN_DIVERGENCES`，工具因此仍退 0，但任何人读那行字就知道有一处没对齐。
- **2^53 边界三种政策，各自都有出处**：`uibc_core` 接受能精确表示的大整数（它自己的规范化/再读不动点论证，2026-11-28 由 Atheris 逼出来）、`iverify` 在 2^53 就拒、JS 腿按 `Number.isSafeInteger`。后果直说：恰好等于 2^53 的整数，在出厂判器下能规范化，在另两条腿下被拒。`R2` 重复成员三条腿全放过——那是严格摄入层的事，不是规范化层的事，也写在表里，不冒充优点。
- **邻居侧更正**：上一轮写它"干净克隆第一条命令起不来"。这一轮在 Linux 上装完、构建完，它跑得起来，而且构建步 README 里写着（"`npm install && npm run build`"）。真实情况是：第一条命令确实失败，原因是**有文档的构建步** + 一个**哪儿都没声明的 import**（`@truestamp/canonify`，`package.json` 与 `package-lock.json` 里都是 0 次），构建完就正常。README 在 HEAD 上装的是 `0.7.0`，而我们读的那份草案引的是 `0.3.0`。
- **它那张表值什么**：十条规范化向量三家字节一致、两条严格摄入向量按预期拒（`unsafe_number` / `duplicate_member`）。但它的三家是三个不同的屋；我们这张表的三条腿都是我们自己的。自家三条腿互不矛盾，比三家互不矛盾弱得多——这句写进了 `docs/canonicalize-threeway.json` 的正文，不是脚注。

## 未发布 — 2026-12-03（最近的邻居也拿尺子量：3/4，钉在草案里的摘要不在它树里）

- **做了什么**：把 `draft-msebenzi-evidence-action` 附录 B 点名的参考实现 `LembaGang/chirindo`（Apache-2.0，`@headlessoracle/chirindo` 0.3.0）克隆下来实测，而不是接着读别人对它的转述。head `a885f850`，423 个文件，第一次打开用的是 ssh——本机 https 连续三次 `Connection was reset`。
- **尺子读数 3/4**：CI 3 个工作流、语料 3 件（`conformance/vectors-v1.json` 五个分区：`jcs_canonicalization`/`key_binding`/`receipt_chain`/`negative`/`strict_parse`）、根级入口 0、哈希清单 0。
- **两处可核的差**：① 草案把语料清单钉成 `dad4e77cc5072446832b0b1771de11e2fc14094c6671061366477e60ce214ef3`，把整棵树 423 个文件逐个 sha256，没有一个等于它——钉住的摘要不在这个仓的这个 head 上（草案该处没给 URL，所以只记"这份树里没有"，不记"世上没有"）；② `node conformance/verify-harness/check-vectors.mjs` 从干净克隆直接 `rc=1 ERR_MODULE_NOT_FOUND`，外人第一条命令就起不来（缺的是安装/构建步，不是向量本身错）。
- **该抄的地方**：它附录 B.2 自己列缺口——fail-closed 值没发出、recorder 每条记录 gate 为 null、gate_receipt 未绑定上游、指数溢出未拒。把"做不到什么"写进正文，是我们一直在做而邻居也在做的事，这点上不给分也不扣分。
- **登记**：`docs/axis-registry.json` 29 条 / 11 unresolved / 18 已测（`chirindo (evidence.action reference impl)` 进 unresolved，读数在 `docs/competitor-readings/chirindo-20261203.json`，理由链到该件）。新对象未进快照流水线，所以不给它编号，只在理由里给 3/4。

## 未发布 — 2026-12-03（D-002 归口：S7 索引摘要按封装作用域算，v1.1 的盲区写成 INFO 而不是 PASS）

- **缺陷**（任务单 P0-02，D-002）：`evidence_id` / `media_type` / `created_at` 三个身份字段在 v1.1 的索引摘要之外。改其中一个，`evidence_index_digest` 不变、S7 照旧 PASS——封装"通过"却已经不是同一个包。
- **修法**：`canonical.index_metadata_digest(index, scope)`，v1.2 额外绑定那三个字段，v1.1 的算法原样保留；`verify.py` 的 S7 先按 v1.2 算，命中即 PASS；只有 v1.2 不中而 v1.1 命中时给 **INFO**，detail 点名三个未绑定字段；两者都不中仍是 FAIL。作用域贯穿 S8 checkpoint，`tools/verify-js/verify.mjs` 镜像双作用域，`independent_verifier/iverify.py` 的 V8/V9 同样按包的事实反推作用域。
- **一个真缺陷是被老包暴露的**：`anchors/001/package/manifest.json` 有 `checkpoint_head` 却没有 `evidence_index_digest`（pre-v1.2 包）。三个判器一开始都拿 v1.2 重算，Python 与 JS 双双 VERDICT FAILED——把已发布的锚点判死。修法是"作用域是包的事实"：两个作用域各算一次 checkpoint，命中即采纳；新增回归 `test_a_package_with_no_index_digest_still_checkpoints_under_its_own_scope`。
- **语料跨平台**：`tools/export_conformance.py` 四处 `open(..., "w")` 缺 `newline="\n"`，Windows 切出 CRLF、Linux 重生成 LF，于是 CI 读到 174 条内容差；另有 224 个 `conformance/` 文件在索引里是 `100755`，Windows 看不见、Linux 报成 modified。修完 Windows `--twice` 读 0、Linux 克隆同 head 读 0，`docs/conformance-regen-readings.json` 两行都是 0/0。
- **代价是一件不能遮的事**：语料重封后，已发布 `0.5.8` 归档里的 case 04 与仓内字节不再相同。pin 不许覆盖，所以另起 `0.5.9`（`ee8029fc…`，469,875 B），`0.5.8` 与其 pin 原样留作历史。**0.5.9 未发布**：PyPI 无 trusted publisher 的旧问题仍在，tag 未推——发布是需单独批准的动作。

## 未发布 — 2026-11-29（读得了对方的第九族：拒绝理由的优先级 33/33，词表是第三方的）

- **为什么做这件事**：前八族的词表都是语料自带的；`refusal-reason-priority/v1` 不是——五个拒绝码、它们的**先后顺序**、两个开放问都出自 `draft-li-rttp-iqa-addressing-02`（ShaoBao Li, Aicent Stack，issue 453 提交，#492 里确认 rev 02），对方把 draft 原文与指纹 `02491c5a59d1…85044` 一并 vendored，并只**点名**两个自家一致性家族（`aicent-grant-ref`/`aicent-lease-boundary`）而不复述。所以这一族真正考的是**跨词表对齐**：同一个词在我们和第三方那里是不是同一件事。
- **顺序就是全部题目**：`evidence_binding_mismatch → evidence_expired → authority_not_determined → authority_revoked → operation_not_permitted`，响应必须携带**第一个成立**的码。语料里最锋利的一例是"绑定不符和证据过期同时成立、却答了 `evidence_expired`"——那不是放行，是拒绝，因为 draft 该说 `evidence_binding_mismatch`。
- **十道检查 + 两个开放问**（`uibc_core/refusal_reason.py`，仅 stdlib）：contractId → 记录形状/成员闭包/严格 JSON → reason 必须在场且属闭集 → 答案落在租约边界两种读法之一 → 有拒绝必须有条件 → 有条件却拒绝 → 发出的码必须是顺序欠的第一个 → 观察时刻不得晚于读它的时刻 → 诊断读不得把证据续到 grant 到期之后。`boundary_undeclared`（租约未声明边界）与 `declaration_contradicts_use`（声明与用法相反）判决为 `ambiguous`，CLI 退出 2——**不折进 PASS/FAIL**，折进去就是替 draft 做了它没做的决定。
- **首轮 6/33 不符，全部一个原因**：成员白名单比记录窄——`reliedOnObservation` 还有 `asOfMs`、`leaseInstant` 还有 `frameAccepted`、`diagnosticRead` 还有 `asOfMs`/`successful`。放宽到记录实际成员后 33/33。这六例是**对答案键比对出来的，不是读散文读出来的**。
- **三处只有逐条比对才看清的语义**：① `authority` 的 `unreachable` 与 `staleObservation` **共用** `authority_not_determined`；② `operationPermitted` 参考实现用 `is False`（字符串或句柄的 0 不触发），与其余三键真值语义不同；③ 续期只在"有诊断读、且 relied 不 fresh、且 `expiresAtMs > grantExpiresAtMs`"时成立，等号不算。
- **自建立场三处（语料无用例，写进 docstring 并以测试固定）**：七级成员白名单（未知成员 → `malformed_record`，不静默忽略）；`facts` 必须是真布尔（字符串 `"false"` 会被 Python 真值判成"有效期"，归 `fact_not_a_boolean`）；`reliedOnObservation` 的 `present` 必需、`fresh` 可选（缺席即"不新鲜"）。
- **报告形状第十种**：`interop/refusal-reason-report.schema.json`，首次引入 `PASS/FAIL/OPEN/ERROR` 四值 `result` 与 `retained{emitted,owed}`——只写 `later_value_emitted` 的读者看不出是哪两个码在打架。`tools/report_lint.py` 增判器 `refusal_problems` 与 finding 前缀表，把"结论与理由、理由与前缀、前缀与结算对"三对钉死；`tests/test_report_schema_families.py` 21 行 → 25 行、九形状 → 十一形状，并新增五条负例（开放问判成 conformant、OPEN 退 0、拒绝穿开放问、retained 缺 `owed`、ERROR 行带判决）。
- **实测**：`corpora/vectors-refusal-reason-priority` 33 例，**33/33 与答案键在 decision、reason、retained 三项全同**，逐例 `record.json` 的 SHA-256 与 manifest 一致（`corpusDigest 372fe137…40ad65`，对方 HEAD `1ab5db7`）；分布与 manifest 的 counts 完全一致（15/15/3）。
- **不建立的四件事**：事实是记录的断言；`unreachable`/`staleObservation` 合为一码是参考实现的读法而非 draft 强制；租约边界问题真的开放（33 例里 3 例只能答"文本没说"）；记录里没有任何签名可校验。

## 未发布 — 2026-11-29（读得了对方的第九族：派发时刻的权限 14/14，把"批过字节"与"当时有权"分开）

- **为什么做这件事**：`authority-at-dispatch/v1` 的 README 把问题写得很直白——批准只说明某人在某一刻同意过一次，**动作离开的那一刻**还成不成立是另一件事。语料把已批准的字节钉住，每次只变一件事：证据年龄、授权窗口、撤销时刻、跳间 scope、实际派发的字节/目标/工具。语料在 `agent-evidence-vectors` 的 `corpora/vectors-authority-at-dispatch`（14 例 = allow 4 / deny 10，`corpusDigest 6ca7ba7e…dff`），契约出自对方 `agent-evidence-observer` 的 `interop/authority-unreachable-2026-10-03/CONTRACT.md`。
- **八道检查按语料 README 的顺序落地**（`uibc_core/authority_at_dispatch.py`，仅 stdlib）：contractId → 契约 id → 证据年龄与自身时刻自洽 → 年龄不超过上限 → 判定时刻前无撤销 → 判定时刻落在每份授权窗口 → 每跳 scope ⊆ 上一跳 → 派发字节/目标/工具与批准一致且工具在末跳 scope 内。首失败即判决。
- **两个边界刻意放在宽的一侧，因为语料在量它们**：证据刚好等于上限算新鲜；撤销时刻等于判定时刻**已经生效**（`<=`），之后一秒不回推。后一条与 `delegator_right` 用同一个 token `grant_revoked`——两族说的是同一条规则，换成两个词就会让同一事实在两族里判出两种结果。
- **拒绝要指名**：`finding` 写到跳、grantId、时刻或操作，如 `revoked_before_decision:grant-1:2026-10-03T11:58:00Z:2026-10-03T12:00:00Z`、`scope_widened:1:ticket.delete`、`tool_not_in_leaf_scope:ticket.delete`。只写"拒绝"对持有一张被拒派发单的人没有用。
- **读者不能做的事写进模块**：它能判的是记录与自身一致、派发字节与批准的摘要一致；权威证据是否真实、撤销清单是否完整、副作用是否真的发生，它判不了——记录只是断言了这些。把断言当证明是本族最容易犯的错。
- **语料来源可复算**：`corpusDigest` 由本地按 `gen_vectors.py` 的拼法（排序键 JSON + 换行后 SHA-256）从已提交文件重算，每例 `record.json` 与 `dispatched.bin` 的 SHA-256 逐条比对声明值；改一个字节在任何判决之前就报错。
- **实测（本机 Windows / Python 3.13，对 `agent-evidence-vectors` @ `1ab5db7`，14 例 = allow 4 / deny 10）**：**14/14 与答案键全同**；拒绝分布 `dispatch_not_approved` 3，其余七个 token 各 1。任何"对所有成员给同一个答案"的读者最多得 4/14，测试把这条钉住。
- **测试**：`tests/test_authority_at_dispatch.py` 24 项（两处边界的 ±1 秒、撤销落在判定时刻与之后一秒、到期恰在判定时刻、scope 放宽指名、工具在末跳 scope 内但非批准项、检查顺序两组、缺 payload / 非 JSON / 空链归"读不动"而不是"放行"）；`tests/test_authority_at_dispatch_corpus.py` 8 项（`UIBC_AUTHORITY_AT_DISPATCH_CORPUS` 门控，含改一个字节即报错、改 record 即被自身声明哈希拒、常量答案上限 4/14）。带 env **32 passed**，不带 env 24 passed / 8 skipped。
- **本轮刻意不带的两件**：`verify-authority-at-dispatch` 子命令与 `uibc-authority-at-dispatch-report/1` 报告形状留到下一轮——报告形状的价值在于 `tools/report_lint.py` 能对它判定，只发 schema 不发判器，就是又一个"承诺了但验不了"的形状。读者与语料判据本轮完整。

## 未发布 — 2026-11-29（读得了对方的第八族：委托权 26/26，把"签名+到期+收窄"之外的第四件事也判了）

- **为什么做这件事**：`delegator-right/v1` 的 README 第一句就是冲着上一族来的——**只检查签名、到期与收窄的验证器会放行这里每一条 deny**。语料在 `agent-evidence-vectors` 的 `corpora/vectors-delegator-right`（26 例 = allow 7 / deny 19，`corpusDigest 255ee8c8…ad1ed`），措辞出自 OWASP AIT Pillar 2 §5.1 L4（Tymofii Pidlisnyi 2026-10-22 的提案）。选它是因为它问的是前七族都没问的问题：**委托方当时到底有没有这项权利，以及源端的撤销有没有来得及传到执行点**。
- **七道检查按语料 README 的顺序落地**（`uibc_core/delegator_right.py`，仅 stdlib）：contractId → 记录形状/类型/所有时刻带偏移 → 请求操作在末份 scope 且每份 scope ⊆ 上一份 → 每个非 root 的 grantor 在签发时持有委托该操作的 entitlement → 该 entitlement 未在判定前至少 `propagationLimitSeconds` 结束 → 链上任一 grant 未在源端移除该操作且已达限。首失败即判决。
- **两种放行，第二种值得读两遍**：`entitled`；`within_propagation_limit`——源端**已经**撤销，但撤销在判定时刻还没传到执行点。那是缓存容差，不是"权利还在"。整族的分界就在这两者之间：把任何源端撤销当成瞬时生效的读者，会把语料里那 2 例容差内的 allow 判成 deny；只看链的读者，会把 19 例 deny 全放行。
- **两处只有实跑才看清的边界**：① 契约有两个宿主——publisher 的 `identifiers.py` 明写 `probityai.github.io` 与 `probityai.org` 是同一契约、下一次发版会翻转；只认一个宿主的读者今天照样 26/26，翻转后会拒掉全部新记录，故按 scheme+host 逐字比较、两宿主都认，`http://`、尾斜杠、端口、大写、尾点一律不认；② 对方的 `strictjson.py` 拒重复成员、`NaN`/`Infinity`/溢出字面量，而 Python 的 `json` 保留最后一个重复成员、另一解析器可能保留第一个——所以这三类字节归 `malformed_record`，不交给解析器默认行为决定。
- **三处"语料没有用例、但必须拒"的自建立场**：契约外成员不静默忽略（record/hop/narrowing/right 四级）；严格 JSON 三拒；时刻必须带偏移。逐条写在模块 docstring 里，并在测试里固定。
- **两条刻意不做、写进 docstring 的边界**：记录的 `rights`/`narrowings`/`roots` 是生产方对源端事实的**断言**，撒谎的记录会过全部检查——没有源端自己的日志，任何读者都抓不住；`roots` 里的 grantor 被直接信任、不查 entitlement（`root_grantor_is_trusted` 测试点明这是契约最锋利处）。
- **报告行带第三样东西**：除了 `reason`（语料 token，可比答案键）与 `finding`（指到具体跳/主体/时刻/操作，如 `entitlement_ended:1:2026-10-26T11:55:00Z`），还带 `propagation_limit_seconds`——同一个记录在 300 秒和 300 小时下是两个判决，行里不写限制，读的人就没法复算。实跑暴露的一处：语料有一例把限制写成负数并被判 `malformed_record`，行照原样回显 `-1`；schema 原写"非负"会把这行判不合格，改成"允负但仅出现在因此被拒的记录上、放行行必须非负"，判器同步。
- **CLI 新增 `verify-delegator-right`**：`--case F` 判一份 `record.json`（退出 0 allow / 1 deny / 3 读不动），`--dir D` 逐条比对 `MANIFEST.json`，`--report` 追加 `uibc-delegator-right-report/1`，行里的 `exit` 跟判定走（不看是否与答案键一致），命令自身的退出码才表示是否全同。子命令总数 25，报告形状增至第九种。
- **实测（本机 Windows / Python 3.13，对 `agent-evidence-vectors` @ `08f16c3`，26 例 = allow 7 / deny 19）**：**26/26 与答案键全同**，每条 `record.json` 的 SHA-256 都等于 manifest 声明值，`corpusDigest` 由本地重算并相符。拒绝分布：`delegator_not_entitled` 5、`malformed_record` 6、`delegation_right_removed` 2、`ancestor_scope_removed` 2、`delegate_exceeds_delegator` 2、`contract_id_missing` 1、`contract_id_unknown` 1。"全拒"得 19/26、"全收"得 7/26。
- **测试**：`tests/test_delegator_right.py` 53 项（含 `until == issuedAt` 的严格小于边界、`until == deadline` 拒而 `deadline+1s` 允、narrowing 三时刻、契约 id 六种拼法、检查顺序四组互斥、严格 JSON 重复成员与四种非有限数）；`tests/test_delegator_right_corpus.py` 5 项（`UIBC_DELEGATOR_RIGHT_CORPUS` 门控，14 条精确 finding 逐例核对）；`tests/test_report_schema_families.py` 增至 21 行 / 九形状、新增 6 条本形状专属契约。带 env **58 passed**，不带 env 语料 5 项 skip。

## 未发布 — 2026-11-28（读得了对方的第七族：授权链 20/20，且每次拒绝都指名是哪一跳、哪个成员）

- **为什么做这件事**：`delegation-chain/v1` 问的是这一族里最难的一句话——**根授出的权，沿链传四手、每手都要比上一手更窄，传到末手时还包得住这个接收方吗**。语料在 `agent-evidence-vectors` 的 `corpora/vectors-delegation-chain`（20 例 = allow 3 / deny 17，`corpusDigest 25218b83…`），规范对应对方 `probity-records` 的 `grants.py`（`predicate/v1/capability-grant`）。选它不是因为体量，是因为它的断言最硬：链上任意一跳放宽一点，整条链就失去根的授权。
- **十五道检查按语料 README 的顺序落地**（`uibc_core/delegation_chain.py`，仅 stdlib）：contractId → 记录形状与时刻偏移 → 每份签名在自身 `issuerKey` 下验通 → 首份 issuer 是钉住的根、后份 issuer 是上一份 holder → 首份无 parent、后份 parent 等于上一份 body 的 digest → 判定时刻落在每份窗口内 → `maxDepth` 每跳至少降 1 → tools 子集 → 每个参数名与取值收缩 → audience 子集 → 到期不晚于父 → 预算不大于父 → 链上无吊销 digest → receiver 在末份 audience。
- **parent 与吊销都靠重算、不读记录自述**：parent 是 `SHA-256(JCS(父 body))` 现算出来的，`revoked` 列表里比对的也是现算的 digest——一份记录无法靠"写一个和自己拼法一致的 digest"蒙过去；签名域名是 `probity-grant-v1\0`，key id 是裸公钥的 SHA-256。
- **报告行同时带两套词表**：`reason` 是语料自己的十五个 token（答案键拿它比对），`finding` 是本读者的话——`tool_added:2:admin`、`argument_widened:3:search.region:ap`、`issuer_not_parent_holder:2`、`outside_window:1`。只说 `widens_arguments` 而不说是哪个参数，重新发证的一方根本无从改。`tools/report_lint.py` 用一张前缀→token 的表把两套词表钉在一起：同一行把 `widens_arguments` 记成 `widens_tools` 会被判不合格，而不是发出去。
- **三处"语料没有用例、但语义必须拒"的补充**（都在自建夹具里逐个验过）：① **子授权丢掉某个参数反而更宽**——语料的封闭世界参数约定下，不带该参数就回落到工具默认值，父级那段约束等于不存在；② 同理，丢掉 audience 也是更宽，而不是"没说就都行"；③ body 或 record 里出现契约没声明的成员（例如 `cnf`）直接拒，而不是静默忽略——签名过的字段若被忽略，就等于让生产者把含义越过每一个同样忽略它的读者。
- **两处只有实跑才看清的边界**：① 对方 `grants.py` 的 `validate_body` 会校验 `cnf`、approval、quorum 这些**本契约不带**的成员，直接把我们的记录喂给它会全拒，所以文档形状必须照契约来、不能照实现来；② 语料有一例空链，正是 `malformed_record` 的来源，说明"链长至少 1"这条得在形状检查里，不能等跑到第 4 步再靠索引越界。
- **CLI 新增 `verify-delegation-chain`**：`--case F` 判一份 `record.json`（退出 0 allow / 1 deny / 3 读不动），`--dir D` 逐条比对 `MANIFEST.json` 的答案键，`--report` 追加 `uibc-delegation-chain-report/1`。子命令总数 24。
- **实测（本机 Windows / Python 3.13，对 `agent-evidence-vectors` @ `08f16c3`，20 例 = allow 3 / deny 17）**：**20/20 与答案键全同**，且每条 `record.json` 的 SHA-256 都等于 manifest 声明的值——所以这一轮是对**对方发布的那串字节**判的，不是对本地改过的夹具判的。"全拒"的读者得 17/20、"全收"的得 3/20，两半分着报。
- **测试**：`tests/test_delegation_chain.py` 54 项（测试期自签四跳链，不 vendor 对方文件）：每一族拒绝码逐个、签名/根/上一手 holder/parent/窗口/深度、五个收缩轴、吊销与接收方、以及 **8 组"两个错同时存在先报哪一个"的顺序测试**（签名先于任何收缩轴、授权先于 parent（拼接过的一跳可以带着正确 digest 却由外人签）、窗口先于深度、深度先于工具集、工具集先于参数集、参数先于 audience、audience 先于到期、到期先于预算、预算先于吊销、吊销先于 receiver）；`tests/test_delegation_chain_corpus.py` 5 项（`UIBC_DELEGATION_CHAIN_CORPUS` 门控，默认 skip），其中一条专门核对发布字节的 hash；`tests/test_report_schema_families.py` 从 20 项扩到 27 项（18 行 / 八种形状 / 新增 7 条负例）。
- **边界**：这是我们读他们公开语料的自测，不是他们 harness 复跑；20/20 是"两边对同一份文件给出同一答案"，不是"我们的判法被他们认可"。三处补充拒绝（丢参数、丢 audience、契约外成员）语料里没有对应用例，覆盖只有我们的自建夹具。

## 未发布 — 2026-11-28（读得了对方的第六族：吊销清单的 delta 形态 52/52，两种形态并存都读）


- **为什么做这件事**：对方 `probity-records` 在 0.10.0 起把吊销清单改成 **delta**——每份只列它**新**吊销的条目，状态要靠按 `seq` 与 `previous` 折叠整条链。这不是"另一份清单"，是"同一份清单的另一种含义"：一份已按 v1 签发的清单仍按 v1 有效，所以只认一种形态的读者会拒掉流通中的一半。规范在 `packages/probity-records/src/probity_records/revocation.py`（读到全文 348 行），语料在**另一个仓库** `probityai/probity` 的 `packages/probity-records/vectors/shared/revocation.json`（52 例，`spec/predicates/REGISTRY.md` 只登记了类型名，顺着它找不到语料）。
- **信封不变，含义变了**：域名仍是 `probity-revocation-v1\0`，签名仍是 Ed25519 over JCS(body)，根仍由带外钉住——因此**复用** v1 的 shape/base64/时间/标识符助手与 aee 的 JCS/Ed25519，而不是抄一份：两种形态对同一串字节必须给出同一判决，只有共用同一段代码才谈得上。
- **五处只有把规范读完才做得对的规则**：① 条目只能出现一次，已在本链早先清单里吊销过的条目再出现即 `revocation_entry_repeated`（否则后一份清单能悄悄"解吊销"）；② **空条目表是合法的**（新序号+新签发时刻，什么都不新吊销，就是一次新鲜度声明）；③ `idp-key` 是第八种 kind，标识是 **RFC 7638 thumbprint**（43 位 base64url、末位只取 `AEIMQUYcgkosw048`）而非本格式的 64 位小写 hex；④ 类型名可在**两个宿主**下（`probityai.github.io` 与 `probityai.org`），按 scheme+host 逐字比较，`http://`、带端口、大写、尾点都不算；⑤ 根轮转 =（根集 ∪ 被本表吊销的根的 successor）− 已早吊销的 successor − 本表吊销的全部键。
- **新增 `uibc_core/revocation_delta.py`**（仅 stdlib）：`verify_chain(roots, lists)` 按给定顺序折叠出 `RevocationState`（累计条目、根集、head、seq、签发时刻、链 id），10 个拒绝码按 **shape → signer_not_a_root → signature_unverified → other_chain → rollback → gap → previous_mismatch → time_reversed → entry_from_future → entry_repeated** 的顺序报首个失败；`judge_suite` / `load_suite` / `judge_case` / `judge_chain_file` 四个入口。
- **两处只有实跑才暴露的坑**：① 语料里有一条 `seq` 超过 2^53 的用例，若走 v1 那条含整数范围检查的解析器，**整份语料**会被判成不可读（52 条全丢），所以 suite/chain 入口改走只做重名/浮点/深度/标量拒绝、不做整数范围检查的解析器，让那一条按 `revocation_list_shape` 正常拒绝；② 签名与 `issuerKey` 的"规范 base64"必须与**交付原串**逐字比较，先剥换行再比会把带换行的签名当成验通。
- **一处按语料才看清的归属**：非规范 base64 的签名属于 `signature_unverified`（**不是** shape）——上游在验签的 try 块里因解码失败抛出，读者最该知道的是"这份清单认证不了"，而不是"这份清单拼错了"。原型首轮 51/52，唯一差异就是这一条（RL25），改后 52/52。
- **CLI 新增 `verify-revocation-delta`**：`--suite F` 逐条比对答案键、`--suite F --case ID` 判一条、`--chain F` 折叠一份 `{"roots":[…],"lists":[…]}` 文档；退出码 0 接受 / 1 拒绝 / 3 读不动；`--report` 追加 `uibc-revocation-delta-report/1`。子命令总数 23。
- **报告行把"接受之后的状态"写进去**：接受行带 `head`（`sha256:`+64 hex）与 `seq`，拒绝行的 `head`/`seq` 必须为 null——下一份清单要接的正是这两个值，写不出就没法把判定串成链。`tools/report_lint.py` 扩到**七种形状**，判两条 schema 表达不了的跨字段规则：接受行无 head、拒绝行带 head。
- **实测（本机 Windows / Python 3.13，对 `probityai/probity` @ `c86b20c`，52 条 = accept 7 / reject 45，文件 sha256 `e9d4284d…ef00fc`）**：**52/52 与答案键全同**——7 条接受逐字段比整份折叠状态（head、签发时刻、链 id、八个吊销集合、根集、seq），45 条拒绝比对 token 与位置；拒绝码分布 shape 24、signer_not_a_root 6、signature_unverified 4、entry_repeated 3、gap 2、rollback 2、from_future 1、other_chain 1、previous_mismatch 1、time_reversed 1。"全拒"的读者能得 45/52、"全收"的得 7/52，所以语料测试把两半分着报。
- **测试**：`tests/test_revocation_delta.py` 41 项（测试期用包内 Ed25519 从固定种子自签，不 vendor 对方文件）：折叠、空表新鲜度、八种 kind、10 个拒绝码逐个、11 个 shape 参数、两宿主类型、根轮转三例（同一表吊销 successor、早先已吊销的 successor 不再入根）、CLI 退出码与报告行、大 seq 仍可判；`tests/test_revocation_delta_corpus.py` 5 项（`UIBC_REVOCATION_DELTA_CORPUS` 门控，默认 skip），其中一条专门确认"表内轮转真的被折叠"而不是只对了退出码。
- **边界**：这是我们读他们公开语料的自测，不是他们 harness 复跑；52/52 是"两边对同一文件给出同一答案"，不是"我们的判法被他们认可"。delta 形态目前只有这一份语料（在 records 包里而非 vectors 仓），所以"两种形态并存都读"的覆盖面就是这一份 + 我们自建夹具。

## 未发布 — 2026-11-28（读得了对方的第五族：卡片回执 49/49，且把"读不懂吊销状态"判成拒绝）

- **为什么做这件事**：对方 `agent-card-receipt/v1` 问的不是"证据包自洽吗"，而是"某张 A2A 卡片被外人跑过、评过，那份评分到此刻还算数吗"。它把三件事绑在一处：卡片的**规范化摘要**、评分的**有效期**、以及**吊销状态**。前四族的读法在这里都只对一半——卡片是浮点数合法的 JSON（本仓规范化器是 integers-only），摘要在**去掉顶层 `signatures`** 之后算，而吊销清单换了信封（DSSE、`application/vnd.agent-evidence.agent-card-receipt-revocations.v1+json`）。
- **新增 `uibc_core/agent_card_receipt.py`**（仅 stdlib）：15 条规则按序报首个失败，16 个理由 token，唯一接受理由是 `receipt_current`；决策只有 accept/reject，退出码 0/1（读不动是 3）。
- **卡片摘要三处细节，三处都成了语料里的案子**：排除的是**解析出的成员名**（`"signatur\u0065s"` 与 `"signatures"` 同待遇，按原始文本比对就会与所有合规实现分歧）；排除**只做一层**（扩展里的 `signatures` 留在被摘要的字节里）；只排除那一个成员（`additionalSignatures` 与目录默认成员照原文进摘要，不做剪裁）。
- **本仓规范化器在本族不适用，因此另写了一份 RFC 8785 数字形态**：`0.93`、`1e-06` 在卡片里是普通值，而 `_jcs_float` 会直接拒绝非整数浮点。ECMAScript `Number::toString` 的形态在这里自实现（含 `-0 → "0"`、`1e-21` 边界、次正规数），并用 **RFC 8785 附录 B 的位数表**逐条从原始 bits 校验 25 条；另把成员排序仍按 UTF-16 code unit、字符串仍按 RFC 8785 转义。已有 `_jcs_dumps` 未改一行——四个既有 reader 的剖面没有被本族改写。
- **吊销状态的四条拒绝就是本族的要点**：清单**缺失**（`revocation_list_absent`）、**不可读**（`revocation_list_malformed`）、**不是收据签名者那把钥匙签的**（`revocation_list_signature`）、**窗口不含检查时刻**（`revocation_list_stale`）一律判 reject。"我读不到"不是"它是好的"，这条口径与前四族一致，但在本族更容易被"没有清单就跳过"悄悄放过。
- **CLI 新增 `verify-agent-card-receipt`**：`--case DIR` 判一个四件套目录（`card.json` / `statement.json` / `context.json` / 有则 `revocations.json`），最后一行 stdout `{"decision","reason","exit"}`；`--dir D` 逐条比对 `MANIFEST.json` 答案键；`--report` 追加 `uibc-agent-card-receipt-report/1`。子命令总数 22。
- **报告行带上了自己算的摘要**：`subject_digest` 是校验器重算的 64 位小写 hex——复核者拿卡片自己再算一遍就能验算术，而不必信断言；`card_digest_mismatch` 那一行写的是"算出来的这个"，不是"收据说的那个"。
- **实测（本机 Windows / Python 3.13，对 `corpora/vectors-agent-card-receipt` @ head `08f16c3`，49 条 = accept 13 / reject 36，`corpusDigest 4eab50c3…8e18`）**：**49/49 决策与理由全同**，且 16 个 token 的分布逐项与答案键一致（不是"总数对、个别错"）；`--dir` 打印 `49/49 members conform to the corpus answer key`、exit 0。`corpusDigest` 由文件字节重算（sha256 over 排序后的 entries JSON + `\n`）与声明相同，确认读的是同一版语料。
- **红队（自建夹具，不 vendoring 对方文件）**：每个理由都有一条"只改一处"的夹具；另加三条**顺序**夹具（摘要不符先于过期、过期先于清单缺失、卡片读不动先于摘要比对），因为两个校验器对"看到了哪个故障"不一致就没法比较。`tests/test_agent_card_receipt.py` 63 项 + `tests/test_agent_card_receipt_corpus.py` 4 项（`UIBC_AGENT_CARD_RECEIPT_CORPUS` 门控，默认 skip）。
- **边界**：这是**我们读他们公开语料**的自测，不是他们 harness 复跑；卡片摘要规则取自语料自带的语句，不是 A2A 一致性测试结论；回执里的 `result` 只被校验为词表内取值（`fail`/`degraded`/`pass_indirect`/`pass`），不校验它是否"真的"评对了——本族证明的是回执**有效且未吊销**，不是 agent 配得上那个 `pass`。本条未改版本、未重封归档。

## 未发布 — 2026-11-28（三种报告格式补齐 JSON Schema，五种形状一个判器）

- **为什么做这件事**：上一件收尾时，`uibc-mcp-authz-report/1`、`uibc-revocation-list-report/1`、`uibc-key-revocation-list-report/1` 只是"自描述"的 JSON——没有 schema，`tools/report_lint.py` 也不认它们。一个格式对外承诺了形状却没人能机器核，等于承诺只在自家脚本记得的时候成立。
- **新增三份 draft 2020-12 schema**：`interop/mcp-authz-report.schema.json`、`interop/revocation-list-report.schema.json`、`interop/key-revocation-list-report.schema.json`，`additionalProperties: false`，把跨字段约束（schema 子集表达不了的那些）写成 `$comment`，并逐条落进判器。
- **`tools/report_lint.py` 扩到五种形状**，按行的 `format` 分派，互不借用规则。判的正是三种套件最容易说错的地方：拒绝却 exit 0；`no_statement` 被记成 `not_revoked`；`rejected` 被归进 PASS；到了判决却不说依据哪条规则（`basis.rule`）；`ERROR` 行还带 verdict/reason/index。错误信息点名，不写"invalid line"。
- **测试** `tests/test_report_schema_families.py` 11 项：正例用 CLI 自己的 `_mcp_authz_line` / `_revocation_list_line` / `_key_revocation_list_line` 生成（不手抄，字段改名时会一起动），九种行（每种形状 PASS/FAIL/ERROR 各一条）必须过判器；八条负例必须被点名拒绝；装了 `jsonschema` 时再把三份 schema 当 JSON Schema 校验一遍并对我们的行实跑。
- **边界**：schema 只约束**我们产出的格式**（`uibc-*-report/1`），不是对方语料的形状；判器不替任何外部 producer 背书，判的是"这一行是否符合它自称的格式"。

## 未发布 — 2026-11-28（读得了对方的整套吊销判定：13/13，五判决九理由）

- **为什么做这件事**：上一件把 cumulative 吊销链读通了，但对方还有一族 `key-revocation-list/v1`——它问的不是"这份清单是否自洽"，而是"某个键在某个时刻是否被吊销"，并把答案分成五种：`revoked` / `not_revoked` / `no_statement` / `rejected` / `stale`，对外验证器契约是 exit 0/1/2/3/4。这一族的关键在于三处不易做对的边界：信任只能由**从键重算**的 thumbprint 决定（信封自称的那一串不算），已被看见的吊销不能被后来的清单抹掉，清单没覆盖的键只能答"没有陈述"而不是"未吊销"。
- **新增 `uibc_core/key_revocation_list.py`**（仅标准库）：按对方四道检查的**同一顺序**判——签名键是否可信（重算 thumbprint）→ 清单签名是否验通 → 是否早于上一份已接受清单 → 时钟是否越过 `nextUpdate`；通过后再读：本地清单条目生效 ⇒ `revoked_in_list`，先前见过且生效 ⇒ `revoked_kept_from_earlier_list`，任一处有记录但未到期 ⇒ `revocation_not_yet_effective`，未覆盖 ⇒ `no_statement`，覆盖而无条目 ⇒ `not_revoked`。
- **多写两条自己的拒绝**（对方是折叠、不报）：一是时间不是该套件比较所用的唯一 UTC 秒拼法（`key_revocation_list_shape:*`）——两种拼法按文本比较会答出不同结果，所以先拒而不比；二是同一个键两条记录给出不同生效时刻（`key_revocation_list_conflict:*`）——对方用 last-wins 字典，会答而说不出答的是哪一条。这两条都只在语料之外触发，13 条一条不受影响。
- **CLI 新增 `verify-key-revocation-list`**：`--case F` 打印 `{"decision","reason","exit","basis","facts"}` 并以判决为退出码（0/1/2/3/4，正是该套件跑外部验证器的方式）；`--dir D` 逐条比对答案键并把四条结论（判决、理由、以及清单声明的两项签名事实）一起对；`--report` 追加 `uibc-key-revocation-list-report/1`。子命令总数 21。
- **实测（本机 Windows / Python 3.13，对 `corpora/vectors-key-revocation-list` @ head `08f16c3`，`corpusDigest f790ade4…e77`，13 条）**：**13/13 判决与理由全同**，且两条 `retained` 事实（信封自称 thumbprint 是否诚实、签名是否在被携带的键下验通）逐条与 MANIFEST 声明一致；`--dir` 打印 `13/13 members conform to the corpus answer key`、exit 0。另用本仓自己重算 `corpusDigest`（按文件字节、不是按声明哈希）与 MANIFEST 相同，确认读的是同一版语料。
- **一处只有按契约才看得见的差别**：四种不同故障都落在 `rejected`，报告若只写 `rejected` 就没法复核，因此每行同时带 `reason` 与 `basis`（`trusted_by_recomputed_thumbprint` / `signature` / `freshness` / `retained` / `absent` / `shape`），说明这条判决是哪条规则给的。
- **测试**：`tests/test_key_revocation_list.py` 36 项——18 个夹具（固定种子签一次、base64 内嵌，测试期不产签名）、五判决与退出码契约、检查顺序（不可信签名者先于坏签名）、自称可信 thumbprint 不能换来信任、已见吊销在后续清单里存活、下一更新时刻仍是当前而晚一秒即 stale、两种时间拼法被拒、同键两时刻被拒、`retained` 由字节重算、CLI 以判决而非 pass/fail 退出；另 `tests/test_key_revocation_list_corpus.py` 两条语料门（`UIBC_KEY_REVOCATION_CORPUS` 门控，默认 skip），其中一条专测 `corpusDigest` 可由文件字节重算。
- **边界**：这是**我们读他们公开语料**的自测，不是他们 harness 复跑；`uibc-key-revocation-list-report/1` 当时尚无 JSON Schema（同日补上，见上一条）；本族在对方语料之外没有夹具，key 覆盖面（`keysCovered` 之外键的"没有陈述"）只在语料那一条上验过。本条未改版本、未重封归档。

## 未发布 — 2026-11-28（读得了对方的吊销清单，并把"折叠"本身当验收对象）

- **为什么做这件事**：对方 11-27 新登记了 `predicate/v2/revocation-list`（delta 形态，只带本次新增吊销、靠序号与摘要链到上一条）与 `corpora/vectors-revocation-list`（87 条）。吊销是这类证据体系里唯一"必须能撤回"的语义：读不懂一条吊销链，就等于只能证明"曾经发生过什么"，不能证明"现在还算不算"。此前本仓 `revocation-list` 字样 0 处，自有 `revocation-digest` 是另一套口径，不冒充。
- **新增 `uibc_core/revocation_list.py`**（仅 stdlib）：一条签名清单是 `{"body":BODY,"sig":base64(Ed25519 over "probity-revocation-v1\0" || JCS(BODY))}`；规范化与本仓证据层同一套（RFC 8785 的 integers-only I-JSON 剖面），验签同一套（RFC 8032，严格点解码），所以两边对同一串字节得出同一个判定。折叠按对方参考验证器的顺序实现：形状 → 签名者是否为钉住的根 → 签名 → 链号是否换链 → 序号是否回退 → 是否有空号 → 上一版摘要是否对上 → 签发时刻是否倒流 → 条目是否来自未来 → 是否丢了已发布条目。条目一经发布，后续清单必须逐字节保留，折叠时才带得走。
- **十个拒收码与原样细节**：`revocation_list_shape`（27 种具名形状故障）、`_signer_not_a_root`、`_signature_unverified`、`_other_chain`、`_rollback:SEQ<=SEQ`、`_gap:SEQ>NEXT`、`_previous_mismatch`、`_time_reversed`、`revocation_entry_from_future`、`_drops_entry:KIND:ID[:12]`。回退与空号把两个数都写进拒理由，因为"哪一条被拒"与"当时手里是哪一版"是两件事。
- **根的换代**：一条清单吊销某个根键时，若该条带 `successor`，新键在**本条生效前**加入钉住集合，随后被吊销的键一律移出——同一条里既给后代又吊销后代的，后代不留（顺序不能靠条目排序碰运气）。
- **CLI 新增 `verify-revocation-list`**：`--case DIR` 判一个案（`roots.json` + 按序 `list-*.json`）并把 `{"verdict","reason","index"}` 作为最后一行 stdout 输出；`--dir DIR` 判整个语料并与 `MANIFEST.json` 答案键比对；`--report` 追加 `uibc-revocation-list-report/1` 行。
- **实测（本机 Windows / Python 3.13，对 `corpora/vectors-revocation-list` @ head `1ab5db7`，`corpusDigest 87dfad7d…be95`，87 条 = accept 9 / reject 78）**：**87/87 五项字段全同**——decision、拒在第几条清单、`code:detail`、到该条为止的每份清单 `ListDigest`（读不动的记 `null`）、以及判决时手里的那一版（`head`/`seq`/`listId`/`issuedAt`/`roots`/七个类别的已吊销集合）。`--dir` 打印 `87/87 members conform to the corpus answer key`、exit 0；`--case` 对回退案打印 `revocation_list_rollback:1<=2 at list 2`。
- **两处按实测改掉的真问题**：(1) 超出精确整数范围的 `seq`（`9007199254740992`）必须在**解析期**就判整份文件不可读（`signed_list_unreadable`），而不是晚一步说成 `shape:seq_not_a_positive_exact_integer`——前者是"这串字节不是我们能读的文档"，后者是"文档里这一项不合规"，两句话指向不同的责任；(2) 标准 base64 解码要像 Go 一样忽略行内换行，再由"重编码是否同字"给出 `not_canonical_base64`，否则一个带换行的键会把"非规范拼写"错记成"根本不是 base64"。
- **测试**：`tests/test_revocation_list.py` 21 项，全部用**一次性签好、按 base64 嵌入的固定夹具**（固定种子，测试不携带签名器）：空首表在force、第二条带得走第一条的条目、回放判回退、跳号判空号、上一版不符、丢条目被点名、未钉住的键、签名篡改、根换代后交棒、换代前后两处各自被拒、七种形状故障、整份不可读、换 body 后签名失效、按目录判案。另 `tests/test_revocation_list_corpus.py` 一条语料门：设 `UIBC_REVOCATION_CORPUS` 指向对方语料目录时才跑全量比对，默认 skip——第三方语料不 vendoring 进本仓。
- **边界（写在这里而不是脚注）**：这是**我们读他们公开语料**的自测，不是他们 harness 复跑；读的是 cumulative 链，`predicate/v2` 的 **delta 形态本身**（只带增量、需要把多条增量折进同一状态）仍未读；`uibc-revocation-list-report/1` 尚无 JSON Schema；本条未改版本、未重封归档。

## 未发布 — 2026-11-28（读得了对方的 MCP 授权语料，且先证明自己没把"没检查"算成"失败"）

- **为什么做这件事**：#766 里对方给了我们一个更硬的说法——"未检查不等于失败"，并公开了 AER-1 的 kit 与语料。#595 用那份 kit 照出我们自己的缺陷：`verify-dir` 把没有 `manifest.json` 的目录判 FAIL。改完那一处之后，新的一步是把对方新登记的 `corpora/vectors-mcp-authz`（11 条观测、1 accept / 10 reject）读进来。动机不是"再刷一个数"，而是：对方用**判定约定**（verifier 最后一行 stdout 输出 `{"verdict","codes"}`、reject 成员须 invalid 且命中它自己的码）把"读得懂"具体化成了可执行的东西，我们的读者若对不上，就等于在自己的口径之外另立一套。
- **新增 `uibc_core/mcp_authz.py`**（仅 stdlib）：八个 surface 各自检查——受保护资源元数据（PRM 供体与 `resource` 逐字节相等、`authorization_servers` 非空且含本 AS、`header` 是唯一承载方式、不得出现 `offline_access`）、401 挑战（缺 `resource_metadata`、非 Bearer、`offline_access`、把 403 场景答成 401）、AS 元数据（非 JSON、缺 S256、缺 `code`、issuer 与本 AS/PRM 不符）、DPoP（`typ` 必须是 `dpop+jwt`、alg 必须非对称、私钥字段不得出现、`htm`/`htu`/`ath` 逐个比对、`jti` 重放、`cnf.jkt` 绑定）、工作负载联合（issuer 不在信任集、aud 不符、过期、subject 无绑定、scope 被放宽）、客户端元数据文档（`client_id` 必须是干净 https URL、文档自述 ID 必须相同、不得出现对称密钥、重定向必须登记、支持位必须已宣告）、身份断言授权（`typ`、aud、client、过期、`jti`）。`jwk_thumbprint` 按 RFC 7638 自算，`ath` = base64url(sha256(token)) 自算——不 import 任何共享实现。
- **"没观测到"与"观测到缺失"分开**：surface 未出现在 `observed` 里就跳过，不产出"缺失"码。这直接来自 #595 的教训：把不可判定写成失败，比漏报更容易骗过自己的看板。
- **CLI 新增 `verify-mcp-authz`**：`--file` 判一条并把 `{"verdict","codes"}` 作为最后一行 stdout 输出（对方 harness 读的就是这一行）、`--dir` 判整个语料并与 `MANIFEST.json` 的答案键逐条比对、`--report` 追加 `uibc-mcp-authz-report/1` 行。verdict 与 codes 一起走，没有 codes 的判定是意见。
- **实测（本机 Windows / Python 3.13，对 `corpora/vectors-mcp-authz` @ `08f16c3`）**：**11/11 通过其判定约定**（1 accept 判 valid、10 reject 判 invalid，每条至少命中一个自己的码，期望码一条未漏）；`--dir` 模式打印 `11/11 members conform to the corpus answer key`、exit 0。附加码两条（`resource-metadata-defective` 上的 `as-issuer-not-in-prm`、`settings-inconsistent` 上的 `challenge-resource-metadata-missing`）**照报不吞**——条件成立就写出来，约定允许附加码。
- **一处按实测改掉的真问题**：首轮 `Basic realm=` 的 401 既报 `challenge-scheme-not-bearer` 又报 `challenge-resource-metadata-missing`。RFC 6750 的 auth-params 只挂在 Bearer 上，从 Basic 头里读 `resource_metadata` 等于替服务器编造它没说过的字段；改成只有 `scheme=bearer` 才读参数，`challenge-defective` 仍在 Bearer 头里正确报出缺 `resource_metadata`。
- **测试**：`tests/test_mcp_authz.py` 31 项，全部内联构造单 surface 故障（不 vendoring 别人的 fixtures——邻居改文件导致我们变红，教不会本仓任何事）；含"未观测≠缺失""Basic 头不产出 Bearer 参数"两条口径测试，以及 CLI 契约测试（最后一行可被 `json.loads` 成 `{"verdict","codes"}`、valid exit 0 / invalid exit 1）。
- **边界**：这是**我们读他们的语料**的自测，不是他们 harness 复跑；`predicate/v1|v2/revocation-list`（含 delta 形态的序号+摘要链折叠）仍未实现；报告格式尚无 JSON Schema；本条未改版本、未重封归档。

## 未发布 — 2026-11-27（能产出同一 profile 的语句，而不只是读别人的）

- **为什么做这件事**：读者落地后互操作仍只有一半——对方的 rail 可以喂我们，我们却没有一条语句可供对方读。"读得懂别人"是审查别人的能力，"拿得出自己的"才是被审查的资格；缺后一半，任何"互操作"都只是单向取材。
- **新增 `uibc_core/scitt_cose_emit.py`**：确定性 CBOR 沿用 `cose_min`，外壳加 CBOR tag 18；protected 头写 alg(-19)、kid、CWT Claims（只一次）、content-type、typ，观察位置在则**强制**写进 `crit`（不给"存在但不 critical"这个口子，因为那正是读者会拒的形状）；回执放 unprotected 的 394，每条 vds=1、inclusion proof 在 396/-1（内容为 `[tree_size, leaf_index, path]` 的 CBOR），并对"自己从证明里重算出的 root"签名——签名覆盖 root 而非条目，正是"回执针对别的叶"会被拒的原因。Merkle 树按 RFC 9162 §2.1.1 自建、审计路径按 §2.1.3.2（3 叶长度为 2/2/1、4 叶为 2/2/2/2，已写进测试固定下来）。
- **CLI 新增 `emit-cose`**：`--out / --count / --at(必填) / --exp / --nbf / --detached-index`，两个 seed **必须显式传入**（不给默认值：一个能签名的默认种子，迟早会被当真用）。产出 `statements/*.json` 与 `MANIFEST.json`（带 `vectors` 列表，所以本仓的语料模式读得回自己产的东西），并在产出后**逐条用 `verify_transparent_statement` 读回**、打印、可选写 `uibc-scitt-cose-report/1` 行。产而不读的生成器等于没有验收。
- **实测（本机 Windows 10 / Python 3.13）**：`emit-cose --count 3 --at 1785000000`（含 1 条 detached）→ 读回 **3/3 valid**，树 root `052d3ad994eb059c…199d`；再用 `verify-cose --manifest … --statements …` 的语料模式读同一批 → **3/3 与声明一致**。
- **生产侧把读者的两个真缺陷照出来了（本次一并修掉）**：(1) `verificationTime` 若是整数，`_epoch` 只认 RFC 3339 字符串 → 返回 None → `exp`/`nbf` 整段被**静默跳过**，同一串字节在任何时刻都判 valid；(2) `sub` 若按 payload 字节的摘要计算，就与 payload 自述的 subject 摘要不符（读者正确地报 `subject-digest-mismatch`）。两条都改成显式处理：整数时刻直接用，`sub` 取自 payload 自述且不一致即抛错。
- **回归**：修完重测对方 `vectors-scitt-cose` 27 条，**27/27**（witness 时刻 `1789041600`）与 **26/27**（各自 `verificationTime`）均未漂移。
- **测试**：`tests/test_scitt_cose_emit.py` 15 项——单条与三条读回、同输入同字节、detached 有/无 payload、`sub` 不符抛错、过期与未生效被拒、kid 未知被拒、篡改 payload 导致签名失败、回执指向别的叶被拒、审计路径长度、剥掉 inclusion proof 被拒、观察位置必进 `crit` 且读回标为自报、CLI `emit-cose` → 语料模式回读全绿。
- **边界（写在这里而不是脚注）**：`emit-cose` 只产"应当 valid"的语料，不产 reject 语料；归档未重封、版本未动；**对方 Go 侧 reader 是否接受我们产的语句未测**（本机无 Go 工具链），所以"对方能读我们"这句话目前不成立，也不进任何对外主张。

## 未发布 — 2026-11-27（读得了对方的 SCITT/COSE 语句：外部 rail 点名的那半个缺口）

- **为什么做这件事**：`probityai/agent-evidence-vectors` 的 external rail 把我们的验证器喂进 27 条 `vectors-scitt-cose` 成员，得到 27 执行 / 0 通过 / 27 失败 + 4 次 suite 级拒绝，点名 `external-output-absent`，理由是"exit 2 且不写报告行"。输出侧在 #584/#588 补上了（读不了也留一行、退 3）。真正剩下的那一半是**读不了**：那是带 CBOR tag 18 的 COSE_Sign1，protected 头里有 CWT claims、私有用途标签 -70001 的观察位置，unprotected 头里是 RFC 9942 回执与 inclusion proof——`cose_min.py` 的确定性 CBOR 子集没有 tag，算法只认 -8，故每条都只能答"读不了"。一个验证器读不懂国际 profile 点名的格式，就没有互操作可讲。
- **新增 `uibc_core/scitt_cose.py`**：按 profile 第 6 节的顺序实现 8 个阶段——(1) tag 18 且 protected 头为 RFC 8949 4.2.1 确定性编码（最短形式、key 按自身编码字节序、无重复）；(2) crit 只点 protected 里有的标签、只点本 profile 定义的标签、观察位置在就必须进 crit；(3) 算法必须是 -19，-8 按标识符拒、-7 连同"算法混淆"一起拒；(4) kid 解析到唯一可信 key、detached payload 先接回再验签；(5) CWT claims 两个桶里只出现一次、iss/sub 齐全、sub 必须等于 payload 的 subject 摘要、iss 必须等于验签那把 key 绑定的身份；(6) exp/nbf 按给定的判定时刻；(7) 登记条目 = 去掉 label 394 的字节（**按原 span 重组，不重编码**，重编码会悄悄改掉回执证明覆盖的字节），每条回执 vds 必须为 1、必须带 inclusion proof、必须按自己重算出的 root 验签；(8) 至少一条回执走完第 7 阶段。观察位置照读不丢：`reachableByObserved=true` 的行里会明写"这是自报，不是外部观察"。
- **inclusion root 自己重算**：按 RFC 9162 §2.1.3.2 逐行走，不 import `merkle.py`，也不读文件里给的 root。理由与对方 profile 第 9 节同构：与生产输入的那套算术共享实现，就无法与输入 disagree，共同缺陷在两处都看不见。
- **实测（本机 Windows 10 / Python 3.13）**：`verify-cose --manifest MANIFEST.json --statements statements/ --at 1789041600` → **27/27 与语料自己声明的答案一致**（6 accept 全 valid、17 reject 逐条命中它声明的 code、4 indeterminate 命中任一 readings）。判在每条向量自带的 `verificationTime` 上是 **26/27**：差的那一条是过期成员，它的 `exp`（1789038000）晚于文件里写的 `verificationTime`（1788955200）、早于语料 witness 用的时钟（1789041600）——同一串字节在不同时刻两个答案，两个数都写出来，不挑好看的那个。27/27 是**我们自己读他们公开语料**的自测，不是他们的 rail 复跑。
- **报告形状是第二种，不硬塞进第一种**：`interop/scitt-cose-report.schema.json`（`uibc-scitt-cose-report/1`：vector / verdict / codes / notes / conforms_to_expected / verifier 身份 / when / exit），因为包报告的 `checks_failed` 只收 `S` 号，而这个 profile 的拒理由是"回执没有 inclusion proof""算法已弃用"这类具名故障，没有 S 号可写。`tools/report_lint.py` 现在按 `format` 分派两套规则并说明自己用了哪套；投毒负控照旧：invalid 不带 code 被拒、valid 带 code 被拒、exit 与 verdict 不一致被拒。
- **测试**：`tests/test_scitt_cose.py` 22 项，全部**自己构造**语句与 Merkle 树（不 vendor 对方语料，也不借对方的生成器）：1 条 accept、detached 一条、条目去回执后逐字节等于原语句、签名篡改、-8 弃用、-7 混淆、sub 不符、iss 不符、过期（两个判定时刻各判一次）、无 vdp、leaf_index 越界、回执针对别的条目、vds 未登记、label 15 两桶重复、观察位置不进 crit、crit 点到不在 protected 的标签、crit 点到本 profile 未定义的标签、protected 头非确定性顺序、字节不是 tag 18、没有回执；外加 CLI 两成员语料 2/2、indeterminate readings 的判定规则。
- **`interop/CONSUMERS.json` 改写**：`scitt-cose-statement-vectors` 从 `not-consumed` 改为已实现，并写清两个数（27/27 与 26/27）与仍未闭合的那半步（对方 rail 未复跑）；新增 produce `uibc-scitt-cose-report`；`not_claimed` 增一条"能读懂别人语料不等于别人给你背书"。

## 0.5.8 — 2026-11-27 构建（**未发布到 PyPI**：缺 trusted publisher）

- **构建事实**：本机（Windows 10 / Python 3.13）`tools/build_conformance_bundle.py 0.5.8` → `conformance/uibc-conformance-0.5.8.zip` **389,203 B** / `sha256:a5c0e5b703ee8dd9293844d759df9cf2fad2b865c9271c98c7548393ddf71ffc`，pin `anchors/pins/uibc-conformance-0.5.8.sha256`；空目录 `python run.py` → `strict 58/58`，rc=0。**同一棵树在 Linux 上构建得到的是另一套字节（389,201 B / e57c052f…）**——归档并不跨操作系统逐字节相同，所以 pin 必须连"哪台机器构建"一起说。
- **为什么不是把 0.5.7 升为正门**：0.5.7（389,197 B / `fd37e0f8…512a`）已公开、pin 已发布。升正门要改版本串 → `uibc_core.pyz` 变 → 必须重封 → 覆盖已公开字节，撞 `tests/test_published_bytes_are_never_rewritten.py`。一个版本号对应一套字节，所以另起 0.5.8。
- **没有发布，是决定**：PyPI 上本仓仍无 trusted publisher 条目（0.5.0–0.5.6 都走 long-lived token，`tools/check_pypi_provenance.py` 报 `2 of 2 file(s) lack provenance`）。条目建好之前推 `v0.5.8` 只会再造一份无 provenance 的产物，故 **tag 未推、PyPI 未动**。
- **换行这条写下来**：归档与回执必须在 **git 归一化之后的工作树**上产生。用 Git-data API 传 blob 不经过 `text=auto eol=lf`；而手动把整树刷成 LF 会改坏 `accept-binary` 这类本来就存 CRLF 的用例（58 → 57）。这次只改动了版本、文档与 pin 这几处文本，语料与 oracle 的字节一律不动。
- **发布页读 pin 的读取器修了一处**：`tools/make_release_pin.py` 先试 `gh release view <tag> --json assets`，再退回两条 API 查询。第一次推 tag（run 45987858244，v0.5.8 的首个 tag）时两条 API 查询都以 `cannot read v0.5.8: cannot iterate over: null` 结束，页面上却明明有九个附件——于是发布页因缺自己的 pin 一直停在 draft。`gh release view` 对 draft 与公开页都能解析，不再拿 null 去迭代。
- **生成器改了一处**：`tools/outsider_rerun.py` 写 `docs/outsider-rerun-receipt.json` 与 `docs/OUTSIDER-RERUN.md` 时显式 `newline="\n"`。此前在 Windows 上这两个文件按平台默认写成 CRLF，而仓库以 `* text=auto eol=lf` 归一化，于是同一棵树在两台机器上算出的摘要不同（实测 2,517 vs 2,521 文件、两套 tree 摘要）。改成 LF 之后，这类文件不再随构建主机漂移。
- **别人拿自己的包来测这条入口已入仓**：`tools/bring_your_own.py` + `interop/CONSUMERS.json` + `interop/README.md` + `tests/test_bring_your_own.py`。判据不看退出码：`accept` 只要有一条检查报 FAIL 就算失败，`reject` 只要拒了却没点出你写的那条检查也算失败；setup 问题退 3 且**不写回执**；回执里的 `run_by` 原样记录，没签名、或者只给了空白，都留 null（`--run-by ""` 不会被当成一个空名字的署名）。实测：对随包 58 例 **58/58**（`--from-kit` 与 `--pyz <zip>:uibc_core.pyz` 两种取法都跑过），对项目外三个包 **3/3**。`CONSUMERS.json` 把「产什么、吃什么、还吃不下什么」写成机器可读：其中 SCITT COSE 向量明确记为 `not-consumed`（直喂 0/3，经外部 rail 27 条 0 通过）。
- **逐条报告输出（互操作那条缺口的输出侧）**：`verify` 新增 `--report <jsonl>` 与 `--vector-id`，并新增 `verify-dir` 子命令，一个包一行：`vector / result / checks_failed / verifier_id / verifier_version / when_utc / exit`。`--report` 是追加而非重写，失败的包也照样留一行；空目录退 3 且不写文件（"什么都没判"不能读成"全过"）。对方 external rail 点名的 `external-output-absent` 就卡在这里——现在输出侧不再缺，缺的是 `scitt-cose-carriage-conformance` 的 reader。六条契约见 `tests/test_verify_report.py`。报告行的形状已发布为 JSON Schema（`interop/verify-report.schema.json`，draft 2020-12），配套 `tools/report_lint.py` 可离线校验任何生产者的 JSONL（不依赖第三方库）；契约测试在 `tests/test_report_schema.py`。补的第六条：**读不了的输入也必须留一行**——把单个 statement 文件当包喂进来，行里写 `result: ERROR` / `exit: 3` / 原因。"没有行" 与 "这个向量被悄悄丢掉" 在外部读来是同一件事，而对方 external rail 点名的 `external-output-absent` 正是这个。
- **派生件**：`conformance/oracle` 30 例按 0.5.8 重发（与 main 逐字节只差版本串，往返不一致 0 处）；`conformance/MANIFEST.sha256` 795 条。

## 0.5.6 — 2026-11-27 发布（格式 v2：未声明证据从「点名告警」升为「默认 FAIL」）

- **发布事实（发版后补写，放在最前面，因为读者先要的是字节和哈希）**：PyPI `uibc-core 0.5.6` 于 2026-11-27 01:46 UTC 上传 —— `uibc_core-0.5.6-py3-none-any.whl` 226,327 B / `sha256:34eda43c…5699`，`uibc_core-0.5.6.tar.gz` 3,940,189 B / `sha256:2b31e7af…0b80`。一致性语料归档 `conformance/uibc-conformance-0.5.6.zip` 388,388 B / `sha256:31bbeff40e67…9d14`，pin 见 `anchors/pins/uibc-conformance-0.5.6.sha256`；同一棵树上重跑 `tools/build_conformance_bundle.py 0.5.6` 得到同字节（该工具有 `identical:` 分支）。
- **语料没有跟着重封（这是决定，不是漏做）**：`conformance/cases` 仍是 0.5.5 时期封的那批，`min_verifier_version` 留在 `0.5.0`。原因是被 `Trusted verify (base-owned oracle)` 打出来的：用 0.5.6 重封 58 例会把每例门槛抬到 0.5.6，而那条 job 用**基线树**（本次 PR 的基线是 0.5.5）判 PR 的语料，读到高于自己的门槛就判 INCONCLUSIVE —— 6 个 accept 例当场全变 INCONCLUSIVE，job 记 MISMATCH。所以语料与验证器分两轮：这一轮升验证器、语料保持旧封；下一轮再重封，并事先接受"基线判不了"这个已知结果。`conformance/oracle` 的 30 例与本轮一致（`tools/oracle_check.py` → `ORACLE: PASS`）。
- **两件 PyPI 产物都没有 provenance**：本轮仍走 long-lived token（`twine` + `__token__`），不是 trusted publishing；`python tools/check_pypi_provenance.py --pkg uibc-core --version 0.5.6` 报 `2 of 2 file(s) lack provenance`。0.5.0–0.5.5 同缺陷，未修。
- **Zenodo 没有为 0.5.6 存缴**：`CITATION.cff` 因此仍钉 `0.5.5`（tests/test_archive_scope.py 把这条钉死）。拿 0.5.5 的 DOI 去引 0.5.6 的字节是错的，README 也这样写。

- **release 页那句话是假的，本轮改掉（2026-11-27 复核时发现）**：README 与 `docs/AUDIT-KIT.md` 曾写 "release page carries the same bytes, attached on 2026-11-27"。实测 `GET /repos/zhaoxinghua09-cell/uibc-core/releases/tags/v0.5.6` → **404**：`v0.5.6` tag 被 `release-tags-immutable` 规则集冻住（tag 不可删、不可复用，第二个 release 报 `tag_name was used by an immutable release`，已上传的副本停在草稿里）。这一轮把两处改成"release 页不承载该归档、只从树内 raw URL 取"，`tools/check_outsider_entry.py` 改成"要么点名活资产、要么明写 release 页不承载"，并堵住"文档打印 404 链接"这一类；新增两条回归（`tests/test_outsider_entry.py`）。顺带修掉 `docs/AUDIT-KIT.md` 里 0.4.1 段把 36 例写成 `58/58` 的旧笔误。
- **外部 AI 逐例复核的另一条发现（P1，未修）**：SiliconFlow `deepseek-ai/DeepSeek-V3` 独立跑完 58 例，54 例与期望一致；4 个 accept 例（02/03/04/05）被判拒，理由是它把"`evidence/` 下所有文件必须在 manifest 里声明"当硬规则，而本格式允许追加树/追加证据。共识率 93.1%，但这条说明**规范文字不足以让独立判读者推出"允许扩展"**，属下一轮要补的判定文本。

- **上一轮留下的那句话，这一轮做掉**：0.5.5 把沉默改成点名（`warnings` + stderr 一行），但默认仍判 PASS。当时写明的理由是"这是格式版本问题，不是补丁"。现在按版本做：`uibc submit` 在 `manifest.json` 写 `format_version: 2`，验证器读到 2 即对 `evidence/` 下索引未声明的文件判 **S1 FAIL**，不必加 `--strict`。
- **为什么不追溯收紧 v1 包**：一个 2026-11 之前封的包，封的时候规则是宽松的。事后把它判死，等于用今天的法判昨天的手续。v1 包（manifest 无该字段或为 1）行为完全不变：S1 PASS + `warnings` 点名它放过的文件，措辞里写明"本包为 format v1"。
- **未知版本不按 v1 判**：`format_version: 3` 这类本验证器没实现的值，S1 判 `INCONCLUSIVE`，detail 点名版本号与"已知 1、2"。理由与 `min_verifier_version` 门槛同构——拿旧规则判新格式，会在自己没读过的字段上报 PASS。
- **改动面**：`uibc_core/verify.py`（读 `format_version`、`evidence_complete = strict or fmt == 2`、S1 三态、报文新增顶层 `format_version`）；`uibc_core/cli.py`（`submit` 写 `format_version: 2`）；`__init__.py` 版本 0.5.5 → **0.5.6**；`docs/STRICT-MODE.md` 增 v2 一节与迁移说明。
- **测试**：`tests/test_strict_mode.py` 8 → **15** 项，新增 7 条（v2 不传 flag 即 FAIL、v2 干净包 S1 PASS、v2 仍豁免格式结构件、v1 保持 note+warning、v3 判 INCONCLUSIVE、`.lock` 不算证据、点文件不能借 `.lock` 的豁免）。全量结果见文末实测行。
- **改这一版时被自己的新规则打了一拳（记在这里，因为它比改动本身重要）**：v2 一上来，本仓自己刚封的包**全部 FAIL**——`uibc_core/locking.py` 往 `evidence/.lock` 写锁文件，而 v2 把 `evidence/` 下每个未声明文件都判死。处理方式不是"把 v2 放宽"，是**按名字豁免 .lock**（`_EVIDENCE_NOT_EVIDENCE`），并另加一条负控：`evidence/.payload` 这类点文件**仍然 FAIL**。按"任何点文件都豁免"会直接开出藏证据的口子。
- **同一轮发现的第二个真缺陷（S13 覆盖率）**：`evidence/merkle.json` 删掉两个证明、size 与 root 仍描述整棵树时，**open 与 pinned 两档都 PASS**（corpus_erm E2 root-untouched）。原因：S13 只验证"递上来的证明"，从不问"每片叶子是否都有证明"——`size 5 / root X / 3 个 proof` 被读成一棵完整的树。已改为**必须覆盖每个索引文件**，缺一条即 FAIL。这条属判决口径变化，写在版本号里（0.5.6）。
- **ERM 三族并进自测（D2）**：新增 `tools/corpus_erm.py` + `benchmarks/corpus/mutation-corpus-erm.json`（15 例）+ `tests/test_corpus_erm.py`（4 条）。族：`seal-encoding`（base64 等价写法，S6 拦 6/6）、`merkle-double`（删两叶证明，S13 拦 3/3）、`trunc-recompute`（截断并重算两个 head，S8 拦 3/3）、`evidence-dotfile`（点文件负控，S1 拦 3/3）。**不并进 500 例**：500 例的条数与族名被十余处断言钉住，重编号会让"同一批用例"失去可比性。
- **一条预测被自己的语料推翻**：我原本把 `trunc-recompute` 预期为"存活"（包内没有东西能证明曾经更长），实测 **S8 三例全拦**。已按实测改写 docstring 与文档：自洽缩短拦得住，**回滚**（换成更旧的、自洽的包）才是只能靠外部钉 head 的那一类。
- **500 例：重生成，结论不变**。`BASE` 现在由 0.5.6 产出（带 `format_version: 2`），重跑 `tools/mutation_corpus.py`：open **60/500 = 12.0%**、pinned **20/500 = 4.0%**、head-pinned **0/60**，与上一版逐字相同；变化的只是每族 `caught_by` 更全（`evidence-add` 现在也记 S1）。`docs/MUTATION-CORPUS.md` 由工具重生成（新增 ERM 一节），`tools/build_corpus_doc.py` 里写死的 `D:\lgd-work\uibc-core-r19` 改为**相对路径**——那是作者机器上的路径，外人克隆后跑不通。
- **对 ERM 表的影响（诚实记账）**：本仓 `M06` 现在分两种情况——v2 包**必拦**，v1 包仍 PASS 但带点名告警。对外表格的"逃逸"格应改为"v1 包逃逸 / v2 包不逃逸"，而不是笼统写"已修"。

## 未发布 — 2026-11-27（PASS 不再沉默：放过的文件要点名，而不是只藏在 S1 的 detail 里）

- **起因（外部实测，不是自查）**：ERM（Escape-Rate Matrix）用与 proofbundle/proofline 同一套 12 族变异器打本仓，`M06 注入未声明文件`（往 `evidence/` 放一个 index 从未声明过的文件）在 open / `--pubkey` / `--expect-head` **三档都返回 PASS、退出码 0**。同一族对两家第三方验证器都是 FAIL。
- **为什么不直接改默认**：`tests/test_strict_mode.py` 开头那句理由是真的——格式自己就往 `evidence/` 放树、链、锚点、策略件，把所有未声明文件判死会让现存包全灭。这是**版本问题**，不是补丁问题，所以默认仍 PASS。
- **改的是"沉默"这一半**：`verify()` 的报文新增顶层 `warnings`。宽松模式下若 `evidence/` 下有 index 未声明的文件，`warnings` 里出现 `{code: "S1_UNCOMMITTED_EVIDENCE", detail: ...}` 并点名到文件；`--strict` 已经判 FAIL，故不再重复告警；干净包恒为空数组。CLI 把同样一句打到 **stderr**（`warning [S1_UNCOMMITTED_EVIDENCE]: …`），stdout 的 JSON 契约与退出码一个字节不动。
- **为什么放在顶层而不是只写 detail**：detail 是给人读的字符串，机器无法门控。现在调用方可以写 `if report["warnings"]: 升级为人工复核`，不必解析中文括号。这一条同时把"我们量别人、不量自己"的口子堵上——ERM 表里本仓那一行的逃逸项附了修复状态。
- **实测**：`tests/test_strict_mode.py` 8 passed（新增 4 条：宽松模式点名、严格模式不重复告警、干净包无告警、CLI 保留 `"strict": true`）；全量 `pytest tests` 2156 passed / 31 failed / 31 skipped——31 failed 为**先于本次改动即存在**的环境性失败（RFC3161 真令牌、发布者时间戳、thesis 表、JS 验证器），已用 `git stash` 在改动前后同一子集对比确认（5 failed / 21 passed 两次一致）。
- **留待版本化**：`M18 root extra file`（包根未声明文件）本来就判 FAIL，未受影响；把"未声明证据"从告警升为默认 FAIL 仍应走 format version bump。


- **为什么扩**：25 家是代表取样，评委最容易的攻击是"你挑了弱的"。这次按 org 分散补 15 家（`TBD54566975/ssi-sdk`、`TBD54566975/dwn-sdk-js`、`cheqd/cheqd-node`、`cheqd/sdk`、`kiltprotocol/kilt-node`、`iotaledger/identity.rs`、`digitalbazaar/jsonld-signatures`、`digitalbazaar/vc`、`transmute-industries/verifiable-data`、`alastria/alastria-identity`、`energywebfoundation/iam-client-lib`、`hyperledger/aries-framework-javascript`、`openwallet-foundation/acapy-plugins`、`blockchain-lab-um/masca`、`web3id/web3id`），同一组正则、同一 `score_one`、每家钉 commit。
- **结果**：40 家，最好仍 **3/10**（现在 11 家并列 3 分），本仓 **10/10**；分布 0 分 **27** 家、1 分 1 家、2 分 1 家、3 分 11 家。**扩样没有把结论变小，也没有把差距变小**。
- **门槛同步抬**：`MIN_REPOS` 25 → **40**、`tests/test_competitor_parity.py` 的仓数下限同步；样本只能变大，不能缩。
- **两处真缺陷被扩样打出来**：① 解包器遇到上游 tar 的**绝对符号链接**（`iotaledger/identity.rs` 的 `bindings/wasm/.license_template`）整包失败 → 改为按成员逐个解（只写常规文件，链接跳过）；② 引用实测把**一次 TLS 抖动记成死链**（17 条 status=0）→ 加三次退避重试。重测：**40 条引用 0 死、9 条 301 且 9/9 在新名下仍 200**。
## 未发布 — 2026-11-26（清单从收据里请出来：8 KB 的收据 + 一行一文件的账本）

- **问题（自己上一轮留下的）**：上一轮把逐文件 sha256 塞进了 `docs/outsider-rerun-receipt.json`，收据从 8 KB 涨到 305 KB。功能对，但两件事变糟：一是只有机器愿意打开它，人翻不动；二是一个文件动了，diff 里显示的是一整行 300 KB 的 JSON 变红，看不出是哪一条。
- **做法**：清单独立成 `docs/OUTSIDER-FILES.txt`，一行 `sha256  path`，按路径排序；收据里只留一个引用 `files_manifest: {path, sha256, entries}`。`--run` 两份一起写；`--check` 先验清单自身的 sha256 与条数（**清单被手改也会被抓**，`MANIFEST FILE: … was edited`），再逐文件比对点名 `DRIFT`。清单与收据、看板、生成页一起进摘要排除集（四件，测试里的断言跟着改）。
- **实测**：收据 **2 097 B**、清单 **283 879 B**（2456 条）；`OUTSIDER OK: receipt matches this disk (2456 files, 30887a3b83bd, content f5e6e4af6dd1), 4 steps passed`；`INVENTORY OK (2460 paths, all present)`；`BOARD OK`；`tests/test_outsider_rerun.py + test_outsider_board.py` 22 passed / 1 skipped。
- **边界**：拆开不改变任何一根轴（四件生成物照旧排在外面）；变化只在"人能读"和"git diff 认得出来"。断言 A37。

## 未发布 — 2026-11-26（收据能点名"是哪个文件动了"，不再只说"有字节动了"）

- **问题**：三根摘要只能回答"动不动"，回答不了"哪个"。上一轮把成员的来源钉死之后，剩下的失败信息仍然是一句 `CONTENT: receipt describes tree … but this tree hashes to …`——对一个外人来说，这句话没有下一步；对我们自己也是：跑完整套 `pytest` 会重写 `tools/out/mutation_benchmark.json` 里的 `meta.generated_at_utc`，于是重封前后摘要一定变，可是报告里看不出是这个文件。
- **做法**：收据多一栏 `files_sha256`——每个成员一条 sha256（排除三件生成物）。`--check` 先按文件逐个比对，对不上的直接打 `DRIFT <path>: receipt <前 12 位> now <前 12 位>`（最多 8 条，多的报总数），再给结论。原来那句写死"可能是 mutation_benchmark.json"的提示换成"上面点名了"。
- **代价与边界**：收据从 8 KB 变成约 230 KB（2455 条）。它本来就在摘要排除集里，所以三根轴一个数都没动；换来的是一句话：**换一台机器、不联网、不装 git，也能说出是哪一个文件的哪一个字节变了**。
- **实测**：跑完整套 `pytest`（2162 条）之后 `--check` 现打 `DRIFT tools/out/mutation_benchmark.json: receipt … now …`；把该文件从提交里还原、再 `--run` 重封，`OUTSIDER OK: receipt matches this disk (2455 files, 86c05b15a2e8, content 904ddf75ae20), 4 steps passed`。
- **通道对齐（同一轮内自查发现）**：清单必须取自**收据声称的那一条通道**。克隆里 `git cat-file` 的 blob 是存储字节，检出按 `.gitattributes` 规整成 LF——若清单固定从磁盘取，CI 每次都会把 83 个文件误报成 `DRIFT`。所以 `run()` 用提交视图时清单也从 blob 生成，`check()` 按命中的视图取；换行差异（`DELIVERY MATCH`）与坏名（`NAMES-ONLY`）这两种已解释的情况下不再打印 `DRIFT`，免得用一份真清单去回答另一个问题。
- 断言 A36；`tests/test_outsider_rerun.py` 增 2 条（收据带每文件清单；改一个字节要点名到那个文件）。

## 未发布 — 2026-11-26（收据的"成员"不再取决于这台机器上恰好有什么）

- **起因（实测缺陷）**：同一棵树上先跑一遍测试、再 `--run`，收据写下了 **2819 个文件**；而陌生人从这里克隆或解包得到的是 **2453**。差的那 366 个是测试跑出来的草稿（`benchmark/corpus/cases/M01/evidence/.lock`、`files/action.log` 等），仓里从未提交。也就是说，收据把"作者机器上的残留"记成了"仓库的样子"——正是我们一直在找的那类问题：同一句话，两个人打开看到不同的数。
- **为什么不能靠 `.gitignore`**：第一版按 `.gitignore` 排除，把 `dist/` 也排掉了——那是仓里**故意 force-add** 的发布件，`.gitignore` 写着忽略、git 却照样跟踪。猜不出"忽略"与"已跟踪"的差别，就会在另一头错。
- **做法**：把成员**发布**出去。`docs/TRACKED-FILES.txt` 一行一个路径；`tracked_files()` 有 `.git` 时问 `git ls-files`、没有时读这份清单，不再"看见什么算什么"。写这份清单只有两条路：克隆里问 git，或一棵**新鲜归档**上显式 `--inventory-write --from-archive`（这是工具唯一无法自证、必须由调用者声明的一句）；跑过测试的树一律拒写。新增 `--inventory-check`：有 `.git` 时与 `git ls-files` 求对称差，差一条即 FAIL。
- **实测**：故意塞入 `benchmark/corpus/cases/M99/evidence/scratch.log` 后 `--check` 仍是 `OUTSIDER OK: receipt matches this disk (2455 files, fdec7f0c32e7, content …), 4 steps passed`；`INVENTORY OK (2458 paths, all present)`。
- **顺带修掉**：旧格式收据（只有 `tree_sha256`，无 `content/lf/delivery`）现在被按名字拒收，`VERDICT: STALE RECEIPT (4 field(s) missing)` 并附修法；看板 `--check` 同样给判决而不是 `KeyError`。
- **已知副作用（不改代码，写在这里）**：跑完整的 `pytest` 会重写 `tools/out/mutation_benchmark.json`，差在一个 `meta.generated_at_utc` 时钟戳。它在成员清单里（克隆者也有这份文件），所以重封之后摘要会动；`--check` 现在在纯 `CONTENT` 失败时直接点名这件事和修法（从提交里还原，或重新 `--run`）。
- 断言 A35；`tests/test_outsider_rerun.py` 增 3 条（草稿不动摘要、清单缺口点名、旧收据拒收），`tests/test_outsider_board.py` 增 1 条。

## 未发布 — 2026-11-26（真装真跑 + 301 落到新名 + D3 区间进正表）

- **真装真跑（`tools/parity_realrun.py`）**：把 `did-jwt`@`63663c1f` 和 `ethr-did-resolver`@`6e0bd477` 装到 `D:\realrun` 跑它们自己的套件。
  - `did-jwt`：16 文件 / **506 用例全过** / 4.22 s / exit 0。额外探针 `pnpm run canary` 退出 1，原因是 `canary/unpack.mjs` 用 `new URL(import.meta.url).pathname`，在 Windows 上把路径算成 `D:\D:\realrun\did-jwt`——是脚本的 POSIX-only 缺陷，不是它的三层一致性不存在。
  - `ethr-did-resolver`：19 文件 / 182 用例，**178 过 / 1 红 / 3 跳过** / 19.51 s / exit 1。红的那条是 `resolves on mainnet with versionId`，与实时主网状态深比较不一致，网络/链状态相关。原样 `pnpm -r test` 在 Windows 上直接失败（脚本写成 `HARDHAT_CONFIG=... vitest run`），设环境变量后才是上面这份结果。
  - **纪律**：实跑记录 `docs/competitor-realrun.json` 里 `affects_score` 全为 false，`score_impact.changed_scores=0`；`--check` 有一个用例专门拒绝"声称改分"的记录。绿不等于本表的任何一维——它量的是"有没有可复算的变异证据"。
- **301 必须落到新名（`tools/refs_check.py`）**：被 301 的引用不再只记一条 WARN。现在会解析 `Location`、用**同一个 sha** 去新仓再打一次：6 条全部 200（`hyperledger-aries/…`、`hyperledger-indy/…`、`openwallet-foundation/acapy`、`w3c-ccg/did-key-spec`、`decentralized-identity/sidetree`）。新名下的 sha 打不到 404 时 `--check` 红——"改名"只有在同一内容还能打开时才是无害的。
- **D3 区间进正表**：`COMPETITOR-GATE-PARITY.md` 的结论行现在同时写两端（"严规则后最好的一家仍是 3/10，本仓库 10/10"），数字从 `docs/parity-d3-bracket.json` 读，不手写；区间记录里补了 `ours_broad/ours_strict`（由 `score_ours()` 现算，不是写死 10），并加了"本仓行必须与快照一致"的失败条件。
- 测试：`tests/test_parity_realrun.py` 五条（固定 commit 一致、计数与退出码自洽、不许改分、页面必须自述、`--check` 拒绝改分记录）；`tests/test_refs_check.py` 加两条（301 必须在新名下活着、落到 404 必须红）。外人重跑收据的测试清单已并入 `test_parity_realrun.py`。

## 未发布 — 2026-11-26（隐私验证与选择性披露：四个模块进主树，十七项检验进台子）

- **问题**：包里有"已签、已封"，但"这个人该不该看到这一条"没有机制——撤回只能换新包，披露只能整包给出，既不能只给一个字段，也无法让第三方判两个日志是不是同一个历史。
- **做法**：主树新增四个模块。`uibc_core/tlog.py` 是 RFC 6962 一致性证明与离线校验；`uibc_core/status_list.py` 是 131072 位状态表（`MY_INDEX=7`、见证 `k=5/n=3`、`HISTORY=4`）与状态 token；`uibc_core/witness.py` 给 `cosign` / `verify_cosignature`（封条公钥只出验签不出签）；`uibc_core/witness_registry.py` 的 `load_policy` / `verify_quorum` 返回 `(ok, detail)`。七档原型 0.1→0.7 留在 `phase28` 工作区，主树只收模块与文档。
- **台子**：`uibc-bench` 的 `harness/s11_privacy_disclosure.py` 新增 P1–P17（含 P17 双运营方跨进程共签），基线由 157 增至 158，跑出 **15 PASS / 2 REFERENCE / 0 FAIL**。两个 REFERENCE 是"需外部条件"，不计作通过。
- **双运营方 PoC**：`poc/dual_operator_witness.py` 把见证方拆成两个独立子进程、独立密钥目录、独立工作目录，2-of-3 策略下第三家只列入不出签；六类伪造（缺 quorum、重复见证、签名改一字节、陌生密钥、错 checkpoint、封条公钥冒充）全部拒绝。**边界写进产物**：两个运营方同机模拟，不是第三方。
- **文档守卫顺手修红**：`docs/CHECKS-REFERENCE.md` 用 `tools/build_checks_reference.py` 的 `render(build())` 重生成（96 行变动），`paper/paper.md` 的 43 modules 改 47；此前两条守卫在 CI 上红，根因是数字手写、没跟着代码走。
- **没做到的写清楚**：外部独立评审尚未闭合（三条免费通道全堵：OpenRouter `Request path cannot be relayed`、DashScope `AllocationQuota.FreeTierOnly`、硅基流动保险库里没有该 key），现经 `ai-seats-bridge` 投递 Muse 席待回执；真实第三方见证与状态运营方未启用。
- **测试**：`tests/test_checks_reference.py`、`tests/test_doc_facts.py` 守住上面两条文档断言（无新增断言）；合入时 CI 为 21 success / 1 skipped / 0 failure。

## 未发布 — 2026-11-26（把"超越在哪"搬上看板：同一把尺子，25 个仓，我们 10/10，最好竞品 3/10）

- **问题**：`parity` 那一步的尾行已经写着 `25 repositories … best competitor 3/10, this repository 10/10`，但那一行只活在收据的 `tail` 里。读者要回答"凭什么说超越"，还得去开 `docs/competitor-parity.json`。
- **做法**：看板从 `docs/competitor-parity.json` 现读五个维度（D1–D5，各 0–2 分）算总分，页面多一张表：被钉住的仓库数、维度数、最好竞品及其分数、本仓分数、零分仓库数；`--check` 要求页面上的 parity 数字与那份 JSON 现在算出来的完全一致。
- **页面自检加两条**：本仓必须在自己这把尺子上拿满分；任何竞品不得高于本仓——这两条任一被改坏，打开页面就 `SELF-CHECK FAIL`。
- **实测**：`repos 25 / dimensions 5 / best sphereon-opensource/ssi-sdk 3 / ours 10 / zero 15`；`BOARD OK`；断言 A34 增补。

## 未发布 — 2026-11-26（外人打开一屏就够，而且这一屏会自己算一遍）

- **问题**：十道门都在仓库里，但一个陌生人拿到仓之后，第一眼看到的是 README 和一堆 Markdown。数字散在收据、页面、测试里，他无法在一屏里看到"我拿到的是什么、能用什么核"。
- **做法**：`tools/render_outsider_board.py` 生成 `docs/OUTSIDER-BOARD.html`——单文件、零外链、离线可开；把收据的三个摘要、文件数、投递方式、四个步骤和十道门列成一屏，并把快照内嵌在 `<script id="snap">` 里，页面打开时用自己的 JS 重算一遍结论（三个摘要必须 64 位小写十六进制、文件数必须为正、每步 ok、门数 10），不满足就打 `SELF-CHECK FAIL`。
- **防抄错**：门名不是手写的，从 `stranger_own_check.py` 的 `CHECKS` 读出来生成，少一道门就会在 `--check` 里对不上。
- **防外链**：`--check` 会扫页面里所有 `http(s)://`，有一个就红。
- **自指问题**：页面内嵌摘要，所以它和收据、`OUTSIDER-RERUN.md` 一起列入摘要排除集（生产者与检查者用同一集合）。
- **强制**：CI 在十门之后加一步 `python tools/render_outsider_board.py --check`。断言 A34。

## 未发布 — 2026-11-26（收据比的是 HEAD，不是工作区）

- **第二次红，原因不同**：加上折行轴后 CI 仍红。在 Linux 干净克隆上重跑十门是 `10 passed`，说明不是提交的问题——是**工作区**。同一条 job 里排在审计之前的步骤会往树里丢文件（重建的页面、临时产物），工作区因此不再是那个提交。拿工作区当基准，就得接受"别人刚跑过的树"与"这个提交"不是一回事。
- **做法**：`commit_blobs()` 用 `git ls-tree -r` + `git cat-file --batch` 直接读 HEAD 的 blob，`digests_from_blobs()` 在内存里算三根轴；`all_digests()` 同时给两个视图（`commit`、`disk`），`--check` 依次比对，命中哪个就说哪个。`--run` 有 `.git` 时记 `delivery: commit`（与 `git archive` 的字节一致，因此克隆与解包终于对同一个数）。
- **效果**：审计不再被同一 job 里别人的副作用弄红；同时保留了折行轴，解包的人仍可用 `DELIVERY MATCH` 判读。
- **代价写清楚**：`commit` 视图要求 `.git` 与能跑通的 `git`；取不到时自动退回 `disk` 视图，收据里 `delivery` 记 `archive`/`worktree`，判定逻辑不变。

## 未发布 — 2026-11-26（同一个提交、两条通道，两套字节：收据现在说得出来是哪一套）

- **问题**：把 `outsider_rerun.py --check` 收进十门审计后，CI 红了，而红得很委屈——文件集 2437 个两边完全一样，`windows-clone-bytes` 步骤也报 `diverged: 0`。真相是**投递方式**：本仓有 83 个 blob 按 CRLF 存，`.gitattributes` 写的却是 `text=auto eol=lf`；`git archive`（codeload 包）发的是存储的 blob，Linux 检出按属性把行尾折成 LF。所以同一个提交，克隆的人和解包的人手里本来就是两套字节。
- **做法**：`outsider_rerun.py` 加第三根轴 `content_lf_sha256`（每个文件先 CRLF→LF 再哈希），收据多记 `content_lf_sha256` 与 `delivery`（`worktree` / `archive`）。`--check` 四态：字节全同 → OK；仅名字坏 → `NAMES-ONLY` exit 2；**仅换行差 → `VERDICT: DELIVERY MATCH` exit 0**；真有字节动 → `CONTENT` exit 1。
- **实测**：本仓 archive 树 `tree 07d6b0c5ca52 / content 94c43f5e3575 / lf f29a…`；把整棵树 98 个文件折成 LF 后 `--check` 打 `DELIVERY MATCH` 而不是红。
- **不修的代价写清楚**：没有去改那 83 个 blob 的存储形态——那会动全仓摘要、既有快照与随仓语料的哈希；这根轴只负责让收据可判定，不负责抹平通道差异。断言 A32。
- **测试**：`tests/test_outsider_rerun.py` 11 条（新增：折行只动内容摘要、单文件折行被判 DELIVERY MATCH 且严摘要仍不符）。

## 未发布 — 2026-11-26（敏感性检验：把 D1 规则放松，"最好 3/10"会不会翻）

- **为什么要做**：D1 的判据是"一行里同时出现断言和拒绝词"。这门规则是我们自己写的，所以"最好竞品只有 3/10"也可能是我们拼写方式的产物——这正是这类对照表最容易自欺的地方。
- **做法**：`tools/parity_sensitivity.py` 用同一批固定 commit 的 tarball，把规则放宽成"断言行前后 ±2 行内出现拒绝词"，只加分不减分，逐家重算并写 `docs/parity-sensitivity.json` + `docs/PARITY-SENSITIVITY.md`。
- **结果**：25 家里只有 1 家（`decentralized-identity/universal-resolver`）由 0→1，**最好仍是 3/10**，本仓 10/10。多个仓的断言行数翻倍（`did-jwt` 51→117、`ssi-sdk` 123→148），但都早已在 1 分之上，不改变排序。
- **结论写死成判据**：`--check` 离线核对"放宽后最好分不得高于严格最好分"，一旦有竞品在宽松规则下拿到 4 分，直接输出 `withdraw the headline`——那时该撤的是主张，不是把规则改回去。
- **`tests/test_parity_sensitivity.py` 五条**：记录必须覆盖快照全部仓库、放宽不得抬高最好分、只有 D1 可移动、放宽必须真的对至少一家有影响（否则不算敏感性检验）、页面必须写出结论。
## 未发布 — 2026-11-26（看板：单文件、零外链、打开就自己算一遍，算错就红）
- **顺手修红**：`tools/tree_digest_second_impl.py` 把成员清单交给 Python 侧（`tree_digest(root, files)`），但 `outsider_rerun.py` 的两个摘要函数只收 `root`，`second-implementation` 这条 CI 因此在 main 上是红的（`takes 1 positional argument but 2 were given`）。给两个函数加可选 `files=None`（省略时行为不变），本地 `--check` 得 `TREE OK`：Python 与 Node 在 2437 个文件上 `tree_sha256` / `content_sha256` 双轴一致。


- **问题**：九门 S6 要的是"一屏看板、数字现读、单文件零外链、打开自检"。此前只有 PNG/SVG 和 Markdown 表——数字是生成那一刻刻进去的，读者无法分辨哪一行是被手改过的。
- **做法**：`render_html()` 生成 `docs/parity-board.html`：快照 JSON 内嵌在 `<script id="snap">` 里，页面用自己的 JS 现场重算行数、最好竞品、本仓五维之和、谎报上限与最好竞品的大小关系、每家 40 位 commit，把每一条 PASS/FAIL 打在页面上，最后一行给 `SELF-CHECK PASS` / `FAIL — 本页不可信`。
- **零外链是可测的**：全文不含 `http://` / `https://`，也没有任何 `src=`/`href=`（由测试断言），离线双击即可看。
- **无浏览器也能验收**：`tools/board_check.js` 用五行 DOM 桩把页面自己的脚本跑一遍，页面说 PASS 才返回 0，并核对渲染出的行数 = 快照家数 + 1（本仓行）。
- **两个真实 bug 是被这个验收抓出来的**（不是靠人眼）：① Python 模板里的转义被解释成真换行，写进 JS 单引号字符串，页面一打开就 `SyntaxError`；② 页面内嵌 JSON 里的 `<` 未转义会提前闭合块。
- **`tests/test_parity_board.py` 四条**：单文件零外链、内嵌数字与快照逐项一致、页面必须自述"打开自检"且占位符已替换、有 node 时真跑页面脚本并必须 PASS（无 node 则跳过，不是假绿）。
- **外人重跑的第四步顺手扩了**：pytest 列表加入 `test_parity_board.py` 与 `test_refs_check.py`，收据仍四步（不破坏 bench 对 steps=4 的断言），但外人现在连看板与引用一起验。
## 未发布 — 2026-11-26（每一分指到哪一行；D3 从"一个数"改成"一个区间"）

- **问题**：表里写"9 家断言拒绝、9 家有地址派生证据"，读者只能看到计数，看不到是哪一行；也就无法分辨那是真断言还是注释/字面量蹭到的词。
- **做法一（证据行）**：`tools/parity_evidence_lines.py` 把每个计分维度背后的**原始命中行**印出来（`path:line` + 原文，每维最多 3 条），落 `docs/COMPETITOR-EVIDENCE-LINES.md` 与 `docs/competitor-evidence-lines.json`；`--check` 断言"凡是给分的维度，必须能指到至少一行"。
- **顺手抓到一处范围错**：D4 是"跨层同一个退出码"，它的证据在**源码**里（`process.exit(1)`），不在测试文件里。第一版工具只在测试文件里找，`--check` 立刻红出 7 家——这正是"证据在哪儿"必须写死的地方。
- **做法二（D3 区间）**：读证据行时看到 D3 的宽规则把 `publicKeyBase58: '...'` 这种字面量也算成"地址派生"。收紧成只认 `deriveAddress|addressFrom|publicKeyToAddress|toChecksumAddress` 后，**25 家里 9 家掉 1 分**（js-did、veramo、ethr-did-resolver、docknetwork、acapy、aries-framework-go、indy-sdk、indy-vdr、ssi-sdk）。
- **但不许只给收紧后的数**：紧规则同样会冤枉"绑定了地址但没写 derive"的仓。所以 D3 改成**区间**：`docs/D3-BRACKET.md` 同时给宽/严两端的家数与最好分，`tools/parity_d3_bracket.py --check` 只校验"严规则不得高于宽规则"。
- **结论口径因此收紧**：对外只能说"宽规则下最好 3/10、严规则下最好 3/10"——本轮实测两端都是 3，中游 9 家从 3 掉到 2。
- **`tests/test_parity_audit.py` 七条**：每分必须有行、D4 的引用不得来自测试文件、证据条数有上限且可追溯、页面必须列出所有给分的仓、严规则不得高于宽规则、变更清单精确、页面必须自述"区间"。
## 未发布 — 2026-11-26（敏感性检验：把 D1 规则放松，"最好 3/10"会不会翻）

- **为什么要做**：D1 的判据是"一行里同时出现断言和拒绝词"。这门规则是我们自己写的，所以"最好竞品只有 3/10"也可能是我们拼写方式的产物——这正是这类对照表最容易自欺的地方。
- **做法**：`tools/parity_sensitivity.py` 用同一批固定 commit 的 tarball，把规则放宽成"断言行前后 ±2 行内出现拒绝词"，只加分不减分，逐家重算并写 `docs/parity-sensitivity.json` + `docs/PARITY-SENSITIVITY.md`。
- **结果**：25 家里只有 1 家（`decentralized-identity/universal-resolver`）由 0→1，**最好仍是 3/10**，本仓 10/10。多个仓的断言行数翻倍（`did-jwt` 51→117、`ssi-sdk` 123→148），但都早已在 1 分之上，不改变排序。
- **结论写死成判据**：`--check` 离线核对"放宽后最好分不得高于严格最好分"，一旦有竞品在宽松规则下拿到 4 分，直接输出 `withdraw the headline`——那时该撤的是主张，不是把规则改回去。
- **`tests/test_parity_sensitivity.py` 五条**：记录必须覆盖快照全部仓库、放宽不得抬高最好分、只有 D1 可移动、放宽必须真的对至少一家有影响（否则不算敏感性检验）、页面必须写出结论。
## 未发布 — 2026-11-26（看板：单文件、零外链、打开就自己算一遍，算错就红）
- **顺手修红**：`tools/tree_digest_second_impl.py` 把成员清单交给 Python 侧（`tree_digest(root, files)`），但 `outsider_rerun.py` 的两个摘要函数只收 `root`，`second-implementation` 这条 CI 因此在 main 上是红的（`takes 1 positional argument but 2 were given`）。给两个函数加可选 `files=None`（省略时行为不变），本地 `--check` 得 `TREE OK`：Python 与 Node 在 2437 个文件上 `tree_sha256` / `content_sha256` 双轴一致。


- **问题**：九门 S6 要的是"一屏看板、数字现读、单文件零外链、打开自检"。此前只有 PNG/SVG 和 Markdown 表——数字是生成那一刻刻进去的，读者无法分辨哪一行是被手改过的。
- **做法**：`render_html()` 生成 `docs/parity-board.html`：快照 JSON 内嵌在 `<script id="snap">` 里，页面用自己的 JS 现场重算行数、最好竞品、本仓五维之和、谎报上限与最好竞品的大小关系、每家 40 位 commit，把每一条 PASS/FAIL 打在页面上，最后一行给 `SELF-CHECK PASS` / `FAIL — 本页不可信`。
- **零外链是可测的**：全文不含 `http://` / `https://`，也没有任何 `src=`/`href=`（由测试断言），离线双击即可看。
- **无浏览器也能验收**：`tools/board_check.js` 用五行 DOM 桩把页面自己的脚本跑一遍，页面说 PASS 才返回 0，并核对渲染出的行数 = 快照家数 + 1（本仓行）。
- **两个真实 bug 是被这个验收抓出来的**（不是靠人眼）：① Python 模板里的转义被解释成真换行，写进 JS 单引号字符串，页面一打开就 `SyntaxError`；② 页面内嵌 JSON 里的 `<` 未转义会提前闭合块。
- **`tests/test_parity_board.py` 四条**：单文件零外链、内嵌数字与快照逐项一致、页面必须自述"打开自检"且占位符已替换、有 node 时真跑页面脚本并必须 PASS（无 node 则跳过，不是假绿）。
- **外人重跑的第四步顺手扩了**：pytest 列表加入 `test_parity_board.py` 与 `test_refs_check.py`，收据仍四步（不破坏 bench 对 steps=4 的断言），但外人现在连看板与引用一起验。
## 未发布 — 2026-11-26（收据的两个数有了第二种算法：Node 标准库，同一份名单）

- **问题**：上一版给收据加了两根轴（`tree_sha256` / `content_sha256`），但两个数只有一种程序算得出来。一个只有一种程序能算的数，是那个程序的意见。
- **做法**：`tools/verify-js/tree-digest.mjs` 用 Node 标准库把两个数重算一遍——不 import `uibc_core`、不跑 Python、不装 npm 包；`tools/tree_digest_second_impl.py` 把 Python 侧的**文件清单**（NUL 分隔）递过去，两边算的必须是同一批文件，所以它们不可能靠“对同一批别的文件得出同一个数”而通过。
- **三个可能被怀疑的口径**：排序（Node 用 UTF-8 字节序，不是 JS 默认的 UTF-16 码元序，后者会把星形字符排错）、拼接（两边都是 `\n` 连接 + UTF-8 字节）、两个轴的含义（改名只动严摘要、翻字节两个都动）。
- **强制**：CI `second-implementation` job 多一步 `python tools/tree_digest_second_impl.py --check`，两个实现任何一处单边改动都红。
- **`tests/test_tree_digest_second_impl.py` 四条**：本树一致、名单递过去（子集就得出子集）、改名只动严摘要、翻一个字节两个都动。详见 `docs/TREE-DIGEST-SECOND-IMPL.md`，断言 A31。

## 未发布 — 2026-11-26（引用逐条实测：25 条 0 死，6 条被上游改名后 301）

- **问题**：表里每条引用都写成 `github.com/<repo>/tree/<sha>`，但"看起来能点"和"现在真能打开"是两件事。九门 S5 一直卡在"缺逐条 HTTP 三态"。
- **做法**：新增 `tools/refs_check.py`，引用集合**从快照派生**（不手写清单），逐条 GET 并**禁止自动跟随重定向**（`_NoRedirect`），因此 200 / 301 / 404 / 超时四态都看得见；结果落 `docs/refs-report.json` 与 `docs/REFS-DIRECT.md`。
- **实测（25 条竞品引用）**：200 **19** 条、301 **6** 条、**0** 条死。6 条不是死链而是**上游改名**，301 打到新仓：`decentralized-identity/sidetree-core`→`…/sidetree`、`hyperledger/aries-cloudagent-python`→`openwallet-foundation/acapy`、`hyperledger/aries-framework-go`→`hyperledger-aries/…`、`hyperledger/indy-sdk`、`hyperledger/indy-vdr`→`hyperledger-indy/…`、`w3c-ccg/did-method-key`→`…/did-key-spec`。
- **口径**：301 记 `moved` 并在文档里点名去向，不记死；404/超时记死并让 `--check` 失败并点名仓库。本仓行在 tarball 里没有 `.git`（commit 只能是 `unknown`），**宁可不出现在引用表里也不写 `/tree/unknown`**，可用 `UIBC_COMMIT` 注入真实 sha 后再补。
- **`tests/test_refs_check.py` 六条**：引用从快照派生且 URL 形状一致、绝不出现 `unknown`、报告集合与快照一一对应、404 必红并点名、301 记 moved 不记死、页面必须是生成页。
- 生成文档"引用"一节改为指向 `docs/REFS-DIRECT.md`，并写明"不是看起来能点就算"。
## 未发布 — 2026-11-26（本仓那一行不再手写：10/10 由证据算出来）

- **问题**：整张表都在读别人仓里的证据，唯独本仓那五个 2 是 `build_ours()` 里写死的常量。作者给自己打分，这是这类对照表最致命的一处。
- **做法**：`score_ours()` 改成从实跑结果推：三个探针是否在仓里、`mutation_gate.py --json` 的每层是否全过、文档层有没有 `25/25` 覆盖数与空静默集、二进制层有没有 `total=` 覆盖数、门是否一层一码、自证测试里是否有 ≥2 条"要求门失败"的用例。
- **可被证伪**：删一个探针 → 对应维度掉到 0；拿走门 → 四个维度同时掉（因为三层覆盖率是门读出来的）；手改快照里的 `ours.dims` → `--check` 报"not what its artefacts produce"并点名。
- **`tests/test_ours_score.py` 五条**：行等于现算、删探针掉分、删门掉 D4/三层维度、手写行被抓、文档要写明这一行是算出来的。
- 生成文档新增一句："本仓库那一行不是手写"，指向 `score_ours()` 与四条反证。
## 未发布 — 2026-11-26（校准门槛从 10 降到 5：阈值要能过"诚实的小仓"这一关）

- 上一版把 `ASSERT_FLOOR` 定在 10，实测把两家**真有拒绝断言**的仓判成 0（`ethr-did-resolver` 6 行、`indy-vdr` 9 行）。阈值不是为了好看，是为了"堆词的 0 分、诚实的给分"，所以降到 **5**。
- 重算后（25 家）：D1 **10** 家、D3 **10** 家、D4 **9** 家、D2 0 家、D5 0 家；最好仍 **3/10**（八家并列），本仓 **10/10**。
- 校准不变：空仓 0、堆词仓 0、诚实仓 1；上限 0/10 < 最好竞品 3/10，`--check` 每次重算并比对。
## 未发布 — 2026-11-26（给度量本身做校准：堆词能骗到几分，量出来是 0）

- **问题**：竞品表数的是关键词，一个仓只要把词写进注释、什么都不测，也能拿分。此前的说法是"关键词检索有漏报"，那是辩解，不是数据。
- **做法**：`calibrate()` 现造三棵合成仓库并按同一 `score_one` 打分——空仓必须 0；**注释里堆满关键词、测试里零断言**的"堆词仓"就是谎报上限；真有 12 条拒绝断言的仓必须拿到 D1。
- **量出的上限**：堆词仓 **0/10**（不是 3、不是 4），因为四个计分维度现在都要求仓内**真断言行 ≥ `ASSERT_FLOOR`=10**（`ASSERT_LINE_RE`）。D1 另加"拒绝类词 ≥10"一条。
- **上限写进快照、每次 `--check` 重算**：`calibration` 块与现算不一致就红；上限 ≥ 最好竞品（3/10）也红——那意味着表已经不能区分人和堆词，主张必须主动缩。
- **重算后的分布（25 家）**：D1 8 家、D2 0 家、D3 8 家、D4 7 家、D5 0 家；最好仍 3/10，本仓 10/10。比上一口径更严，所以有 5 家从 13 掉到 8（它们只有词、断言密度不够）。
- **`tests/test_parity_calibration.py` 六条**：快照校准与现算一致、空仓 0、堆词 0、诚实仓拿分、公开上限必须低于最好竞品、篡改上限被 `--check` 抓。



- **第三批 8 家入库**：`WeBankBlockchain/WeIdentity`、`hyperledger/aries-framework-go`、`hyperledger/aries-cloudagent-python`、`decentralized-identity/did-jwt`、`docknetwork/sdk`、`ceramicnetwork/js-did`、`ontio/ontology-did`、`hyperledger/indy-sdk`。与前两批同一组正则、同一 `score_one`，HEAD 由 `/commits` 取定后记 sha + tarball sha256。
- **25 家的结论**：逐位变异 0 家、门自证 0 家、跨层单一退出码 10 家、文档层拒绝断言 13 家；最好仍是 **3/10**（现在有 8 家并列），本仓库 **10/10**。
- **`MIN_REPOS` 抬到 25**，删任何一家都会失败；`tests/test_competitor_parity.py` 同步 ≥25。
- **新增两条反漂移测试**：文档里的家数必须等于快照家数、且每一行都在表里（防止"表长了、文没动"）；取样必须跨 ≥10 个组织并包含中国国内栈（`WeBankBlockchain`/`caict-4iot-dev`/`ontio`），防止样本变成一个厂商的自拍。
- 推送脚本 `_gh_push_new.py` 新增 `UIBC_PARENT`（固定父提交）与 `UIBC_TREE_ROOT`（本地树文件数与父树不符时**拒绝推送**）——上一轮收据对不上树就是这一类错，现在由脚本先拦。

## 未发布 — 2026-11-26（竞品对照扩到 17 家：结论的分母不再是 9）

- **第二批 8 家入库**：`decentralized-identity/veramo`、`spruceid/ssi`、`spruceid/didkit`、`digitalbazaar/did-io`、`uport-project/ethr-did`、`hyperledger/indy-vdr`、`w3c-ccg/did-test-suite`、`sphereon-opensource/ssi-sdk`，全部按固定 commit 取 tarball、记 sha256，与第一批用同一组正则与同一套打分。
- **结论随分母收紧**：17 家里，**逐位变异 0 家**、**门自证 0 家**；跨层单一退出码 5 家（记 1 的依据是仓内有 CLI 失败码，不是把多层证据收进一个码）；文档层拒绝断言 6 家。最好的一家仍是 **3/10**，本仓库 **10/10**。
- **覆盖只许变大不许变小**：`check()` 加 `MIN_REPOS = 15`，快照被删回 9 家会直接失败并说明"覆盖缩水"；测试同步断言 ≥15。想删一家，必须在文档里说清楚。
- **文档生成反过来算分母**：三条结论、D5 的口径、量不到的清单里的家数都从快照现算（`render_doc`），不再手写"九家/八家"，避免改表不改文。
- 复跑：`--check` 离线重算 17 家分数与表格一致性；`--refresh` 按固定 sha 重新下载重算。

## 未发布 — 2026-11-25（外人重跑：换目录、换环境、不带凭据，还成不成立）

- **收据此前都是作者机器开的**，这是最弱的证人。`tools/outsider_rerun.py` 把证人做成机械的：整棵拷到临时目录（不含 `.git`、不含缓存）、用白名单变量的干净环境（不含任何 token）、在该目录下跑四个公开入口（`mutation_gate.py` / `competitor_gate_parity.py` / `demo_bid_binary.py` / 两个测试文件），逐步记退出码与输出末行，并把整棵树的 sha256 写进 `docs/outsider-rerun-receipt.json`。
- **摘要排除它自己产出的两个文件**（receipt 与本页），生成与校验用同一套排除规则——所以收据不能在不改树的情况下被悄悄刷新。
- `--check` 重算摘要并逐步判定：树被改一个字节、文件数变一个、某步没带自己的标记，都会失败并点名。
- `tests/test_outsider_rerun.py` 五条：摘要稳定且排除自身产物、干净环境里没有凭据、收据与当前树一致、**在副本里多写一行注释摘要就对不上**、副本里没有 `.git`（无法借助作者的历史）。
- 实测：4 步全过（gate 0.4s / parity 0.6s / demo 0.3s / tests 2.7s），树 `43f754c8137c`，2232 个文件。

## 未发布 — 2026-11-25（竞品对照：把"我们更强"换成外人可复算的一张表）

- **一个主张需要一个测量**：`tools/competitor_gate_parity.py` 审计九个 DID 解析/驱动仓库（官方 `did:bid` 解析与注册驱动、DIF universal-resolver、did-resolver、sidetree-core、ION、sidetree.js、did-method-key、ethr-did-resolver），全部按**固定 commit** 取 tarball，记录 tarball 的 sha256 与字节数。
- **五个维度机械打分**（0 无证据 / 1 点状证据 / 2 系统性探针 + 可失败的门）：文档形状拒绝、位级报文变异、地址绑定重算、跨层单一退出码、门自证。分数由原始关键词计数重算（`score_one`），不靠人眼。
- **结果**：最好的一家 **3/10**（ethr-did-resolver：有拒绝断言、地址派生测试、CLI 失败码），本仓库 **10/10**；九个仓库里 **0 家**有位级变异探针、**0 家**有跨层门、**0 家**有门自证。原因写在文档里：八家里没有二进制报文层可变异——RFC-011 在本轮之前没有公开实现。
- **三种模式**：`--check` 离线校验（快照 schema、sha/摘要、分数是否由计数推出、表格与快照是否一致、本仓库门是否仍覆盖三层），`--refresh` 按固定 sha 重新下载重算，`--render` 从快照重生成表格与矩阵。`--check` 退出 0 才印 `PARITY OK`。
- **不越界的说法**：文档写明"计数为 0 只说明源码文本里检索不到，不说明团队没做过"，并列出本表量不到的三类（关键词漏报、私有仓、质量差异）。对外只说一句：公开仓库里，三层变异证据收进一道可失败的门并随仓交付，目前只有本仓库。
- `tests/test_competitor_parity.py` 五条：干净树通过；每家都被 sha 与摘要钉住；**分数与自身计数矛盾时点名报错**；**表格与快照漂移时报错**；文档仍写 10/10 且五个维度都在。
- 矩阵图 `docs/COMPETITOR-GATE-PARITY.svg` 由快照生成（字节可复现），另可用 Pillow 出 PNG 供人眼验收。

## 未发布 — 2026-11-25（变异探针：把"改这一点，谁会发现"变成可复跑的账本）

- **同一套问法打三层**：一次只改一处，只看改完落在哪一类（refused / warned / silent / wrong-error）。`silent` 是唯一要盯的列——它是"协议禁止、实现吞掉"的形状。
- **文档形状 `tools/mutate_document_shapes.py`**：31 个变异体，25 个是 §4.2.1 禁止的形状，**25/25 被拒，silent=0**。删 `id`、`publicKey` 换成对象、`id` 无 `#`、`id` 重复、`controller` 非 BID、`publicKeyHex` 非 hex、`authentication` 指向未定义键、`alsoKnownAs.type` 给 `true`（bool 是 int 子类）、`DIDSubResolver` 缺 `serviceEndpoint` 等逐条拒，报错都点名被改的字段。
- **探针抓到一个真缺口**：删掉 `created` 曾能解析成功。协议 §4.2.1 第 9、10 项原文是"**9.created**：必填字段"、"**10.updated**：必填字段"，原实现只校验格式不校验存在。已改为缺字段即 raise，报错带 `§4.2.1 9.created is 必填 (required)`，`tests/test_mutation_probes.py` 钉住两条。
- **一处合法沉默被下游兜住（实测而非假设）**：`publicKey.type` 写成 `RSA` 解析不报错（正文只说是 String，无枚举）；用 Ed25519 真签后把 type 改成 `RSA`，验签返回 `False`，理由"signature does not verify over the JCS form"。
- **地址绑定 `tools/probe_address_binding.py`**：256 次单比特翻键 → 地址全部改变、**0 次撞回原地址、0 次相互相撞**、每次改 30 字符里的 26–30 个；1710 次单字符替换 → **全部被拒**；截短/补长/中间删一位 → 全部不匹配。用 SDK 夹具而不是 RFC-003 正文印的例子，因为后者在本实现下不复现（两套变体见 `docs/ADDRESS-DERIVATION.md`）。
- 新增 `tests/test_mutation_probes.py` 9 条；`docs/MUTATION-PROBES.md` 记方法、数字、以及这套方法量不到的三处（签名块 ID、分片末片判据、真机样例）。
- **把三个探针收成一道门 `tools/mutation_gate.py`**：一条命令、14 项检查、一个退出码（`GATE OK` / `GATE FAIL`）。门只保留"让数字有意义"的性质——被禁形状全拒且 `silent` 为空、缺 `created`/`updated` 的报错必须带 §4.2.1 项目号、未知字段必须被接受、改标类型必须由验签挡、每一位必被归类且盲位恰等于保留位、翻键必变且 0 相撞、单字符替换全拒。不联网、无额外依赖，单次不到两秒。
- **门要能失败才算门**：`tests/test_mutation_gate.py` 五条，其中两条注入假断言，要求账本报 `failed` 并且失败项点名——证明它不是一个只会打印 OK 的脚本。常规 `pytest` 即门。

- 二进制层沿用同一账本：196 字节 / 1568 位，refused 328 / changed 1226 / blind 14（`docs/BINARY-PROTOCOL.md` 三·十）。

## 未发布 — 2026-11-25（RFC-011 编解码器：把"只能读"补成"能反算"）

主题：一个只会解码的实现没有办法被反驳。这一轮把它做成编解码器，并先把"官方到底有没有实现"查清楚。

- **先取证再动工**：`headerLength`/`replyCode`/`messageLength`/`0x2100` 在 `caict-4iot-dev` 全组织的 code search 命中数都是 **1**，唯一命中是 RFC-011 正文。公开默认分支上不存在参考编解码器（`docs/COMPETITOR-EVIDENCE.md` 附节记了查询与计数，并写明"看不到私有仓，不能推出官方没有"）。
- **三层互逆**：`encode_units`（字节级、含非升序顺序）/ `encode_document`（语义幂等，规范序按容器内 ID 升序）/ `encode_message`（头+option+体）。文档层为什么只承诺语义，写在 `docs/BINARY-PROTOCOL.md` 三·五。
- **六条推断成为参数而非注释**（`ASSUMPTIONS`）：`flag_bit_order`（msb/lsb）、`acsns_spelling`（3610/3601）、`integer_widths`（调用方给，不给就 defer）、`bid_document_collision`（启发式）、分片重组与签名 unit ID（未实现）。两条可翻转的都有"翻转后输出确实变了"的断言。
- **宽度给了就严格**：`integer_widths` 与 payload 长度不符立刻 `raise`（`declared long=8 bytes but carries 4`）——真实样例到手时错宽度当场暴露，不会被读成错数。
- **敌意输入**：2,000 组随机字节只许 `ValueError`；500 组随机 unit 序列解码后重编码语义必须一致。
- 新增 `tests/test_bid_binary_codec.py` 31 条，连原 16 条共 47 条全绿。
- **可运行 demo 与生成式布局图**：`tools/demo_bid_binary.py` 八幕（编→解→翻转假设→宽度硬校验→fuzz），末行 `ALL OK`、退出码 0；`tools/render_bid_binary_layout.py` 从模块常量生成 `docs/BID-BINARY-LAYOUT.svg`，生成器内断言各段字节和等于 `HEADER_MIN`，`tests/test_bid_binary_layout.py` 再拿生成结果与仓库那份做字节比较——手改图即红。新增 5 条测试，与解码/编解码合计 52 条。

### 同一轮的硬化：把"解码器看不出来的改动"补掉

- **逐位翻转探针** `tools/mutate_bid_binary.py`：对一条 196 字节 / 1568 位的有效报文逐位翻转，归成 rejected 328（20.9%）/ changed 1226（78.2%）/ blind 14（0.9%）。盲位只有 6 个未分配 flag 位和整个 `unUsed` 字节，**正文一位都不盲**。
- **探针抓到的第一件事是我们自己的比较写错了**：只比较解出的文档，会把 `replyCode`、`transactionID` 也算成盲位（22 个改为比全部可观测状态后 15 个）。
- **探针抓到的第二个是结构漏洞**：字段按绝对路径写入，容器改了名也解不出差别——把 `publicKey`(0x2110) 改成文档包装层 0x2100，文档一字不差。现在字段必须坐进 `FIELD_TABLE` 路径对应的容器（`documented_parent` 取最长前缀），协议 §5.2.2 的 `errResponse` 例外用 `CONTAINER_EXTRA_PATHS` 显式放行并在注释里引原文；宽容读法用 `strict_placement=False`，把错位记进 `misplaced` 而不是拒收。
- **第二个真漏洞**：编码器把 `authentication` 包成 `0x2100 > 0x2100` 两层壳，示范报文 342 字节。改成裸 `0x2100` 叶子后 196 字节，`0x2100` 的双重身份仍按 payload 形状判别。
- 新增 `tests/test_bid_binary_mutation.py` 5 条（含"盲位恰好是保留位"的断言，期望集合从 `_FLAG_BITS`/`_OPCODE_SHIFT` 推出，不手抄）；`tests/test_bid_binary_codec.py` 31 → 35 条；二进制四组合计 61 条。
- demo 增两幕：`6b` 错容器被拒 + 宽容模式记账，`6c` 逐位翻转的统计；仍以 `ALL OK` 收尾。
- `docs/BINARY-PROTOCOL.md` 增三·九（字段归属）与三·十（逐位翻转）。


## 0.5.5 — 2026-11-25（把 0.5.4 那次发布补成一次干净的）

主题：`0.5.4` 装上能用，但它的 sdist 里带的是一版之前的语料。这一版不新增能力，只把"发出去的东西"和"仓库里的树"重新对齐，并把产生那种错配的顺序固定下来。

- **0.5.4 到底错在哪**：`v0.5.4` 切在 `be99eae`，那次改了版本串、重建了归档，**没有重 emit 语料**——59 个 `manifest.json`/`seal.json` 里仍写着 `0.5.3`。`oracle_check.py --emit` 从同一棵树能重新产出的字节与提交的对不上，所以 `sdist-self-check` 在 main 上红；也是为什么那次打的包是 359,714 字节，而正确的重建是 359,696 字节（它装的是旧语料，多出的字节就是那两处版本串的差）。
- **这一版按顺序做**：`bump 0.5.5` → `oracle_check.py --emit`（`SOURCE_DATE_EPOCH=1794700800`，与 pin 同一锚点）→ `build_conformance_manifest.py`（792 文件）→ `build_conformance_bundle.py 0.5.5` → 写 pin → `status_page.py` → README/AUDIT-KIT 指向同一哈希。四者同源，`sdist-self-check` 与 `test_oracle_reproducible` 才有东西可对。
- **发布资产**：`uibc-conformance-0.5.5.zip`，359,696 字节，456 例，sha256 `9cab24943117801ed4f02c8400a899916f237a1e2e668116eaac4accfb17932e`；pin 在 `anchors/pins/uibc-conformance-0.5.5.sha256`。
- **顺序本身被写进流程**（`221d004`）：发布只在字节已经落在页面上之后才发生。这正是 `publish-mcp` 在 v0.5.3 上撞到的那类竞态——同一个 tag 触发，注册表先查 PyPI，而 PyPI 那时还没有文件（`files=0`），于是它把自己判成失败。重跑一次就过，但"要靠重跑才对"不是流程。
- **门禁**：`check_release_readiness.py --version 0.5.5 --tag v0.5.5` → `READY`；`version_gate.py` → `GATE PASS`；`check_doc_facts.py` → 0 mismatch；`status_page.py --check` → `CURRENT`；`build_conformance_manifest.py --check` → 792 files；`recheck.py` → `29 / COVERED=5 / GAP=8 / PARTIAL=16 / bad=0`。
- **对 0.5.4 的处置，如实写**：PyPI 上的 0.5.4 撤不回来（PyPI 不复用版本号），它的 sdist 就带着旧语料留着；`v0.5.4` 的 release 页为空资产，这一版不回头去补它，因为补上去的只会是那份旧归档。装上 0.5.4 的机器升到 0.5.5 即可，代码路径没有变化，变的是随包附带的语料与哈希。

## 0.5.4 — 2026-11-25（条款级 crosswalk：29 行判词，机器可证伪）

主题：竞品对照里"我们更全"是最容易说空的一句话。这一版把主张收窄到别人没发布的那一列——每个被监管条款对应一个判词，而判词可以被证伪。

- **25 条法规条款 + 4 条工具契约 = 29 行**（`crosswalk/`）：COVERED 不是"我们实现了"，而是"有一个探针，曾经在该条款上被看见失败过"；PARTIAL / GAP 必须写理由；OVERCLAIM（声称覆盖但探针不存在）与 UNDECLARED（探针存在却没登记）直接 exit 1。
- **`tools/recheck.py` 把公开表的每个数字回到字节**：六份 crosswalk 与 README 的声明同源，输出 `total clauses=29 COVERED=5 GAP=8 PARTIAL=16 bad=0`。CI 的 `crosswalk-gate` 与 `windows-probes` 都跑它；数字对不上就红，不靠人记。
- **Windows 控制台的真缺陷**（`uibc_core/cli.py::_utf8_stdout`）：`verify` 在 cp1252 控制台抛 `UnicodeEncodeError`（position 564–587），stdout 为空，下游 `json.loads` 全挂——`windows-probes` 连红的真因。修法是在 `main()` 之前把 `sys.stdout/stderr` 重配成 UTF-8；新增 `tests/test_cli_stdout_encoding.py`，在 `PYTHONIOENCODING=cp1252` 下跑 `verify` 并要求输出可解析 JSON。这个场景在 Linux 上同样能复现，所以它不是 Windows 专属补丁。
- **竞品节重写**（`docs/COMPETITORS.md`）：先承认 InSpec 的 control 确实带 `ref`/`url`/`tag cce:` 条款映射，不能写"他们没有"；再收窄到唯一可证伪的那一列，并自陈三条限制——29 行只是形式主张、InSpec 跑在活系统上、自家验证器的行在第二实现出现前仍是自评。基线 `COMPETITORS.json` 与图 `COMPETITORS.svg` 由脚本生成，改一次必须重跑一次；文档里写的命令都实跑过，没跑过的不写。
- **发布资产**：`uibc-conformance-0.5.4.zip`，359,697 字节，456 例，sha256 `f0cb92932f1e10394343d55f530d534c1efe60860a4975ca49df7d0d4bba6a25`；pin 在 `anchors/pins/uibc-conformance-0.5.4.sha256`。
- **本版是发布就绪门禁第一次真的拦人**（#445 引入的 `readiness` job）：`tools/check_release_readiness.py` 在 tag 上说四件事——三处版本串一致、tag 树里含自己版本的归档、归档内记录的版本一致、tag 名等于 `v<版本>`。它的由来是三连红：`v0.5.1/0.5.2/0.5.3` 各自切在自己的归档之前，于是 lab bundle 每次都在 tag 树上找不到自己那一版。负控制实测：把归档移开 → `NOT READY TO TAG`，rc=1，报的正是生产环境那句话。

## 未发布 — 2026-11-25（§4.3 二进制解析：指针指空了，正文在隔壁）

主题：此前把 §4.3 记成"正文未取到、只能明确拒绝"。这一轮把正文找到了，也把"缺什么"写成了清单。

- **主协议 §4.3 的链接是空的**：它指向 `bif-rfcs` 的 `RFCs/3-ACCEPTED`，该目录只有一个 0 字节 `.gitkeep`。正文在 `RFCs/4-ADOPTED/星火链网RFC-011…md`（31,156 字节，commit `5d471fc1…`）。"协议没写"是误判，**是主文档的指针坏了**。
- **能读的部分**（`uibc_core/bid_binary.py`）：16 字节消息头、单元树（ID 2B + 长度 2B + payload 可递归）、文档应答与错误应答的字符串字段；未知 unit 进 `unknown` 带原始字节；越界/长度不匹配/尾部残字节三类拒绝。
- **不读的部分逐条给理由**：`Int`/`Long` 无字节宽度（整数进 `_deferred` 附原始字节）；消息签名三个 unit 的 ID 正文从未给出（`signature_units_detectable=False`）；分片重组无末片判据；flag 位序无编号（`FLAG_BIT_ORDER_IS_AN_ASSUMPTION`）。
- **正文自身两处冲突**：`0x2100` 同时是 `bidDocument` 与 `authentication`（按 payload 形状判别，启发式写在 `KNOWN_ID_COLLISIONS`）；AC 号子字段 `0x3601/0x3602` 与 `0x3610/0x3620` 两套编号都收。
- **两张返回码表不合并**：§4.2.5 `0=success` vs RFC-011 `1=success`（另有 11、255），合并会把 0 与 1 混成"成功"。
- 测试 `tests/test_bid_binary.py` 16 条；`docs/BINARY-PROTOCOL.md` 记 commit/blob/字节数。

## 未发布 — 2026-11-25（地址可复算：把 4 个大小写字母钉成规则）

主题：上一版把 `did:bid` 地址判成"不透明、只能校验"。这一版把它算清楚，并记下标准与参考实现在同一处步骤上的分叉。

- **根因是字母表**：`brdc-sjcl` 的 Base58 与比特币表只差 4 个字母（`b/B`、`u/U` 各自对调；前 9 位共享），见 `docs/ADDRESS-DERIVATION.md`。这解释了 7/50 的巧合，也让 50/50 成立。
- **版本字节是开关不是默认**：RFC-003 §5.1 第三步要求前置 `0x01`，官方 SDK 注释掉了（`keypair/index.js` 60–62 行）。返回字典带 `version_byte`/`hash_hex`/`key_bytes`。
- **RFC 示例瑕疵也钉住**：打印的 `did:bid:38VPR…` 省略算法与编码字母（应为 `did:bid:ef38VPR…`）；正文给的后缀 22–31 与实测 30–32 不符。
- **语义边界**：地址推导只做自洽性检查，**不做准入**（解析仍按 ABNF 接受）。
- 测试 `tests/test_bid_address.py` 13 条。

## 未发布 — 2026-11-25（DID 对接：BID 协议层，按《星火·链网BID协议》正文实现）

主题：上一版把 `did:bid` 的通路做通了（GET + errorCode + id 校验），但没有读懂回来的文档。读完协议正文后发现三处真缺口，这一版补齐，且每一处都对着条款写测试。

- **§4.2.5 的 11 档响应码不再被压成一个异常**（`uibc_core/bid_protocol.py::BID_RESPONSE_CODES`）：协议给了 0–10 共 11 个码，旧实现把非 0 一律抛成同一句话，于是"没找到"（6，重试无益）和"服务器繁忙"（3，重试有效）在日志里长得一模一样，而"验签失败"（9）这个安全信号也被混进了传输错误。现在每个码带协议原文名字和一个处理类（ok/refused/protocol/transient/security/not_found），`retryable` 与 `not_found` 是可问的属性；未记载的码也保留数字，不假装认识。
- **BID 文档不是 DID Core 文档，这一版把文档读懂**（`parse_bid_document`）：协议 §4.2.1 的文档带 `publicKey[]`（`publicKeyHex`/`controller`/`type`）、`authentication`、`alsoKnownAs{type:Int}`、`extension`（ttl/type/attributes/encrypt/acsns/verifiableCredentials）、`service`、`proof{creator,signatureValue}`。逐条校验：id 必须等于请求的 BID；`publicKey.id` 文档内唯一且必须带 `#`；`controller` 必须是 BID；`publicKeyHex` 必须是十六进制；`authentication` 不能引用未定义的键；`alsoKnownAs.type` 必须是 Int；`DIDSubResolver` 必须有 `serviceEndpoint` 且 `protocol ∈ 0..3`（附录一第 5 张表）；`ttl` 非负整数；`attribute.encrypt ∈ {0,1}`；时间戳必须是 ISO-8601；`proof.creator` 必须是本文档的键。附录一点名的码值之外的值只记 `warnings` 不拒收——附录自己写着"待扩展"。
- **`to_did_core()` 单向投影**：DID Core 侧只认 `verificationMethod`/`authentication`/`service`/`alsoKnownAs`，而 BID 侧是 `publicKey`/`extension` 等；投影时 BID 自有字段全部保留在 `extension` 里，丢掉信息不如不投影。
- **§5 签名真的能跑了**（`sign_bid_document` / `verify_bid_document`）：去 `proof` → 按 RFC 8785/JCS 规范化 → 签名 → Base58。JCS 用的就是仓里已有的 `canonical.canonicalize`（它已与 JS 实现逐字节对齐），所以第三方拿任意 JCS 工具就能重算待签字节；补了 Bitcoin 字母表 Base58（含前导零字节）。Ed25519 闭环自签自验；`proof.creator` 必须同时出现在 `authentication` 里，否则拒绝。SM2 **不做**：没有可独立复算的向量，宁可在文档里写明"此处不可验证"也不假装验过。
- **§4.2.3 子链递归解析**（`resolve_bid_chain`）：主链文档里 `service.type=DIDSubResolver` 指向子链解析地址 → 再解析。带跳数预算和已访问端点集合，环会给 `cycle` 而不是转圈；端点必须是 HTTP(S)。
- **§4.3 二进制解析明确拒绝**（`refuse_binary_resolution`）：用协议自己的 5（operation not supported），不猜格式。
- **`did_cn.resolve()` 的 bid 分支改用同一套信封解析**：错误信息不再坍缩，仍以 `DIDCNError` 抛出以兼容既有调用方；需要码与可重试性的调用方用 `bid_protocol.resolve_bid`。
- 测试 `tests/test_bid_protocol.py` 37 条，每条在名字里写明它钉的是哪一条款（§4.2.1 / §4.2.5 / §5 / 附录一 / §4.2.3）。
- **跨实现核验（这是本轮最该被外人复查的一条）**：签名不是我们自己验自己。`tools/verify-js/bid.mjs` 用**另一套 RFC 8785 实现**（JS 里按 RFC 原文重写，未复用 Python 代码）规范化、用 **node/OpenSSL** 验 Ed25519，对 `fixtures/bid/signed_document.json` 给出 `signature-verified true`，并打印规范化字节的 sha256 与 Python 逐字符比对。两次实现算出同一个 sha256，才叫"第三方能重算"。夹具由 `tools/make_bid_fixture.py` 以固定种子生成（随机种子会让已提交的夹具无法复现，等于把可证伪性换成了一次性快照）。测试 `tests/test_bid_crossjs.py` 4 条：夹具仍能自验、node 能验、两侧 sha256 相同、改一个字段 node 必须拒。
- **用官方 SDK 反查，抓到一个会让真实文档全部被拒的缺陷**：`bid-sdk-nodejs` 1.0.1（Caict 发布）对固定种子给出的 `encPublicKey` 是 `b0 65 66 || 32 字节`——**35 字节**，而协议 §5.4.1 的样例 `b06566f76733ae…` 正是这个形状。此前我们只认 `b0 || key`（33 字节），于是真实 BID 文档的 `publicKeyHex` 一律被当成 35 字节的非法长度，验签直接失败。现在前缀按 `b06566` → `b0` → 裸键三档剥离（`strip_key_prefix`），边长集合 64/70/66；夹具也改用真实编码，JS 侧同步。
- **地址：先撤回一条被放大成"定律"的巧合，再把它算到底**。上一稿写过"`base58(sha256(pub)[10:])` 能复算出官方 SDK 打的同一个地址"，只在一个样本上成立；拿 50 个固定种子批量复算只有 **7/50** 一致，于是又写成"能校验、不能反推"。两句话错在同一处：**字母表用错了**。官方 SDK 走的是 `brdc-sjcl` 的 Base58，字母表与比特币表**只差 4 处**（位置 10 `b/B`、27 `u/U`、34 `B/b`、52 `U/u`，全是大小写对调）；前 9 位 `1`–`9` 相同，所以 7 个不含这 4 个字母的地址偶然相等。换表后 **50/50** 逐字节复现——地址是完全可推导的。
- **新模块 `uibc_core/bid_address.py`**：`derive_did` / `address_matches` / `bitcoin_to_bid_suffix`。版本字节（RFC-003 §5.1 第三步 `0x01`）做成显式开关：RFC 的唯一示例用"带版本字节"精确复现出 `38VPR182Y4uTkq32fykXjbKBPdQZutH`，50 条现行地址用"不带"精确复现——标准文本与参考实现在这一步分叉了，不替任何一方选默认。
- 现在钉住的四条性质（`tests/test_bid_address.py`）：50/50 精确复现；带版本字节时 0/50；用比特币字母表时恰好 7/50；SM2 走 SM3 且落在 ABNF 区间。
- 证据（地址性质）：`tests/test_bid_address.py`（13 条）、`docs/ADDRESS-DERIVATION.md`、`tests/test_bid_address_rule.py`（55 条）、`tools/bid_sdk_address_batch.mjs`、`fixtures/bid/sdk_address_batch.json`；单样本记录 `fixtures/bid/sdk_address.json` 保留，只作"官方输出原样快照"，不再当作可复算的证据。
- **§4.2.2 五个字段接口落地**（`resolve_public_keys` / `resolve_attributes` / `resolve_acsns` / `resolve_credentials` / `resolve_service`）：协议给了五个字段端点，其中 `public-keys` 返回数组而 `public-keys/{id}` 返回单个对象——这个**形状不对称是协议自己的**，调用方若假定"永远是列表"就会错。都按 §4.2.5 的码处理（3/7 重试、6 不重试），都校验 `data.id` 必须等于请求的 BID、`data.version` 必须是字符串，单键查询必须真的是一把键、服务查询必须真的问什么答什么。键 id 要百分号编码（`#` → `%23`），服务查询用半角 `?id=`（协议里印的是全角"？"）。测试 `tests/test_bid_fields.py` 15 条。
- 证据：`uibc_core/bid_protocol.py`、`tests/test_bid_fields.py`
- **§4.2.4 可信解析（`resolve_bid_trusted`）**：协议说可信解析要"对BID文档的公钥和签名内容进行可信验证"，"确保递归解析过程中每个经过的解析服务都是可信的"。最容易犯的错是把 `data.verify` 当结论——那等于把核查交给了被核查方。所以返回的是一个把三件事分开的对象：`server_verify`（解析服务自述，必须是 Bool 字面 `true`，字符串 `"true"` 直接拒）、`signature_ok`（我们自己按 §5 重验文档签名）、`delegate_state`（`extension.delegateSign` 第三方背书：`absent`/`verified`/`invalid`/`unchecked`）。`trusted` = 服务自述 **且** 我们自己验过；`fully_trusted` 还要求背书被核。**签名者公钥取不到时是 `unchecked` 而不是默认通过**——"没有证据"和"证据成立"必须能被区分。
- **`extension.delegateSign` 真的能验**（`verify_delegate_sign`）：`signer` 必须是 BID 键 id，`signatureValue` 是 Base58 的 Ed25519 签名，待签字节是 `publicKey` 字段的 JCS 形式（§5.2 已把排序规则写死，所以这里不另立一套编码）。三方背书没写怎么规范化，这一层是**我们选的**，写进文档而不是留给读者猜。
- **可运行 demo**（`tools/demo_bid_trusted.py`）：起一个真的 `http.server` 当解析服务，四种答法（诚实 / 说验过但文档被动过 / 说没验过 / 带背书），打印五条裁决。第 2 条是全部意义所在：只读 `data.verify` 的客户端在那里会打印 OK。
- 测试 `tests/test_bid_trusted.py` 15 条（请求形如 `{url}/{bid}?verify=true`、服务撒谎必被抓、`"true"` 字符串必拒、`verify=false` 是答案不是异常、背书四态各一条）。
- 证据：`uibc_core/bid_protocol.py::resolve_bid_trusted`、`tests/test_bid_trusted.py`、`tools/demo_bid_trusted.py`
- **SM2 不再"此处不可验证"**：协议 §5 允许 Ed25519 与 SM2 两种，此前我们只做 Ed25519 并如实写明。这一轮把向量问题解决了——不是自己造，而是引国标自己的例题：GM/T 0003.5-2012（GB/T 32918.5）附录 A 给出曲线参数、`dA`、`PA`、`ZA`、`e`、`k`、`(x1,y1)`、`r`、`s` 全套数字，于是实现可以钉在**别人的**数字上。
- 新增 `uibc_core/sm2.py`（纯 Python 大整数 + OpenSSL 的 SM3，无第三方依赖）：曲线运算、`ZA`、`e`、签名与验签。`tests/test_sm2.py` 18 条，逐项对上国标：`PA = [dA]G`、`ZA = b2e14c5c…a4f3`、`e = f0b43e94…8640`、`[k]G` 的 x 坐标、以及用国标给的 `k` 复算出**同一个** `r=F5A03B06…`、`s=B1B6AA29…`。
- **一个自己抓到的错**：`s` 里的 `(1+d)^-1` 一开始用了模 `p` 的逆元，签出来的签名自己的验签器都不认——这正是"能签也能验"要一起实现的原因，只验不签复现不出国标的 r/s，也就发现不了这类错。
- **接进 BID 文档验签**：`verify_bid_document` 见 `publicKey.type` 含 SM2 即走 SM2 路径（64 字节 `x||y`，可带 `b0`/`b06566` 头）。两处协议没规定的地方**明说不猜**：区分标识用 GM/T 默认 `1234567812345678`，成功理由里写出这一点；不同 ID 签的链会判不通过，而不是被当成"验过了"。
- 证据：`uibc_core/sm2.py`、`tests/test_sm2.py`、`uibc_core/bid_protocol.py::_verify_sm2_key`
- **竞品从"说法"变成"字节"**：`docs/COMPETITOR-EVIDENCE.md` 钉住 DIF Universal Resolver 的 did:bid 驱动（`caict-4iot-dev/uni-resolver-driver-did-bid`，commit `5a93365`，2022-11-09，Apache-2.0，324 行，`src/test` 无任何测试类），逐条给出行号：非零 `errorCode` 在 77–78 行坍缩成一句 `docuement not exist`、全文 `verify` 出现 0 次、`delegateSign` 9 行全部只做字段搬运（233–235 行）、174 行把 `proof` 原样塞进 metadata 不重算。
- **这条主张自带反证工具**（`tools/audit_official_bid_driver.py`）：重新下载钉住的字节、重新算行号；**对方一旦修了其中任何一条，脚本退出码非 0**，文档必须跟着改。"他们没做 X"因此不再是一句可以烂在文档里的话。
- 证据：`docs/COMPETITOR-EVIDENCE.md`、`tools/audit_official_bid_driver.py`

## 0.5.3 — 2026-11-25（一致性语料 36→58，第二实现对齐）

- **语料 36 → 58 条**：新增 `tools/redteam_scale.py`（22 条 scale 组变体）与 14 条补充变体（第二文件翻转/截断、第二条非法日期、第二条哈希截断、proof 索引偏移、截断 proof、清零 back-link、倒序 receipts）。期望值全部由实测 `failed_checks` 导出，不手填。
- **6 条如实跳过**：`no check fired; not exportable as a vector`（未知 status、索引倒序、删 seal、砍 seal 签名、schema 拼错、媒体类型换标）。`tests/test_conformance.py` 由「skipped 必须为空」改为「每条 skipped 必须带规定 reason」——把静默跳过，而不是跳过，定义为缺陷。
- **第二实现对齐 58/58**：`tools/verify-js/verify.mjs` 补「两条记录共用同一 evidence_id」与「逐条 created_at 存在但非法（`2026-11-31`）」两项检测；把两边检查编号不一致的 8 条按「一个缺陷一个编号」重划（S4 字节完整性 / S7 索引元数据 / S12 标识与日期 / S3 生命周期语义）。`python tools/assert_second_impl.py` → 58/58、18 检查、0 out of scope。
- **覆盖 16/19**：S9 / S16 / S19 无直接用例，`conformance/coverage.json` 如实标注。
- **发布资产**：`uibc-conformance-0.5.3.zip`，312,642 字节，sha256 `5f3a72cb277dac8f285cd50df304dd9befe762caf42f40b98b907bcfc20cce8c`；归档 = oracle（`SOURCE_DATE_EPOCH=1794700800` 重 emit）= MANIFEST（790 文件）= pin 四者同源。
- **两处发布事故，如实记录**：`v0.5.1` 因先建非 draft release 再上传资产被 immutable 拒绝，删除重建又把 tag 名永久占用；`v0.5.2` 资产可下载，但 oracle 语料仍带旧版本串，不是本树语料。详见 `docs/KNOWN-LIMITS.md` 第 11–12 条。
- **已知脱链**：`v0.5.3` 的 tag 指向 rebase 合入前的提交 `b60a2a00`，不在 `main` 祖先链；immutable release 使 tag 无法移动（422）。字节证明不受影响，但「tag 指向 main 某提交」这句话不成立。
## 未发布 — 2026-11-25（DID 对接：补 did:peer）

- **`did:peer` numalgo 0/2 支持，全离线**：文档由标识本身推导，不需要端点也不需要注册中心。`0z<multibase ed25519>` 与同键 `did:key` 的文档键材料一致（规范明说二者等价）；`2` 解析 `.A/.E/.V/.I/.D` 键元素与 `.S<base64url>` 服务元素，按规范把 `t/s/r/a`、`dm` 还原成全称。
- **numalgo 1/3/4 报 `UNRESOLVED` 而不是 `INVALID`**：它们的文档不在标识里（1 是创世文档的哈希、3 是 numalgo-2 DID 的哈希、4 短形态是长形态的哈希），需要对方提供。新增 `NotSelfResolving` 异常，适配器单独接住——这是同一类"错误信息坍缩"的第三例（前两例是 RegistryEndpointRequired 与线上 did:cn 形态）。
- 明确不声明 `keyAgreement`：从 Ed25519 公钥推 X25519 需要双有理映射，本实现没做，宁可不给也不给一个看起来对的错键。
- 测试 `tests/test_did_peer.py` 24 条，向量取自 Peer DID 方法规范原文样例。

## 未发布 — 2026-11-24（DID 对接：补 did:jwk / did:bid + 修线上 did:cn 误判）

主题：把"身份无关"从口号变成能点名的清单。两件事，一件加能力，一件修错误结论。

- **新增 `did:jwk`**（`uibc_core/did.py::did_jwk_document`）：离线解析（文档就是标识）。两条硬拒绝：JWK 里出现 `d/p/q/dp/dq/qi/oth/k` 一律拒绝（DID 是公开标识，解析器不该替人搬运私钥）；JWK 超过 4096 字节拒绝（不让一条长字符串把本地解码变成无界工作量）。ed25519 → `VERIFIED`，其它键型 → `INCONCLUSIVE`。测试 `tests/test_did_jwk.py` 15 条
- **修 `did:cn` 线上形态被误判为 `INVALID`**：信通院线上平台发的 `did:cn:agent:<base58>` 不在已发布 ABNF 内，`validate()` 拒绝是对的，但适配器把这次拒绝说成了"标识写错了"——等于告诉一个分配正确的智能体它的标识非法。现改为 `UNRESOLVED` 并保留标签（形态可识别 ≠ 分配已确认），回归测试钉住。这是本仓第二次"错误信息坍缩"（第一次是 `RegistryEndpointRequired`）
- **新增 `did:bid`**（`uibc_core/did_cn.py::_check_bid`）：星火·链网 BID，ABNF 两种形状——主链 `ef<base58>`（首字符加密算法、次字符编码算法，按规范两张表读出）与子链 `AC01:<suffix>`；`did:bid:byol` 作为规范明列的例外单独识别，不硬塞进正则。`read` 走 HTTP GET，`errorCode` 非 0 直接抛出，端点必须调用方给（不默认 URL）。测试 `tests/test_did_bid.py` 14 条
- **记下一处规范间冲突**：BID 的 ABNF 允许 `acsn ":" 0*1(suffix)` 的空后缀形态（如 `did:bid:AC01:`），但 DID Core 的 `method-specific-id` 必须以 idchar 结尾；两者不能同时满足。我们按 DID Core 拒绝，冲突写在测试与 `docs/DID-LANDSCAPE.md` §4，不装作看不见
- 新增 `docs/DID-LANDSCAPE.md`：DID 对接全景（9 种已接、主流方法矩阵、三档策略、与 Universal Resolver 的差距口径）
- `docs/EVIDENCE-INDEX.md` 由生成器重算（静态用例数 1557），口径改为"静态计数 ≠ 运行期收集数（参数化会更多、平台跳过会更少）"；`check_doc_facts` 0 mismatch
- 证据：`tests/test_did_jwk.py`、`tests/test_identity_adapter.py`、`docs/DID-LANDSCAPE.md`
## The suite count, counted where it cannot drift

- `docs/EVIDENCE-INDEX.md` carries one published number, and the tool that generates it (`suite_size()` in `tools/build_evidence_index.py`) asked `unittest` discovery how many cases the suite has. That number depends on **where** you run it: the same commit counts **1157 on Linux and 1156 on Windows**, because discovery imports modules and platform-gated imports differ. So the page was guaranteed to be stale on one platform, and `test_the_doc_in_the_repo_matches_a_fresh_build`, `check_says_what_it_means` and `test_index_number_matches_what_is_measured` failed there. This was found the honest way — `uibc-bench` D1 ("outsider runs the whole suite") failed on a clean Linux clone of main.
- Fix: `tools/suite_count.py` counts `def test_*` (AST, including async) under `tests/`, importing nothing. `build_evidence_index.suite_size()` and `check_doc_facts.measure()` both call it. Same commit → same number on every platform and in every checkout: **1510** on Linux and on Windows, verified 2026-11-24.
- The published line now says what it counts: static `def test_*` count, cross-platform, runtime discovery is slightly lower because of platform skips. Anything else still cites the page rather than retyping a number.
- Note for the record: the previous 1156 had also gone stale against a later commit on its own platform (PR #423 added `tests/test_interop_*`), which is the same defect with a different cause — a single typed digit that nothing re-derives.
- No version bump, same reason as above: the number is bound to a built archive.
## Ten documents, two orderings, measured

- Read all ten ACPs documents (`acps-specs/01`…`10`, each **v02.02**): `docs/ACPS-SPEC-MAP.md` maps what each is, how many times it names AIC, and which ones actually consume the code — ATR (certificate `CN`/`URI:acps://{AIC}`), AIA (mTLS peer check), ADP (`forwardChain`, loop detection), AAC (`agent:{aic}` subject IDs), AMP (logs, `kid` needed because AIC alone cannot pick a key).
- **Contradiction found and measured**: `ACPs-spec-AIC` §3 puts the version arc at position 5; `ACPs-spec-overview` §5.2 puts it at position 9; `ACPs-spec-ATR` §3.1 follows the overview in words. Nine distinct ten-arc samples exist across the corpus; seven carry a checksum that recomputes under salt `0x1234`, and the two that do not are AIP's `…0JU1` / `…0JU2` — `0JU4` with the last character bumped, i.e. placeholders.
- Consequence, stated rather than papered over: **the checksum is order-agnostic** (it hashes arcs 1-9 as text), so both orderings produce codes that verify. The defect is field naming, and it matters downstream (AAC subjects, ADP chains, ATR certificate matching) even though integrity is unaffected. We follow AIC §3, `scope` says so, and there is no invented crosswalk.
- Four new tests pin the corpus measurements, including "both orderings verify" and "AIP's two trailers are placeholders". Conformance file: 21; cross-implementation: 17; with the reader tests, 56 passed across the three files.
- Access recorded: `git clone --depth 1` works (1,937 files); the `contents` API rate-limits (429); `git/tree` returns zero entries. A Windows checkout differs from the API copy by CRLF only (8,149 vs 8,043 bytes, same `sha256:38242a01…23ab` after normalising).
- **No version bump.** `pyproject.toml` stays 0.5.0: this repository's release chain is pinned by `anchors/pins/uibc-conformance-0.5.0.sha256`, a hash of a *built* archive, and `STATUS.md` plus the README digest quote that pin. Bumping the number without building and publishing a new archive broke `test_pin_resolvability`, `test_outward_receipt` and `test_status_page` — measured on a clean Linux tarball: 16 failed at 0.5.2, 49 passed at 0.5.0 across the same seven files. Everything here is recorded as unreleased until an archive exists.

## The AIC text itself, and a checksum we can now decide

- Found the document, not just a crate's copy of it: `ACPs-spec-AIC-v02.02` at `aip-pub/ACPs-community`, path `acps-specs/02-ACPs-spec-AIC/ACPs-spec-AIC.md`. Copy pinned by `sha256:38242a01…23ab` in `docs/ACPS-SPEC-IN-HAND.md`. The earlier "the ACPs repositories are empty" reading came from the `git/tree` endpoint; `contents` returns the tree.
- `uibc_core/acps_identity_code.py`: spec references corrected v02.01 → v02.02; new `verify_acps_code(code, salt)` recomputes arc 10 (CRC-16/CCITT-FALSE over arcs 1-9 ++ salt, Base36 four chars) and returns `VERIFIED` / `INVALID` / `INCONCLUSIVE`. `VERIFIED` carries an evidence entry whose digest is the sha256 of the exact bytes hashed. Without a salt the answer is still "checksum NOT checked", never a guess.
- The document's own worked example passes byte for byte: `salt 0x12 0x34` → `crc 0x646C` → arc 10 `0JU4` on `1.2.156.3088.1.1.34C2.478BDF.3GF546`; `0xFFFF → 1EKF` matches the range the text states for arc 10.
- Third implementation as oracle: `aipub-protocols` 0.0.3 (crates.io, lib `protocols`) compiled unpatched on a Linux VM (cargo 1.100.0, 2026-11-24) and asked for checksums over 16 boundary cases (lowercase, salts 2→16 bytes, both ends of each segment range, ontology form, foreign prefixes). 16/16 agree; the answers are pinned in `tests/test_acps_cross_implementation.py` so they keep agreeing or fail loudly.
- Tests: `tests/test_acps_spec_conformance.py` (21, built only from the text's example, its stated range, deliberate mutations and the other documents' samples) + the cross-implementation file (17). Together with the existing reader tests: 56 passed across the three files.
- **No version bump**, and `CITATION.cff` stays 0.4.2 on purpose: it pins the Zenodo archive, not the working tree. `pyproject.toml` 0.5.0 → 0.5.1 was tried and reverted for the same reason as above — the number is bound to a built archive, not to a code change.

## Anchor: a frozen root, four calendar receipts, no Bitcoin attestation yet

- `docs/anchors/ROOT-28a23ff.txt` and `.ots`: the claims are frozen against commit `28a23ff` (tree `d4656d1`), `sha256(ROOT) = 20c8d31b07bd…bf72`, submitted 2026-11-24 18:30 +08:00 to four OpenTimestamps calendars.
- `ots upgrade` answers `Pending confirmation in Bitcoin blockchain` on all four. So the proof establishes "existed no later than submission, witnessed by four calendars", and **not** "attested on Bitcoin".
- RFC 3161 came back empty: `freetsa.org/tsr` 404, `timestamp.digicert.com` 400 (http) / timeout (https), `timestamp.sectigo.com` 404. The registry keeps `RFC3161 = rejection`; the row is not deleted.
- `docs/ANCHOR.md` states both, and why the root also lives in the repository (GitHub as a second, weaker witness).
## Measured numbers now have to name the commit they came from

- `tests/test_measured_facts_are_pinned.py`: any doc quoting a measured constant (file count, executed test count, tarball size) must also name a commit, or the suite fails.
- Reason, stated in the test itself: `check_doc_facts.py` can recompute everything derived from the tree, but "1,865 files" and "1471 passed" are properties of one commit on one machine. They go stale when `main` moves, and a stale number with no date is how a document starts lying without anyone editing it.
- `docs/REPRODUCTION.md` now declares **Commit under test: `8a41372`**; `docs/COMPETITIVE-LANDSCAPE.md` pins its two counts to the same commit.
- Two new tests; index rebuilt on this branch.
## The other document: the ten-arc code, read on its own terms

- `uibc_core/acps_identity_code.py`: a reader for `ACPs-spec-AIC-v02.01` — ten arcs, per-arc Base36 and length rules, prefix noted rather than pinned.
- **The checksum is never judged.** The salt is per-ARSP and unpublished; a code with a deliberately wrong trailer returns `INCONCLUSIVE`, and `scope` says so. A salt-holder's check would be strictly stronger, and the document says that instead of hiding it.
- Each reader refuses the other document's shape with an explicit reason instead of coercing it; `detect_profile()` labels which one a string belongs to. There is no crosswalk, because neither text contains one.
- `docs/TWO-DOCUMENTS-ONE-CODE.md` puts the two texts side by side and states the consequence: "supports the national agent identity code" is ambiguous until the document is named.
- 18 new tests. EVIDENCE-INDEX rebuilt on this branch; `paper/paper.md` module count updated 35 → 36.
## The third-party implementation, executed in both directions

- `docs/THIRD-PARTY-DIVERGENCE.md`: `aipmc-basic` 0.0.2 fetched from crates.io, built unmodified, and run against our parser — and our parser run against its examples.
- Result: the two families **reject each other**. Its ten-arc form (declared alignment: `ACPs-spec-AIC-v02.01`) fails our parser with profile `aip-acps`; a GB/Z 185.2-shaped eight-arc code fails its `parse`.
- Correction to `docs/COMPETITIVE-LANDSCAPE.md`: "deviates from the standard" was the wrong frame. It implements **a different document**, which makes this an interoperability question for the authors of both.
- Two findings recorded rather than assumed: its `parse` does not verify the checksum (a deliberately wrong CRC still constructs, against its docs' "构造即校验"), and its spec example fails under the published default salt — which is how the private salt becomes visible.
## From one public URL to a green suite, on a machine we did not author on

- `docs/REPRODUCTION.md`: public tarball → fresh venv → `check_doc_facts.py` → `pytest` → `probe_reference_repos.py`, with the exact commands and the observed numbers.
- Observed 2026-11-24 on a Linux host: tarball 200 / 2,568,257 bytes / 1,865 files; `check_doc_facts.py` → 0 mismatch; `pytest` → **1471 passed, 33 skipped, 105 subtests passed** in 426.73 s.
- Two counts are stated side by side because they differ and both are real: 1,173 test functions in the evidence index, 1,471 executed after parametrisation.
- Row 6 stays **partial**: this removes "only works on the author's machine", not "the author is judging the author". 33 skips are a skip, not a pass.
## What the reference implementation lets an anonymous reader see

- `tools/probe_reference_repos.py`: no account, no token, one API call per repo, prints what each default branch actually contains.
- Result 2026-11-24: `ACPs-community` main → **0 files**; the other eight repositories → **README.md only**. The 16.45 K downloads on the landing page are not inspection.
- Consequence recorded in `docs/COMPETITIVE-LANDSCAPE.md`: we may say we **read** its version history and protocol names, and we may not say we cross-checked against its code.
- The same question put to this repository returns **1,865 files** anonymously, tarball 200 without a token. That contrast is the one place on this track where "ahead" means "inspectable", and it is measured rather than asserted.
## The competitive table, with the rows we lose

- `docs/COMPETITIVE-LANDSCAPE.md`: three tracks, every row carrying 标准 / 规范 / 实测 / 读码 as its basis.
- Corrections it forces on us: the reference implementation is at **v2.2.0** (2026-08-31), not the v2.1.0 of the July release; it adopted the OID form in v2.0.0; and **AAC shipped in v2.2.0**, so it is not a concept we can claim to have introduced.
- It also records that the reference repo's `main` currently returns an empty tree, so our cross-check is against its published changelog rather than its code — a partial, not a pass.
- Eight "what best means" criteria scored: five pass, two partial, one zero. The zero is independent evaluation by a separate identity, and it stays zero until someone else does it.
## The did:cn namespace the platform serves is not the one the README publishes

- Measured on `agent.idfactory.cn`: every registered agent reads
  `did:cn:agent:<base58>`, while the CN DID Method Specification fixes
  `2DIGIT.3*5DIGIT.1*128DIGIT`. Until now our adapter refused **all** of them —
  correct against the published ABNF, useless against the live namespace.
- `validate()` is unchanged and still refuses the live form: loosening it would
  mean the adapter no longer checks the document it claims to check.
- `validate_live_agent_id()` is new: it recognises `did:cn:agent:<22-44 base58>`,
  labels itself `published_abnf: False`, and states that shape proves nothing
  about allocation. Two entry points, two labels, no silent merge.
- `docs/TWO-CODES-DIFF.md` puts the two codes side by side across ten
  dimensions, each row citing 标准 / 规范 / 实测. Three divergences are now
  written down instead of inferred: the live namespace has no published ABNF;
  `service` lives in the DID Document for `did:cn` but has no document at all
  for the national code; and **neither track can answer "after revocation, is a
  previously issued credential still valid"**.
- 10 new tests.
## Agent identity code: we read the shape, and stop there

- `uibc_core/agent_identity_code.py` parses `GB/Z 185.2—2026` identity codes
  (the national OID scheme, prefix `1.2.156.3088`) strictly by the published
  clauses: five dot-separated parts over a four-arc prefix, version `1` of a
  35-value range, provider and requester of 1–6 characters, sequence bounded at
  19 (9 ontology + 10 instance, **derived and labelled as derived**).
- **The ceiling is `INCONCLUSIVE`, by construction.** `_verdict()` has one
  return value and no branch that produces `VERIFIED`: allocation belongs to a
  registration service provider, and the standard defines no resolution
  endpoint. A shape check that returned `VERIFIED` would be reporting "this
  identity is real" on the strength of "this string is shaped correctly".
- A reserved version is `UNSUPPORTED`, not `INVALID` — first real use of the
  seven-state vocabulary on a national standard: *not implemented is not wrong*.
- Found and documented a **third-party reading that adds two levels and a
  checksum**: `aipmc-basic` (MIT, crates.io) reads ten arcs, separating ontology
  and instance serials and appending a four-character Base36
  CRC-16/CCITT-FALSE with a non-public salt. None of that is in the standard as
  published, and we cannot recompute the checksum, so `detect_profile()` names
  the profile and `parse_agent_code()` refuses it *with the reason attached*.
  We do not silently accept a private convention, and we do not pretend to
  verify it.
- `duplicates()` exposes management requirement 6(d) (one code, one agent) as a
  report rather than a decision.
- 27 new tests; `docs/AGENT-IDENTITY-CODE.md` states the boundaries and the
  remaining gaps (no issuer, no resolver, AIP reference implementation not yet
  compared); module count 34 → 35 and the evidence index rebuilt.
### Where coverage stops, and why

- `docs/COMPETITIVE-COVERAGE-AAC.md` gains a table of the classes we probed and
  deliberately did **not** run: `standard-history-v0` (69 cases counting rules —
  reproducing them means copying their spec, so it would not be an independent
  check), CBOR classes (no decoder here), MMR classes (different hash family),
  COSE classes (no library), and the registry/text layers.
- Stated conclusion: **2 of 40 is the ceiling for standard-library-only
  recomputation, not laziness.** Running all 40 would first require
  implementing MMR, COSE and CBOR — the numbers would then no longer be
  independent.

### A second class of their vectors, and it agreed the first time

- `tools/crosscheck_aac_history_frame.py` reproduces the `table_binding` /
  `pack_binding` verdicts of `vectors/history-frame-v0`:
  `properties: 22  disagreements: 0` → `OUR JCS REPRODUCES THEIR BINDING VERDICTS`.
- No fix was needed here: our RFC 8785 form over the JSON values they ship
  yields exactly the digests they list, and the five negative cases
  (`pack-digest-mismatch`, `table-digest-mismatch`, `pack-for-another-instance`,
  `pack-translated-in-place`, `pack-carries-checked-string`) disagree as intended.
- Scope stated plainly: this tests **binding** (the digest names the right
  document), not their counting rules.
- `docs/COMPETITIVE-COVERAGE-AAC.md` now counts **2 of 40** classes (5%):
  `json-nesting` (which found a limit we lacked) and `history-frame-v0`
  (which agreed on first run). Both numbers are kept.
- 6 new tests.

### One of their forty vector classes, and the limit we did not have

- `tools/crosscheck_aac_json_nesting.py` runs the `json-nesting` cases from
  `action-state-group/agent-action-capsule` against our reader and JCS.
- First run: `cases: 9  mismatches: 4` — the four 129-deep negatives were all
  accepted. Their spec states a **128-level** JSON nesting limit shared by four
  languages (interop-profile-v1 §5.2, draft Conventions); we had no such limit.
- Fix: `canonical.MAX_NESTING_DEPTH = 128`, `nesting_depth()`,
  `check_nesting()`, called at the head of `canonicalize()`. Re-run:
  `cases: 9  mismatches: 0` → `WE MATCH THEIR NESTING CONTRACT`.
- `docs/COMPETITIVE-COVERAGE-AAC.md` maps all 40 vector directories: exactly
  **1** (2.5%) is computable with the standard library alone; the other 39 need
  MMR, COSE, ed25519, or are registry/text layers — a different stack, so a
  numeric comparison there would be misleading.
- The added limit changed the diagnostics in `conformance`, so
  `docs/THESIS-CH5-TABLES.md` was regenerated by `tools/build_thesis_tables.py`
  (table 5-4: `0 / 0` → `4 / 14`, theirs `4 / 5`). The numbers are computed, not
  hand-edited.
- 8 new tests.

### We ran their vectors, and wrote down the first run that failed

- `tools/crosscheck_scitt_cose_vectors.py` folds the inclusion paths in the
  `scitt-cose` set published by `ietf-wg-scitt/examples` using only
  `uibc_core.merkle`; no COSE library is needed to check a path.
- First run: **all five vectors disagreed** — because we read `leaf_entry` as a
  leaf hash, when it is the leaf *input* digest (RFC 9162: `H(0x00 || leaf_input)`).
  That was our error; corrected run: `vectors: 5  mismatches: 0`.
- Outcomes: `valid-eddsa` and `valid-es256` fold onto their stated roots;
  `fail-tampered-path` folds away as it must; the signature and VDS negatives
  are reported but not adjudicated here, since those failures live outside the
  tree layer.
- `docs/external-review/CROSSCHECK-SCITT-COSE.md` states plainly what this is
  not: not an audit of `scitt-cose`, not a claim of verifier agreement, and not
  a place in anyone's record — their `INTEROP.md` still does not list us.
- 5 new tests, including a note test that fails if the "not an audit" sentence
  or the failed-first-run record is removed.

### The upstream submission is now a package, not a plan

- `tools/build_scitt_vector_package.py` builds and self-verifies a
  SCITT-shaped vector set at `docs/upstream-package/scitt-rfc9162`: five
  vectors (two `VALID`, three named failures) covering the **RFC 9162 SHA-256
  tree and inclusion-path layer only**. Each `expected.json` carries
  `root_true` and a **computed** `reconstructed_root`, so positives must match
  and negatives must differ without any code from this repository.
- Shape copied from the vector set the IETF SCITT WG `examples` repository
  already merged: `v1/<id>/expected.json`, `manifest.json`, `SHA256SUMS`,
  `.gitattributes` pinning files as non-normalized. `sha256sum -c` gives 6/6.
- `docs/UPSTREAM-PR-CHECKLIST.md` closes the three pre-submission checks that
  were open: format (verified against upstream HEAD `727ee03`, verbatim
  quotation of their "a mismatch … is exactly the report the authors want"),
  licensing (both Apache-2.0, SPDX per-directory), and **the one check nobody
  can do for the author** — IETF Note Well / IPR consent, which needs the
  author's own account.
- What the package does not cover is in its README, not an appendix: no
  COSE_Sign1 bytes (no COSE library here), no log receipts, no witness
  cosignatures, no TSA. It is narrower than `scitt-cose` and is not a
  replacement for it.
- Submission status: **not sent.** Opening the PR is an outbound action.

### The external-record gap is an order of magnitude, not a tie

- `docs/LANDSCAPE-2026-11.md` §8: the other draft's `INTEROP.md` lists **nine
  independent parties**, each `ran & verified` with a linked public record
  (EMILIA, Songbo Bu, Tyche, Microsoft/CCF, NANDA/MIT, GlyphZero, APS,
  A2A boundary-seal, GAR/SOOS). This repository has one, and it wrote that
  record itself. `INTEROP.md` does not mention us.
- Their registry states the rule worth copying: *"A name is not evidence;
  a digest is."*
- The only way to close it is to have someone else write us into their record,
  which is an outbound action and is not taken here.
- `tests/test_landscape_corrections.py` (+3): fails if that 9-vs-1 line, or the
  "we are not in their record" line, is edited away, and if any line outside a
  disclaimer claims the gap is closed.

### Two claims about the competition were wrong

- `docs/LANDSCAPE-2026-11.md` §7: an author of another draft states that
  **"an independent party has run the full vector suite … and reproduced 32/32"**
  (SCITT list, 2026-07-14). "Third-party execution" is therefore **not** this
  repository's exclusive property, and the comparison that implied it has
  been retired.
- The same section records that Agent Passport System holds a public
  **OpenChain Community of Conformance** record (2026-07-17), so "no external
  organisation has published anything about it" was also wrong. The precise
  statement is: no organisation has *adopted the protocol*; an organisation
  *published a conformance record* about it.
- What still holds: their independent runs pass in full (32/32, zero
  divergence across implementations); ours produced **two disagreements** on
  a foreign host, and those two rows are now a check that fails if they
  return.
- `tests/test_landscape_corrections.py` (4) fails if either correction is
  edited out, or if the retired comparison reappears outside a line that
  says it is wrong.

# Changelog

All notable changes to `uibc-core` are recorded here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html),
with one project-specific rule: **any change to what produces which verifier
verdict (PASS / FAIL / INCONCLUSIVE) is a breaking change**, regardless of how
small the code diff is.

Status reminder: everything up to and including `0.2.1` is a **PROPOSAL**.
Nothing here is a ratified standard.

---

## [0.4.1] - 2026-11-19

Released so that the version number, the published artifact and the repository
HEAD all name the same bytes. `0.4.0` on PyPI was built on 2026-11-18; `main`
kept moving afterwards (#241, #242), which left the citable artifact behind the
tree it claimed to be. `0.4.1` is built from `main` and is what the registry
record carries.

- No intentional behaviour change beyond what is listed under `[Unreleased]`
  below: the verification path, the twenty checks and the three-valued verdict
  semantics are the same code. Anyone who needs the 2026-11-18 bytes can still
  install `0.4.0`; both are pinned.
- What is different for a reader: `docs/` now carries the external-baseline
  measurements of 2026-11-19 and the one-click outsider run (#242), so a citable
  DOI finally points at a tree a reader can also browse.
- Version strings in `pyproject.toml` and `uibc_core/__init__.py` move together;
  `SPEC_VERSION` stays `uibc-core/0.3.3-proposal` on purpose - it names the wire
  format, not this package's release number, and changing it would silently
  invalidate every package already sealed under it.

## [Unreleased]

### Six China-registry DID methods, each at the level its own text allows (2026-11-24)

- `uibc_core/did_cn.py` (new, standard library only) accepts `did:cn`, `did:ioa`,
  `did:cndid`, `did:ctid`, `did:oan` and `did:cndomain` by their published ABNF,
  and resolves the four that publish a channel — never with a guessed default URL:
  `did:cn` via `GET {base}/did/resolve/<did>` (spec §3.2), `did:ioa` / `did:cndid`
  via an `operation: "read"` envelope (§5.2), `did:cndomain` via HTTPS publication.
  `did:ctid` (vendor SDK, SM2 keys) and `did:oan` (no HTTP read API in the spec)
  are validated and then refused, with the reason stated per method in
  `matrix()`.
- `did.resolve()` gains `endpoint=None` and dispatches the six names to
  `did_cn`; `UnsupportedMethod` now lists what is actually supported.
- The "no published specification, 11 paths returned 401/404" sentence is
  **deleted**, not reworded: all six methods (and `did:wba`) do have public text.
  Replaced by `docs/spec-sources/did-cn-specs.md` (spec URLs, byte counts,
  ABNF, per-method support matrix).
- Recorded finding, in code comments and in the doc: an offline DID document
  cannot be rebuilt from a `did:ioa` / `did:cndid` identifier. The suffix is capped
  at 42 characters, leaving ≤40 for the key body, while a 32-byte Ed25519 key
  needs 43–44 in base58 — the arithmetic, not our laziness, closes that door.
- `tests/test_did_cn.py` (41 cases): spec examples accepted, out-of-grammar
  neighbours refused, endpoint-never-defaulted, envelope shape, document-id
  mismatch, matrix fields, the suffix-length arithmetic, and three CLI cases —
  `register` refuses an `identifier_only` binding, requires `--did-endpoint` for a
  registry method, and proves resolvability before writing the binding.
  `tests/test_did.py`'s "refused not guessed" case is split accordingly: `did:wba`
  and `did:lgd` still raise `UnsupportedMethod`; `did:cn` / `did:ioa` strings
  outside the published grammar now raise `IdentifierError`.
- CLI: `register` / `verify` / `gate` gain `--did-endpoint`; `register` resolves
  the identifier once at write time rather than accepting a binding nobody can
  check, and `resolve_ed25519_key()` passes the endpoint through.
- No version bump in this entry: 0.5.1 would drag ~20 generated-artifact
  consistency tests into red, so the change is booked here and the bump is a
  separate job (regenerate first, then bump).

- CI fix: `actions/checkout` now uses `fetch-depth: 0` in `ci.yml`. The test that
  recomputes the outsider's figures at `8a95747` needs that commit to exist in the
  clone; on a shallow clone it now reports **skipped** with the reason, rather than
  failing, because a missing input is not a passing test either.

### The outsider's receipt is recomputed here, not quoted (2026-11-19)

- `EXTERNAL-NODE-001.md` quoted two figures - `Ran 605 tests` and
  `checks compared: 70, mismatches: 2` - from a host we do not control. Quoting
  numbers nobody here can recompute is the smallest form of hearsay, under a
  heading that says "third-party evidence".
- `tools/verify_external_node_report.py` exports `8a95747` into a scratch
  directory and runs the same two commands. Result on our side:
  `605 tests`, `mismatches: 2`, `AGREEMENT: FAIL - SPEC BUG` - both figures
  match his exactly.
- The skip count does not match: he saw 22, we see 1. Skips follow installed
  extras, which is why no document should carry one.
- The point of the match: **605 and 2 are properties of that commit, not of his
  machine.** A different OS and Python arrived at the same pair because the code
  produced them.
- `tests/test_verify_external_node_report.py` (3 cases): the tool's expected
  figures are read back out of the report itself, the two-line shapes parse, and
  a `--quick` run recomputes the comparison and prints its scope sentence.

### Conflicts on generated files get a script, not a person's afternoon (2026-11-19)

- `docs/EVIDENCE-INDEX.md` and `docs/EVIDENCE-DASHBOARD.svg` are script output.
  Both sides of a parallel branch regenerate them, so every merge conflicted on
  them; one round spent five rebases, two of which were hand-regenerating files
  a script had already known how to print.
- `tools/resolve_generated.py` reads the conflicted paths mid-rebase and
  regenerates the ones a generator owns, then stages them. If a conflicted path
  is not generator output it prints it and exits 1 - a tool that "picks a side"
  on hand-written files can silently drop someone's work, so it refuses to.
- `tests/test_resolve_generated.py` (3 cases): the allow-list stays at exactly
  two paths, every listed generator exists, and outside a rebase the tool
  changes nothing.

### The defect an outsider found is now a check that can fail (2026-11-19)

- External node 001 (Wang Guigui, Debian 13, uid 1001, no `pip install`, README
  commands verbatim) ran `cross_check.py` on `8a95747` and got exit 1: two rows
  on `fixture:duplicated` disagreed (S4 `FAIL` vs `PASS`, S5 `INCONCLUSIVE` vs
  `FAIL`). He then re-ran on `343d906` on his own initiative and got 0 mismatches.
- `tools/external_node_regression.py` re-runs that comparison and fails if the
  two implementations ever disagree on `fixture:duplicated` again. The exit code
  of `cross_check.py` is deliberately not the signal: it was 0 after the fix and
  1 before, and this check has to accept the first and refuse the second.
- Ninth item in `tools/run_all_evidence.py`; `--online` is now
  `9 ok, 0 failed, 0 skipped, 22.8 s`, and the dashboard carries nine rows.
- `tests/test_external_node_regression.py` (2 cases): the parser recognises the
  exact line shape from his report, and the limit ("this does not establish that
  his run is reproducible today") travels with the claim.
- `docs/external-review/RE-RUN-REQUEST.md`: draft, unsent. Asks the same operator
  to run today's `main` on the same host - first run found the defect, second
  confirms the repair, which makes a verification line rather than a second node.
- No claim about being stronger, better, or first appears in any of this.

### The suite size is counted in one place (2026-11-19)

- Eight documents carried the literal test count. Every parallel branch rewrote
  the same eight lines, so every pull request arrived in conflict; this round
  spent four rebases on it before the cause was obvious.
- `README.md`, `README.en.md`, `AGENTS.md`, `docs/COMPOSITION-VERIFIER.md`,
  `docs/CONFORMANCE.md`, `docs/ECOSYSTEM-MAP.md`, `docs/INTEROP-MATRIX.md` and
  `docs/ONE-COMMAND-AUDIT.md` now cite `docs/EVIDENCE-INDEX.md` instead of
  typing the count.
- `tools/build_evidence_index.py` prints what it measured (`641 个用例`); a
  number a generator counts is a number nobody has to retype.
- `tools/check_doc_facts.py` reports a typed count anywhere in `TARGETS` as a
  mismatch even when the number is right: "cite docs/EVIDENCE-INDEX.md instead
  of typing the count".
- `tests/test_doc_facts_cite.py` (2 cases): a correct-but-typed count fails, and
  the index carries the measured number.

### The signature primitive gets a third-party referee (2026-11-19)

- `tools/external_crypto_check.py`: `uibc_core/ed25519.py` is pure Python, so
  verifying our own seals with it is self-consistent even if it were wrong.
  The check verifies the same facts with `cryptography` (OpenSSL): `06` ok/ok and
  `36` fail/fail, agreeing package by package, plus a negative probe - one byte
  changed in the payload must be refused by the third party.
- Eighth item in `tools/run_all_evidence.py`: `--online` runs eight checks
  (`8 ok, 0 failed, 0 skipped, 20.5 s`); the dashboard regenerates with eight rows.
- Limit stated in the tool and in `docs/PAPER-EVIDENCE.md` row 8: RFC 8785
  canonicalisation still uses this repository's JCS implementation and no
  third-party JCS library is installed here, so that layer is not cross-checked.

### The recheck, the adoption note, and a test that exhausted the inode table (2026-11-19)

- `docs/LANDSCAPE-2026-11.md` gains a dated recheck. On specification and
  ecosystem the gap widened: `-05` is 61 pages with seven IANA registry requests;
  `draft-pidlisnyi-aps-04` ships 17 repositories in four languages and two hosted
  services; `draft-munoz-scitt-permit-profile-01` is a third independent author.
- The same recheck finds adoption at zero **across the field**: `arXiv:2606.04193`
  says it in its own words. An adoption count is not a competitive metric -
  nobody leads it, including the largest draft.
- `docs/ADOPTION-MEASUREMENT.md`: the four-bucket method published as something
  copyable, its four limits stated, the UIBC/UPnP name collision recorded, and a
  message draft marked **draft, unsent**.
- `tests/test_verify_js.py::cases_root()` unpacked the archive **once per call**.
  Measured 2026-11-19: `/tmp` held 1,387 `uibc-js-cases-*` directories at 449
  inodes each; the machine's inode table hit 100% (655,360/655,360) and every
  later test failed with "No usable temporary directory". Now one extraction per
  process, removed at exit, with two regression tests; a full run leaves zero
  such directories.
- `tools/check_citations.py` gains four references; the three IETF ones resolve
  at 200.

### v0.4.0 tagged, and the suite is downloadable without an account (2026-11-19)

- Tag `v0.4.0` on the commit that carries the PyPI bytes; release
  `uibc-core 0.4.0` with `uibc-conformance-0.4.0.zip` (114,576 B, sha256
  `9a1ca72f...`) as an asset - a branch moves, an asset does not.
- The stranger's path was exercised rather than assumed: the asset was
  downloaded, its hash compared with the tree, then run against a verifier
  invoked only through the documented CLI contract - `strict 36/36, refused 30/36`.
- `docs/UPSTREAM-SUBMISSION-PLAN.md` now marks steps 1 and 2 done and still says
  steps 3 and 4 are unsent.

### The suite is now addressed to strangers (2026-11-19)

- **`docs/CONTRIBUTION-FALSIFIABILITY.md`**: the 36-package suite stated as an
  offer to any agent-evidence verifier - the CLI contract, the accept half that
  stops a refuse-everything verifier scoring full marks, the two current results,
  and the four limits including the one this document exists to invite someone
  to close.
- **`tools/run_conformance.py --name`**: a third party's result can carry its
  own implementation label instead of ours.

### Adoption is a measurement, not an adjective (2026-11-19)

- **`tools/check_adoption.py`**: asks four parties we do not run - another
  repository, another codebase, a standards body, the nearest SCITT profile.
  All four currently return zero; a non-zero bucket exits 1 so nobody can quietly
  start claiming more.
- **`docs/LANDSCAPE-2026-11.md`**: what the nearest project actually has
  (`draft-mih-scitt-agent-action-capsule-05`, an IETF 126 interop report, two
  PyPI packages, four framework adapters) against what we have (nothing in that
  column). It says the number plainly: not ahead, behind. Then three routes that
  could move adoption off zero, ranked by cost.

### One command, seven checks, one exit code (2026-11-19)

- **`tools/run_all_evidence.py`**: runs the seven things this repository claims,
  offline by default, `--online` for the three that need Zenodo, PyPI, GitHub and
  Software Heritage. 16.3 s, `VERDICT: OK`, exit 0.
- **`docs/EVIDENCE-DASHBOARD.svg`**: the same seven, as a picture, generated by
  `--svg` so it cannot disagree with the run.
- **`docs/PAPER-EVIDENCE.md`**: claim -> command -> measured value -> what it
  cannot support. Including the three limits that would be dishonest to omit.

### The 0.4.0 bytes, pinned and checked across three sources (2026-11-19)

- **`tools/pin_release.py`**: asks PyPI what it serves, downloads both artefacts,
  recomputes SHA-256, and writes `anchors/pins/uibc-core-0.4.0.sha256` in plain
  `sha256sum` format. 1.457 s, both artefacts matched.
- **`tools/check_pins.py`**: the release asset, the index, and the download must
  all agree - any two agreeing is not enough. 2.229 s, `VERDICT: OK`.
- **Release `release-pins-0.4.0`**: the pin published on a channel PyPI cannot
  rewrite.
- **0.4.0 itself** was published by the parallel line on 2026-11-18T17:19Z;
  this entry pins it, it does not claim to have shipped it.

### The anchor moves to a channel the package cannot reach (2026-11-19)

- **Release `anchor-001`**: the same `anchor.json`, published as a downloadable
  asset, so editing the package can no longer edit the anchor in one commit.
- **`tools/check_channel.py`**: takes the anchor from the release and the
  package from the repository, reassembles them, and asks the verifier whether
  they still belong together. 1.383 s, `VERDICT: OK`.
- **`docs/ANCHOR-CHANNEL.md`**: the four channels considered and why this one,
  including what it does not buy (same platform, same account).

### The first anchor inside the repository (2026-11-19)

- **`anchors/001/`**: `seq 1`, a new key, `checkpoint_head sha256:2935c3f4…`.
  The package is the demo fixture, so the head is the number the demo pages
  already print; the key is not the demo key, which is public and must never
  sign a publication.
- **`tests/test_published_anchor.py`**: five offline checks in CI - well-formed,
  ANCHORED, chain accepts it, the JavaScript implementation agrees, and a
  one-byte edit to an evidence file makes S4, S8 and S9 fire.
- **`docs/FIRST-ANCHOR.md`** and **`anchors/README.md`**: what it is, what it
  is not, and how to withdraw it. The anchor and the package share one channel,
  which proves the mechanism and not yet the separation; that needs a channel
  decision, not a commit.

### Three witnesses of the artefact, re-checked (2026-11-19)

- **`tools/check_witnesses.py`**: asks Zenodo, Software Heritage and Sigstore
  Rekor, live, whether what they hold is what we cite. 6 s, exit 0 only if every
  digest matches. Both digests (Rekor SHA-256, Zenodo md5) equal the file in
  `dist/`.
- **`docs/WITNESSES.md`**: what each one proves and does not - witness of the
  artefact, never adoption of the format.
- **`docs/IMPLEMENTATION-STATUS.md`**: a new section 0 separates the two
  numbers. The previous page reported "zero external evidence"; that was a
  counting error, and hiding a DOI that already exists is worse than having none.
- **Not in CI, on purpose**: a third party's outage should not turn our CI red.

### One command, one stranger, both implementations (2026-11-19)

- **`tools/verify-js/chain.mjs`**: the anchor line judged with node:crypto, no
  shared code with `anchor_chain.py`. Five scenarios frozen as *agreement*:
  sound line, gap, replay, rewritten predecessor, withheld anchor (STALE).
- **`tools/outsider_chain_audit.py`**: one command that builds two bundles,
  links them, and answers four questions with both implementations in a
  stripped environment - 0.877 s end to end, exit 0 only on VERDICT OK.
- **Deliberate duplication, stated**: the six lines of JCS are repeated rather
  than shared; a shared helper is one more thing that can drift, and the rule is
  tiny.
- **What it does not prove**: the line is not real. No `anchors/` directory,
  no publication - `docs/IMPLEMENTATION-STATUS.md` still reads zero.

### Anchors that name their predecessor (2026-11-19)

- **`anchor.json` gains `seq` and `prev_anchor_digest`.** A single anchor cannot
  distinguish "current" from "yesterday's, still perfectly self-consistent"; a
  line of anchors that each name the digest before them can.
- **`tools/anchor_chain.py`** judges a directory of anchors: gap, replayed
  position, rewritten predecessor, and a first anchor claiming a predecessor are
  all CHAIN BROKEN; a chain shorter than what the caller already knows is
  **STALE** (exit 5), because "absent" and "withheld" are the same danger.
- **`make_release_bundle.py --prev-anchor`** fills `seq+1` and the predecessor
  digest; **`anchor_check.py --prev`** refuses a rollback by comparing the two.
- **Eight frozen scenarios** in `tests/test_anchor_chain.py`.
- **What it cannot do, stated:** withholding cannot be countered by arithmetic
  here - only by where the anchors are published - and seq 1 has no way to
  prove itself current without an outside record.
- **No real chain exists yet**; `docs/IMPLEMENTATION-STATUS.md` still reads zero.

### The publisher check, done twice (2026-11-19)

- **`tools/verify-js/anchor.mjs`**: the anchor verdict with node:crypto and
  `verify.mjs` - no shared code with `anchor_check.py`, no call into it. Seal
  verified under the anchor's key, `checkpoint_head` compared via
  `--expect-head`, exit 0 only for ANCHORED.
- **The Node path refuses to judge the RFC 3161 block** and says so
  (`timestamp: not judged here`) rather than borrowing the other
  implementation's answer.
- **Four frozen scenarios** (`tests/test_anchor_second_impl.py`): baseline
  ANCHORED on both; a zeroed head, a swapped key and a missing anchor all
  refused by both. Exit-code conventions differ deliberately; the verdict word
  is what gets frozen.
- **`docs/ANCHOR-SECOND-IMPL.md`** states what agreement does not buy: both
  read the same bytes, and no external anchor exists yet.

### A timestamp inside the anchor (2026-11-19)

- **`anchor.json` gains an optional `tsa` block**: an RFC 3161 token plus the CA
  bundle it is checked against, so a stranger can date the anchor offline.
- **Two cover modes, and the difference is printed rather than smoothed over:**
  `covers="anchor_digest"` proves *this claim existed at that time* (token over
  JCS of agent_id/key_id/pubkey/head); `covers="file"` proves some bytes existed
  and is reported as `unbound`, because it dates a publication, not the claim.
- **Four refusals, all tested:** token over other bytes, token without a CA
  bundle ("an unchecked timestamp is not a timestamp"), an unknown cover mode,
  and `anchor_digest` mode given a token that covers something else.
- **The positive path is a real FreeTSA signature** (`tests/fixtures/anchor/
  freetsa.tsr`, 2026-11-17T08:11:35Z), verified offline against the shipped CA -
  a TSA we do not control on bytes we did not design. It covers a release-status
  file, so it exercises `covers=file`; the `anchor_digest` path has full negative
  coverage and needs a live stamp for a positive one.
- **`make_release_bundle.py`** prints the `anchor_digest` to stamp and accepts
  `--tsa-token/--tsa-cabundle` to attach it. A live stamp is a network call to a
  third party, so CI does not perform one.
- **`docs/TIMESTAMP-IN-ANCHOR.md`** states the remaining status plainly: no
  published anchor carries a timestamp yet.


### One file, no install (2026-11-19)

- **`tools/build_zipapp.py`** builds `dist/uibc.pyz`: the verifier, the CLI and
  the anchor check in one standard-library file. `verify`, `explain` and `anchor`
  work with no pip, no network and no checkout.
- **`uibc_core/__init__.py`** reads its own modules through the archive when the
  package sits inside a zipapp, so `SPEC_ID` stays equal to the checkout it was
  built from. A packaged verifier that reported a different provenance than its
  source would be reporting the packaging.
- **`tests/test_zipapp.py`** runs the zipapp from an empty directory with
  `PYTHONPATH` stripped: verify works, `spec_id` matches, `anchor` returns
  ANCHORED on a publisher bundle and exit 1 on a bundle with one byte changed.
- **`docs/ZERO-INSTALL.md`** also records what this does not solve: we build the
  zipapp, it carries no anchor, and it is not signed. It is a different point on
  the convenience axis than a hosted endpoint, not a better one everywhere.


### Anchoring the publisher (2026-11-19)

- **`tools/make_release_bundle.py`**: a publisher bundle = the sealed package plus
  `anchor.json` (public key, key_id, checkpoint head). The head goes into the
  manifest *before* signing - a signed manifest edited afterwards is exactly the
  forgery that row A catches and row B repairs.
- **`tools/anchor_check.py`**: the one command a stranger runs.
  `VERDICT: ANCHORED` only when the signature matches the anchor's key *and* the
  state matches the anchor's head; `NOT ANCHORED` when verification fell back to
  a key the package supplied; refuses to run without an anchor file, because an
  anchor read out of the bundle is the bundle vouching for itself.
- **Measured contrast, now a test:** a repaired, re-signed forgery (row C of
  `docs/FORGERY-ENVELOPE.md`) still verifies `PASS, unanchored` on its own, and
  fails S6 the moment the publisher's anchor is applied. The anchor is the
  only thing that changes the answer, which is why it has to travel separately.
- **`docs/PUBLISHER-IDENTITY.md`**: the five-step release procedure, why the
  key and the head must leave through a channel the package cannot reach, and
  the three things this does not do. Status stated plainly: no release in this
  repository has published an anchor, so every verdict here today is at best
  `PASS, unanchored`.
- **`tests/test_anchor_check.py`** freezes: own bundle anchored; wrong head
  refused (S9); wrong pinned key refused (S6); forgery refused against a real
  anchor while still clean without one; anchor without a key refused.


### A forgery that agrees with itself (2026-11-19)

- **`tools/composed_forgery.py`**: every previous audit measures a *change this
  project can see*. This one performs the attack: rewrite one evidence file, then
  repair the content hash, the evidence root, the index digest and the checkpoint
  head - all of them arithmetic on bytes the attacker owns.
- **Six attacks, measured.** Undeclared rewrite -> FAIL (S4). Repaired rewrite ->
  INCONCLUSIVE (the owner's seal cannot be checked). Repaired and re-signed with
  a key of the attacker's own -> **PASS, `unanchored`**. Same with the publisher's
  key pinned -> FAIL (S6). Same with a published head pinned -> FAIL (S9).
  Seal deleted -> INCONCLUSIVE, never better.
- **The point is row three**, and it is written into the tests rather than the
  pitch: a stranger with no publisher key produces a clean verdict, and the
  verdict says `unanchored` because that is exactly what it can support. PASS
  there means *this key signed these bytes*, not *the publisher wrote them*.
- **`docs/FORGERY-ENVELOPE.md`** prints the six rows, names why each one stops
  where it does, and lists the three things that actually close the gap:
  publish the key (`--pubkey`), publish the head (`--expect-head`), anchor the
  head to an external timestamp or receipt.
- **`tests/test_composed_forgery.py`** freezes all six outcomes, row three
  included, so the boundary cannot drift into a stronger claim later.


### Two defects at once (2026-11-19)

- **`tools/check_combinations.py`**: every other audit here asks about one
  change. This asks about two, which is the question a composed forgery poses -
  a second defect that supplies exactly the consistency the first one broke.
  Fourteen independent mutations, each caught alone; then all 91 pairs and all
  364 triples.
- **Measured: 91 of 91 pairs and 364 of 364 triples fail somewhere.** Zero
  combinations are silent, and zero show the cancelled pattern (both halves
  caught alone, the combination caught nowhere). Under a second, so it is a CI
  step and a test, not a ceremony.
- **The probe corrected itself once:** the undeclared file first went into
  `evidence/files/`, where the format deliberately keeps structural members and
  resolves each by its own check, so nothing moved. The same mutation at the
  package root - where a note that contradicts the evidence has no owner - made
  S1 fail at once. Same defect, two positions, two correct verdicts.
- **`docs/COMBINATIONS.md`** carries the matrix and states the limit plainly:
  three at a time is not "any number", and the family is single-field defects,
  not a chained forgery.


### Two identifier fields that identified nothing (2026-11-19)

- **`evidence_id` was read by no check** for presence or uniqueness. Two entries
  could share an id, or one could carry none, and S4 still called the evidence
  intact - the index is read by position everywhere, so identity was never
  needed. `S4` now requires a non-empty, unique `evidence_id` per entry, in
  Python and JavaScript (F-009).
- **A gap stated is not a gap closed.** `docs/FIELD-COVERAGE.md` had said
  "duplicates are not checked - stated rather than implied". That was honest
  about the hole and still left it open; this closes it, and the document says
  which mutations the new check does and does not catch.
- **The lesson worth keeping:** a field silent to a *changed* value is not
  silent to a *repeated* or *absent* one. For identifiers, the interesting
  mutation breaks identity rather than alters it - which is exactly what a
  value-swapping probe cannot see.
- **One rule attempted and withdrawn in the same PR:** `identity.status` was
  compared against the state the lifecycle reaches, and the clean fixture failed
  - `REGISTERED` against a chain that ends `ACTIVATED` - because the two fields
  describe different things. Withdrawn rather than re-tuned until green; the gap
  stays listed in `docs/FIELD-COVERAGE.md` as a known gap.


### Every field, and who notices when you change it (2026-11-19)

- **`tools/check_field_coverage.py`** asks the F-007 question by measurement:
  for each of the 59 leaf fields a package writes, replace the value with a
  different one of the same shape, run verify, and record every check whose
  result moved - in either direction, not only to FAIL. 36 alterations move
  something; 23 move nothing.
- **The 23 are not a list of holes, they are a list of reasons**, and every one
  is written down: descriptive fields (schema tag, version, media type, note),
  unreferenced values (the chain's last event id, evidence ids, whose uniqueness
  is not checked - stated rather than implied), undecidable ones (per-event
  signatures the format defines no payload for; an HMAC seal whose secret the
  verifier does not hold, where INCONCLUSIVE is the correct answer), and two
  enums nothing validates yet.
- **One real hole, fixed:** `payload_hash` was written by every lifecycle event
  and read by nothing - replace the `null` with any string and every check said
  what it said before (F-008). `S12` now requires 64 lowercase hex when the field
  is declared, in both implementations. This checks the shape of the claim, not
  its correspondence to a payload the package does not ship.
- **Frozen gate:** `tests/test_field_coverage.py` fails if a field becomes
  silent without a reason on record, and also fails if a listed one stops being
  silent (both directions, so the document cannot quietly rot).
- **`docs/FIELD-COVERAGE.md`** carries the full 59-row matrix.


### A field that existed and nobody read (2026-11-19)

- **Second shapes for the five single-sample checks.** Writing them found a
  defect instead of a confirmation. Changing `lifecycle.events[0].agent_id`
  to another agent produced verdict `INCONCLUSIVE` with **S2 PASS and S3 PASS**:
  the identity check compared `identity.json` with `manifest.json` and never
  read the `agent_id` the events themselves carry, so a package could attribute
  its whole lifecycle to somebody else's agent and still be called consistent.
- **S2 now reads it**, in Python and in the JavaScript implementation, and
  reports the event id and both agent ids. The forged package fails S2 and only
  S2 (S3 stays PASS, so the report is not merely "something is wrong").
- **`failure_corpus/F-007.json`** records the finding; regression test
  `tests/test_identity_in_lifecycle.py` asserts both directions.
- **Matrix after the fix:** S1, S2, S3, S11 each have two independent shapes;
  S7 keeps one, because it only runs when the package declares an index
  metadata digest and the fixture does not — a package that makes no claim
  cannot be caught lying about it.
- **529 tests green** (2 skipped), `check_doc_facts` 0 mismatches, second
  implementation agrees on 36/36 cases with 30 named.


### Every check, and something that breaks it (2026-11-19)

- **`tools/check_falsifiability.py`** asks what a verifier project rarely asks
  itself: for each of the nineteen checks, is there a published artefact that
  makes it say FAIL? It collects the answer from the thirty-six exported
  conformance cases (seventeen checks) and from `tools/outsider_audit.py`
  (S16: a real FreeTSA token and four mutations; S9: a pinned head and a
  rollback only the pin can see).
- **Measured: 19 of 19, zero holes.** The tool exits non-zero if that stops
  being true, and CI runs it in the second-implementation job, after the suite
  is exported.
- **`docs/FALSIFIABILITY.md`** records the matrix and the uneven column: five
  checks (S1, S2, S3, S7, S11) rest on a single artefact, which proves they
  are not decoration but not that they catch every shape of forgery.

### Three optimisations on 20,000 files, all reverted (2026-11-19)

- **Profiled the 1.1 s** it takes to verify 20,000 entries: S12 semantics 0.354 s,
  S11 byte scan 0.278 s (0.117 of it the depth walk), JCS canonicalisation 0.154 s,
  SHA-256 of the evidence 0.152 s. Hashing all 20,003 files on its own is 0.170 s
  (8.5 us a file), so I/O is not the bottleneck and never was.
- **Caching `realpath` per directory:** 1.104 s -> 1.093 s, 1%. The OS already
  caches those lookups; the profile was showing time the workload does not pay twice.
- **Stripping string literals with a regex before the depth scan:** 1.146 s. Two
  passes over ten megabytes cost more than the loop they replace.
- **Skipping `fromisoformat` for clearly-past timestamps:** rejected before
  writing it - it only fires on old evidence, and honest benchmarks are near now.
- **All three reverted.** `verify.py` is unchanged; the containment test stays
  one step. `docs/PERF-LOG.md` records the attempts and the floor: 54 us per
  entry, nineteen checks, 60 MiB at 20,000.

### The sixteen tests that were skipping (2026-11-19)

- **Audited `OK (skipped=16)`.** Fifteen of the sixteen were skipping for one
  reason: `.[verify]` does not carry `opentimestamps-client`, `langchain-core`,
  `coincurve`, `pynostr` or `agent-action-capsule`. CI installs the same extra,
  so the interop check against the peer, the live-LangChain measurement, the OTS
  proof check and both Nostr anchors had **never run in CI**. They were in the
  suite, counted in the total, and executed nowhere.
- **They all pass once installed** (`527 OK (skipped=2)`, 42.4 s). Nothing in
  the tests needed fixing, which is the finding: the code was right and the
  gate was hollow.
- **New extra `interop`**, and a new CI job `test-with-extras` that runs the
  full suite with it and then fails on any skip whose reason contains
  "not installed". Green can no longer mean "the hard half was skipped".
- **`docs/SKIPPED.md`** records the list, the categories, and the two skips that
  remain (both deliberate).
- **The new gate caught a second category on its first run:** five
  `test_aee_rail.py` tests were skipping on "agent_evidence_vectors corpus not
  installed" — the rail that reads somebody else's conformance corpus had never
  run in CI either. `conformance` existed as an extra; no job installed it.
  `test-with-extras` now installs `.[verify,interop,conformance]`.

### The neighbourhood, surveyed rather than admired (2026-11-19)

- **`docs/PEER-SURVEY.md` + `docs/PEERS.json`**: six neighbouring projects measured
  from one PyPI JSON and one GitHub REST request each, with no figure quoted from
  a README. Three are the same problem answered differently; three are adjacent
  infrastructure and are used as a maturity bar, not as opponents.
- **The honest split:** last of the seven on distribution (4 releases against
  23-78, 11 stars against 2-1,056) and first, by a wide margin, on
  re-checkability (second implementation, CI agreement assertion at 36/36,
  one-command stranger audit, hostile-input suite, public conformance corpus,
  cost measured to 20,000 evidence files). The second implementation is the
  strongest asset and, by the peer's own RFC 7942 rule, not independence.
- The page states what this changes: the next gain is not another check, it is
  the first row in the adoption table.

### Scale, and a semantic disagreement between the two implementations (2026-11-19)

- **`docs/SCALE.md` + `docs/SCALE.json` + `docs/SCALE.svg`**: verification cost
  measured at 100 / 1,000 / 5,000 / 20,000 evidence files. Python: 0.007 / 0.055 /
  0.282 / 1.104 s, 23.6 / 25.1 / 31.2 / 60.3 MiB peak. Linear at about 55 us and
  1.9 KiB per file.
- **Found by the scale run:** the JavaScript verifier reported **FAIL** for an
  unsigned package where Python reported **INCONCLUSIVE**, both on the same bytes.  The
  absence of a signature is a missing attestation, not a violation; three-valued
  adjudication is this project's claim, and the second implementation was
  contradicting it in the one place the 36/36 conformance agreement never looked,
  because every conformance case carries some seal.
- **Fixed** in `tools/verify-js/verify.mjs`, with a regression test pinning both
  implementations to one answer: `test_an_unsigned_package_is_inconclusive_in_both_languages`.
- Also recorded: S12 refused a first synthetic build whose `created_at` was eight
  hours in the future (`26306 s in the future`) - an unplanned demonstration that
  the check fires.
- `docs/COMPETITORS.md` keeps the missing item: no same-size comparison against the
  peer has been run, because the package formats differ and that would compare
  two different kinds of work.

### 0.4.0 dry run: the package now checks itself (2026-11-19)

- **The sdist could not run its own tests.** First build collected 290 of 526
  tests and produced 6 failures + 97 errors, all of them missing fixtures and
  tools. Fixed in three measured passes (290 -> 475 -> 482 -> 526) by grafting
  every top-level directory instead of guessing which ones tests read.
- **`MANIFEST.in`** now carries everything the suite reads, with the
  measurements and the reasoning written into the file.
- **Wheel verified:** `pip install` of the built 0.4.0 wheel reports 0.4.0 and
  the same eight checks as `main` on the clean package, including S11 and S12
  that 0.3.3 lacked.
- **CI guard:** a new `sdist-self-check` job builds an sdist and runs the suite
  from the unpacked archive, so a directory missing from `MANIFEST.in` fails on
  the pull request rather than in a stranger's hands.
- **`docs/RELEASE-DRY-RUN.md`** records the whole run with commands and timings.

### A stranger's ten minutes, measured (2026-11-19)

- **`docs/STRANGER-TRIAL.md`** records a first run in a directory that had never
  seen this project: clone in 2.3 s, `tools/outsider_audit.py` in 0.3 s, `VERDICT:
  OK` — two commands, no credentials, no dependencies.
- **The same trial found the sentence that stops adoption.** `pip install
  uibc-core` gives 0.3.3, which reports **six** checks on the clean package;
  `main` is 0.4.0 and reports **eight**. The code is better than the package,
  and the package is what a stranger gets.
- **README now states the three version numbers** (`0.4.0` unreleased / `0.3.3`
  on PyPI / `0.2.1` archived) and which one an installer actually receives, with
  a link to the measurement. The previous line called 0.3.3 "the current
  implementation", which stopped being true when 0.4.0 work began.

### Adoption, measured the peer's own way (2026-11-18)

- **`docs/COMPETITORS.md` gains an adoption table**, each merged claim checked
  against GitHub rather than taken from the peer's page: a contribution merged
  into the IETF SCITT working group's shared repository, a third-party product
  shipping their verifier, an independent draft building on theirs, a public log
  with 15134 entries. Ours: zero rows.
- **`docs/IMPLEMENTATION-STATUS.md`** records that in the RFC 7942 four-bucket
  format they use. All four buckets are empty, and the page says so in their
  words rather than in ours.
- **`docs/UPSTREAM-SUBMISSION-PLAN.md`** lists what each external route would
  cost and in what order they have to happen. Nothing in it has been sent.
- The distinction this round makes explicit: a second implementation written
  here is *internal* evidence, however independent it is in code. Only someone
  else running it is external evidence.

### The comparison now re-checks itself (2026-11-18)

- **`tools/check_competitors.py`** re-fetches what a stranger can fetch (PyPI
  JSON, GitHub repo record) for both projects, diffs it against
  `docs/COMPETITORS.json`, and exits non-zero when the world has moved. An
  endpoint that fails to answer is recorded as unmeasured, not estimated.
- **`docs/COMPETITORS.svg`**, built by `tools/build_competitors_svg.py` from the
  recorded baseline, so the picture cannot go stale on its own. Four of its six
  rows point their way; the two that point ours are the two a test count cannot
  buy.
- **`tests/test_competitors.py`** holds the offline half: the baseline is
  complete, and the picture states the same numbers. The network half is
  deliberately not in CI - a flaky gate teaches people to ignore gates.

### A depth ceiling, and a measured peer (2026-11-18)

- **Nesting ceiling, both implementations.** 4000 levels of `[` used to end in a
  stack exhaustion reported as S0 - "the verifier broke", a statement about us
  and not about the input. `MAX_NESTING = 512`, counted outside string literals,
  refuses it as S11. Taken from `agent-action-capsule`, which refuses at 128 with
  a message naming the limit.
- **A manifest that parses as an array** used to reach `.get()` on the Python
  side and raise `AttributeError`, again landing on S0. S1 now reports it.
- **Both sides stop when the bytes never became JSON**: invalid UTF-8, a repeated
  member name, a document past the ceiling, unparseable bytes. Nothing downstream
  is claimed about bytes nobody read.
- **`docs/COMPETITORS.md`** measures `agent-action-capsule` 0.17.0 and this
  project on the same day, with the command for each number, and states plainly
  where this project is behind (specification standing, release cadence, surface
  area, test count) as well as ahead (a second implementation, gated in CI).

### Hostile input: ten cases, ten verdicts, no crashes (2026-11-18)

- **`tools/redteam_robustness.py`** builds ten packages that are not packages:
  not JSON, an array where an object belongs, duplicate member names, a bare
  `NaN`, 4000 levels of nesting, invalid UTF-8, a path that climbs out of the
  package, a symlink to the host, an empty directory, an 8 MB manifest. All
  ten are answered by both implementations and refused by both.
- **A real hole, closed:** Python's `json` module accepts `NaN` by default.
  A manifest carrying `"remark":NaN` used to parse, pass every element check,
  and come out **INCONCLUSIVE** - an honest-looking answer about bytes that
  are not JSON. S11 now refuses it, on both sides: Python via
  `parse_constant`, JavaScript via `JSON.parse` inside S11.
- **S11 moved first in the JavaScript verifier, with an early return.** Bytes
  that are not JSON cannot be judged by any later check; falling through
  reported S0 ("the verifier broke") and hid the check that had the answer.
- `docs/ROBUSTNESS.md` records the table and explains why the two verdict lists
  differ on early failures without being inconsistent.

### The two implementations now agree on every package (2026-11-18)

- **S3 in JavaScript**, both families of rules: the L1-L7 state machine and the
  L8-L12 semantic layer. Coverage 18 of 19; the only check absent is S0, which
  exists only when the verifier itself throws.
- **`agree_with_python: 36 of 36`.** The cross-implementation check no longer
  asks only "does it name an expected check" - the same set of failing checks
  now comes out on every package. It was five apart.
- **A hole found in the Python verifier by the JavaScript one.**
  `manifest.evidence_count` was never compared with the number of index entries,
  so a package declaring two entries and shipping one passed. Fixed.
- **One root cause scored twice.** The JavaScript verifier derived the evidence
  root from hashes S4 had just shown to be wrong, reporting S5 as a second
  failure. S5 is now INCONCLUSIVE when S4 fails, matching Python: it is the
  same finding, not a second one.
- A test that had been naming a case directory that no longer exists
  (`09-edit-the-evidence-root`; the case is `10-...`) was corrected - it had
  been passing against a stale unpacked fixture rather than the shipped suite.

### The second implementation verifies a stranger's timestamp (2026-11-18)

- **S16 in JavaScript, with no dependency and no shared code.** `tools/verify-js/rfc3161.mjs`
  reads an RFC 3161 token with a minimal DER reader built from `node:crypto` alone, checks
  the CMS signature over `signedAttrs` (encoded as `SET OF`, not `SEQUENCE` — the tag that
  catches naive implementations), locates the ESS `signingCertificate` certHash by walking
  the subtree, and proves the signing certificate was issued by a supplied CA and was valid
  at its stamping time. A real Free TSA token for the head in `tests/fixtures/anchor/`
  verifies: `stamped 20261117081135Z, TSA O=Free TSA`.
- **This is the one witness the project cannot mint.** Every other check is witnessed by
  parties we choose: our tree, our head, our pin. A token is dated by somebody else's key,
  and now two implementations built from the spec — with no shared code — reach the same
  verdict on it, in both the accept and the refuse direction.
- **Red team, seven of seven:** the token as received is accepted; a flipped signature bit,
  a wrong anchored digest, a CA that did not issue it, no CA at all, one mutated digit inside
  a signed attribute, and a truncated token are each refused with a distinct reason.
- **S9 in JavaScript.** `--expect-head <head>` supplies the observation made outside the
  package and compares it with the checkpoint state. The pin is never read from the package;
  without it S9 does not appear, because an unchecked rollback must not look like a pass.
- `node tools/verify-js/rfc3161.mjs <token.tsr> <digest-hex> <ca.pem>` is a standalone entry
  point: anyone with Node can reproduce the token verdict without installing anything.
- **Coverage: seventeen of nineteen checks** in the second implementation; `--strict` and
  lenient modes now agree with the Python verifier's defaults.

### Added

- **CI now fails when the second implementation drifts.** `tools/assert_second_impl.py`
  asserts that every package the suite accepts is accepted, every package it
  refuses fails for a reason one of its expected checks names, and no package
  expects a check the JavaScript side does not carry. Verified by breaking it
  on purpose: with S15 forced to pass it names the four anchor packages and
  exits 1; with S15 removed from the covered set it does the same. The new
  `second-implementation` job runs it on every push and pull request. Set
  equality is not required, because the two implementations legitimately
  differ on five packages and forcing equality would make one of them lie.
- **The gate was tested against itself, in the pipeline.** Pull request #134
  removed `S15` from `COVERED` while four packages still expected it: the
  `second-implementation` job failed, `mergeable_state` stayed `blocked` for
  thirty consecutive samples, and the pull request was closed unmerged. The
  required checks on `main` are now `test (3.13)` and `second-implementation`,
  with `strict` and `enforce_admins` on. Recorded in `docs/NEGATIVE-CONTROL.md`.

### Added

- **The JavaScript verifier covers ten of nineteen checks, up from eight.**
  S14 strict base64: pad bits set, missing padding and stray characters all
  decode permissively, so two decoders can disagree about what was signed.
  Only fields the package itself marks as base64 are examined, so a schema
  that does not use base64 cannot be false-flagged. S10 the closure
  declaration: six components must be present and shaped like digests --
  declaration only, because whether those digests match what actually ran is
  not decidable from a package.
- Both checks are silent on a package that declares neither, exactly as the
  Python verifier is: the correct package's report still shows eight checks,
  not ten.

### Measured

- Python: `strict 36/36   refused 30/36`
- JavaScript: `strict 36/36   refused 30/36`
- Identical FAIL set to Python: 31 of 36; named an expected check: 30 (+6 positives)
- Out of scope: 0 packages -- the JavaScript verifier now agrees on all 36

### Added (S17, S18)

- **The second implementation now agrees with the first on all 36 packages.**
  S17 recomputes `previousReceiptHash` over the JCS of the predecessor's signed
  envelope and insists the first receipt of a chain carries 64 zeros. S18
  resolves every `policy_digest` to the artefact shipped next to it, and rejects
  one a receipt declares that resolves nowhere. A tree answers "was this byte
  changed"; only the linear link answers "is this record the successor of that
  record".
- Fifteen of nineteen checks now have two independent implementations. The
  four without one are S0 and S3 (not modelled as separate checks on this side),
  and S9/S16, which need an observation or a key this checker does not hold.
- Measured honestly: the FAIL *sets* still differ on 5 of 30 vectors -- the
  JavaScript side reports a superset (an edited byte also moves the root,
  S4 and S5). Same verdict, finer diagnosis. `named an expected check` is 30
  of 30.

### Added (S15)

- **The JavaScript verifier resolves anchors.** Four vectors, one code path:
  a corrupt inclusion proof, a leaf hash that is not a digest, 30 February,
  and a root this package cannot recompute. The lesson from the Python side
  carries over: the claimed leaf must be the leaf that actually sits at that
  index, or the proof is being checked against a subject the set does not
  contain at that position. Resolving against our own root proves the anchor
  was built from this package; it does not prove a third party saw it, and an
  anchor naming an external log stays unresolved rather than counted.
- Thirteen of nineteen checks now have two independent implementations. The
  four packages still out of scope are S9 (out-of-band pin) and S16/S17/S18.

### Added (S8)

- **The JavaScript verifier recomputes the package checkpoint.** One value
  committing to the whole state: lifecycle head, evidence root, index metadata
  digest, evidence count. A lifecycle-only head was not enough -- adding
  evidence changes the root but leaves the log untouched, so two different
  states shared one head. Truncation, rollback and post-seal replacement inside
  one package are what this detects. A whole-store rollback still needs an
  observation made elsewhere, which is S9 and stays out of scope.
- Both S8 vectors now fail on S8: a rewritten index with content untouched
  (also S7), and a truncated lifecycle log. Packages without a checkpoint_head
  are not examined, exactly as the Python verifier behaves. Twelve of nineteen.

### Added (S13)

- **The JavaScript verifier recomputes Merkle inclusion proofs (RFC 6962).**
  Leaf = SHA-256(0x00 || data), node = SHA-256(0x01 || l || r), an unbalanced
  tail is promoted rather than duplicated -- duplicating it would let two
  different trees share a root. It checks the declared algorithm, the declared
  size against the leaves it computed, the root, each proof's index against the
  order it recomputed, hex shape, and the path itself. All four S13 vectors
  (replaced root, inflated size, corrupted proof, swapped index) now fail on
  S13 rather than on something incidental. A package with no tree is still not
  penalised: eleven of nineteen covered.

---

## [0.4.1] - 2026-11-18 (the second implementation grows)

### Added

- **The second implementation verifies Ed25519 seals, not just structure.**
  `tools/verify-js/verify.mjs` now checks S6 for asymmetric seals: it re-derives
  the canonical payload (identity + manifest, plus lifecycle when the seal says
  so), builds an Ed25519 public key from the one recorded in the package, and
  verifies the signature with Node's own crypto. Coverage goes from seven checks
  to eight of nineteen. An HMAC seal is reported as INCONCLUSIVE, because it
  cannot be checked without the owner's key -- the verifier says so rather than
  guessing.
- **The suite now contains an asymmetric seal.** Two cases: "a package sealed with
  Ed25519" (must be accepted) and "flip one bit in an Ed25519 signature" (must
  fail S6). Until now every case carried an HMAC seal, so the property the
  project keeps claiming -- *a stranger verifies provenance with no secret* --
  had no vector. The seed is fixed, so the case is reproducible byte for byte.

### Measured

- Python: `strict 36/36   refused 30/36`
- JavaScript: `strict 19/36   refused 30/36`
- Identical FAIL set to Python: 13 of 36; named an expected check: 13 (+6 positives)
- `tests/test_conformance.py` no longer hard-codes "5 positives": the counts are
  read from the manifest, so the next case does not break the tests that guard
  the suite.

## [0.4.0] - 2026-11-18

This is the release that makes the eighteen checks reachable. Everything below
that concerns S7-S18 exists in the tree and in no earlier artifact: the
published `0.3.3` verifier reports six checks on the same package that the tree
reports seventeen on (docs/RELEASE-PARITY.md records the measurement).

### Added

- **Twelve checks beyond `0.3.3`:** S7 index metadata, S8 whole-state
  checkpoint, S9 out-of-band pin, S10 attestation closure, S13 merkle proofs,
  S14 strict base64, S15 anchor resolution, S16 RFC 3161, S17 receipt chain,
  S18 policy artefacts, plus the S0 crash fallback and the S11/S12 strictness
  checks in their current form. `python3 tools/check_release_parity.py` prints
  the three-channel comparison.
- **`tools/outsider_audit.py`** -- five red-team stages over one command, with an
  auditor self-test (path gate + behaviour gate) and `--json` output.
- **`tools/build_evidence_index.py`** -- every check mapped to its tests, its
  red-team cover and its docs, measured by running the audit rather than grepping
  the source (`docs/EVIDENCE-INDEX.md`).
- **`tools/build_checks_reference.py`** -- the eighteen checks with the question
  each answers and an explicit three-way classification of their external basis
  (`docs/CHECKS-REFERENCE.md`).
- **`tools/build_outside_kit.py`** -- a whitelisted 43-file audit kit, runnable
  by someone who will not clone the repository.
- **`tools/serve_verify.py`** -- a verify endpoint that accepts bytes and
  refuses hostile archives.
- **`tools/emit_aac_capsule.py`** -- export to the Agent Action Capsule format,
  recomputing the capsule id under JCS and asking their verifier.
- **`tools/check_citation_scope.py`, `tools/preflight_release.py`** -- the two
  gates that stop a claim from outrunning the artifact.

### Changed

- **`pyproject.toml`:** version 0.4.0; the description no longer carries a
  version number, which had drifted from the field beside it.

### Notes on compatibility

Per this project's own rule, any change to what produces which verdict is a
breaking change. Twelve new checks necessarily change verdicts for packages
carrying the fields they inspect, so 0.4.0 is a major-looking bump under a
0.3.x series rather than a patch.

## [Unreleased]

### Added

- **An independent JavaScript verifier** (`tools/verify-js/verify.mjs`): Node standard library only, no import of `uibc-core`, no npm package. It decides seven of the nineteen checks -- S1, S2, S4, S5, S7 (shape *and* the metadata digest), S11, S12 -- and refuses to pretend about the rest, so it never returns PASS. Measured against the same 34 packages: `strict 16/34 refused 29/34`, with an **identical FAIL set to Python on 10 packages** and the same expected check named on 11. Two implementations built from the spec, sharing no code, agreeing on what is broken and why.
- **`tools/cross_impl_check.py`** prints that comparison case by case, so the boundary is a number rather than a claim.
- **Two defects found by the exercise itself.** (a) The "one more declared evidence file" conformance package wrote its declaration under `files` instead of `entries`, so the file was undeclared while the name claimed otherwise; the case now grows the package through the shipped CLI. (b) The JS metadata-digest comparison caught an exception on an absent member and let a tampered note pass -- an `undefined` that Python writes as `null`. Both were caught only because a second implementation ran the same corpus.
- `tests/test_verify_js.py` (4 tests, skipped when Node is absent): a sound package must be INCONCLUSIVE, a flipped byte must fail S4, an edited root must fail S5, and every extra finding must come from a check the implementation claims to run.

### Added

- **The docs/ pages that describe the present now have to stay true.** `tools/check_doc_facts.py` scanned six top-level files; `docs/CONFORMANCE.md` said 305 tests, `docs/COMPOSITION-VERIFIER.md` said 180, `docs/ECOSYSTEM-MAP.md` and `docs/INTEROP-MATRIX.md` said 0.3.0 with 305 tests, all of them about the current project and all of them wrong. A page joins the check by saying so on its first lines, `<!-- facts: current -->`; the five present-tense pages that do are now scanned along with the six. Pages recording a past run (`REVIEW-LOG.md`, `RUN-RECORD-second-machine-20261118.md`) carry no marker and are left alone, because rewriting a run record's numbers would falsify history rather than correct it.
- **One checker bug fixed on the way.** `"15 red-team cases"` was matched by the `cases` rule against the *conformance package* count, so a correct sentence looked stale. Red-team cases now have their own key, and the generic `cases` rule is gone rather than guessed at.
- `tests/test_doc_facts.py` gained two assertions: a marked page that carries a wrong number must be caught, and an unmarked one must not be scanned.

### Added

- **Five positive vectors in the conformance suite**, so it measures correctness instead of pessimism. Twenty-nine packages had to be refused and nothing had to be accepted, which meant a verifier that refused everything scored 29/29 -- full marks for being useless. Now **29 refused + 5 accepted**: the shipped package untouched, the tree-and-chain / extended-evidence / checkpoint shapes appended correctly, and one case where an extra evidence file is added *and declared in the index* so S1 must not fail. Expected verdicts come from this repo's measured run.
- **The positive cases found a real gap at once.** Archived v0.2.1 refuses all 34, the five correct ones included: it cannot read the newer shapes, so its blanket refusal was hiding a forward-compatibility hole. A property of that older release, made visible by the suite.
- `tests/test_conformance.py` asserts that a verifier refusing everything fails every positive case. Measured: always-PASS 5/34, always-FAIL naming S1 1/34, current 34/34 (refused 29/34). Test count 513 -> 514; `docs/REPRODUCE.md` regenerated so its conformance row reads `strict 34/34 refused 29/34`.

### Added

- **`docs/REPRODUCE.md` and `tools/build_reproduce.py`** -- ten rows: the figure in the paper, the command a reader types, and the output recorded when the generator ran it. Every row has its own reader (JSON field, tail line, or regex) because six of the tools print progress before their figure, and taking the first line reported `{` for three of them. Latency here reads 1.367 ms against the paper's 1.225 ms, and the sheet says so rather than smoothing it: a figure from another host is another measurement.
- **`tests/test_reproduce.py`** -- 5 tests, including one that runs a real claim end to end and one that refuses placeholder output anywhere in the sheet.
- The published test count moved 508 -> 513 across README, README.en, AGENTS and the paper, as `check_doc_facts` requires.

### Fixed

- **The paper's own numbers were wrong in three places.** `paper/paper.md` claimed 122 tests (507 run), "three modules" within 24 files (25), and "zero-dependency (stdlib only)" when `[verify]` pulls in `cryptography` and `asn1crypto`. Rewritten to state the stdlib-only core, the optional extra, the INCONCLUSIVE-on-absence behaviour, 507 tests, and 25 modules. The skipped count is described rather than pinned, because it moves between 16 and 17.
- **`tools/check_doc_facts.py` now covers the paper and module counts.** `paper/paper.md` is a target, and `modules` is a measured fact, so a stale count there fails CI too.

### Fixed

- **The README's test count was 328; the suite runs 507.** Corrected in `README.md`, `README.en.md`, `AGENTS.md`, together with the skipped count (6 -> 16) and the recorded runtime.

### Added

- **`tools/check_doc_facts.py`** -- measures tests, checks, audit attacks, red-team cases and conformance vectors, then reads the documents a reader treats as current and reports every number that disagrees. Dated records under `docs/` are excluded on purpose: they are findings from a moment, and rewriting them would falsify a record rather than correct a claim. `--json` and `--files` supported.
- **`tests/test_doc_facts.py`** -- 4 tests: every fact is measurable, no published number is stale, a planted wrong number must be caught, and the two attack counts (36 audit / 15 red-team) must stay distinguishable. Adding a test without updating the README now turns CI red.

### Added

- **Rate limiting on the verify endpoint.** A token bucket per caller, `--rate`/`--burst`, `429` with `Retry-After`, and the limit advertised on `/health`. `X-Forwarded-For` is ignored unless `--trust-forwarded` is passed, because a bucket keyed on a caller-controlled header is not a bucket. Measured at burst 10: 11 of 320 calls under 16 concurrent clients succeeded, 309 refused.
- **`tools/stress_verify.py`** -- concurrency measurement, unlimited and limited in one run.
- **`deploy/`** -- a Dockerfile and instructions so a stranger can run their own endpoint; the image is untested here (no Docker on this machine) and the README says so.
- **`tests/test_rate_limit.py`** -- 8 tests, including the spoofed-header test.

### Added

- **Conformance suite.** 29 packages, each correct and then broken in exactly one way, with the checks a verifier must report. `tools/run_conformance.py --verify "<cmd>"` runs them against any implementation. Expectations come from the audit's measured run, so the suite cannot drift from the report. Measured: current implementation 29/29; archived v0.2.1 (6 checks) 0/29 while still refusing all 29; a verifier that refuses nothing scores 0. See `conformance/README.md`.
- **`tests/test_conformance.py`** -- 6 tests, including the archive-vs-manifest digest check and the rubber-stamp check.

### Added

- **`--strict` mode for S1.** `verify(pkg, strict=True)` and `uibc verify <pkg> --strict` fail any file under `evidence/` that the index never declared, while exempting the five structural members the format places there (`merkle.json`, `chain.json`, `anchors.json`, `policies.json`, `policies/*`). The default stays lenient, because a tightening that invalidates every existing package is a version change, not a fix. See `docs/STRICT-MODE.md`.
- **`tests/test_strict_mode.py`** -- 5 tests covering lenient, strict, exempt, clean, and the real CLI exit code.

- **`tools/build_thesis_tables.py` -> `docs/THESIS-CH5-TABLES.md`.** The six tables a chapter-5 could cite (checks and their basis, basis distribution, attack incidence summary, the two-implementation comparison, the three-channel coverage, the hot-path latency), each generated from the tools' JSON with a "how to regenerate" line beneath it, and an explicit section listing what the chapter must not claim.
- **`tests/test_thesis_tables.py`** -- 6 tests tying each table to the tool it reads.
### Added

- **`tools/check_matrix.py` -> `docs/CHECK-MATRIX.md` and `docs/CHECK-MATRIX.svg`.** Reads the audit's own JSON and prints which attacks move which checks. Two numbers fall out: 32 of 36 attacks isolate exactly one check, and no check is unreachable. The two attacks that move two checks (an impossible date also trips the lifecycle state machine; rewritten index metadata also moves the checkpoint head) are recorded rather than smoothed over.
- **`tests/test_check_matrix.py`** -- 6 tests holding those two claims.

### Fixed

- **The package reported its own version as 0.3.3 while shipping as 0.4.0.**
  `uibc_core/__init__.py` held a literal that had not moved with
  `pyproject.toml`, so every verification report stamped the wrong version. `tools/version_gate.py` now also reads that literal, making it a fourth
  place the gate compares rather than a fourth place to drift.
- **S15 lost its import during this work** and raised
  `NameError: _mk2 is not defined` on any package carrying an anchor; caught by
  the audit builder's own "a correct package must pass" assertion before it
  reached a commit.
- **S13 raised `IndexError` when an evidence file was deleted.** The declared
  order still listed the missing evidence, so `leaves[i]` ran past the end of
  the list the filesystem actually produced, and the exception was caught by
  the S0 fallback. The verdict was right (FAIL) but the reason was
  `IndexError: list index out of range`, which names neither the check nor the
  file. S13 now reports `proof names evidence 'files/action-log.txt' whose file
  is absent`.

### Added

- **Every check now carries its basis.** `uibc_core/basis.py` holds, for each
  check, whether a draft or RFC states the requirement (`direct`), the
  mechanism is borrowed from one (`related`), or this project defines it with
  nothing to point at (`none`) - and a citation for the first two, an empty
  string for the third. Rendered into every report as
  `checks[].basis = {class, citation, note}`.
- **`uibc explain <pkg>`** -- the same verifier, printed for a person: one line
  per check, then its class and citation, then the failure text. `verify` keeps
  emitting JSON unchanged, because scripts parse that and a citation four
  levels down in a JSON blob is not readable.
- **`tests/test_basis.py`** -- 8 tests: only documented classes carry a
  citation, `none` never does, an unknown id borrows nothing, and the shipped
  report matches the module.

- **`tools/compare_diagnostics.py` → `docs/DIAGNOSTICS.md`.** The same six
  kinds of damage applied to our package and to `agent-action-capsule` 0.17.0,
  printing what each verifier says *after* it says FAIL. On the four attacks
  both formats can express, we reported 13 specific reasons against their 5;
  the other two have no counterpart in their format, and are marked n/a rather
  than scored.
- **`tests/test_diagnostics_compare.py`** -- 5 tests, including one that fails
  on purpose if the documented gap (an uncommitted file under `evidence/` is
  only a note, never a failure) ever changes, so the doc cannot drift from
  reality.

### Not changed, on purpose

An attempt to make S1 fail on any uncommitted file under `evidence/` was
reverted: this format itself keeps the anchor event, the policy artefacts and
the receipt chain there, and the tightening failed a dozen existing packages.
That is a format-version change, not a patch.


### Added

- **Handover worked example (`examples/link3-handover-evidence/`):**
  the Link-3 handbook pack — the receiving-side check of a fictional
  device evidence set, in five runs (approved open PASS / approved
  pinned PASS / report swapped after sealing FAIL / rebuilt and
  re-sealed under a substitute key PASS unpinned / same pack FAIL
  pinned). Rebuilt with the released 0.3.3 so the `pip install`
  path reproduces every verdict; the folder README states the
  coverage=legacy scope of these seals in the verifier's own terms.
  Includes the plain-language verify guide (EN + Chinese) and the
  recorded run transcript.

- **Change-evidence worked example (`examples/link1-change-evidence/`):**
  the Link-1 handbook pack — a fictional device AI model update
  (v1.1 -> v1.2) handed downstream as a sealed four-file evidence set,
  in three states (sealed / evaluation report swapped after sealing /
  submitted unsealed) with verdicts PASS / FAIL (S4 names the swapped
  file) / INCONCLUSIVE and gate decisions ALLOW / DENY / HOLD. Built
  with the released 0.3.3 so the `pip install uibc-core` path
  reproduces every verdict; includes a plain-language verify guide
  (EN + Chinese) and the recorded run transcript.

- **AEE rail (`uibc_core/aee.py`): an external verifier for the
  Adversarial Execution Evidence in-toto predicate v0.7**, so the
  `agent-evidence-vectors` conformance corpus (288 vectors) can run
  against uibc-core: `python3 -m uibc_core.aee <statement.json>` under
  the corpus contract (exit 0 = valid; last stdout line one JSON report
  with verdict / codes / result / tiers; consumer key policy via
  `AEE_SUBSTRATE_KEYS`). GATE 0 well-formedness (strict I-JSON,
  vocabulary and corpus digests, coverage partition), GATE 1
  byte-checkable coverage validity (run-binding derivation v2, kind
  constraints, method cap), the 0.7 statement-level commitments, the
  total result recompute, and GATE 2 evidence tiers against pinned
  substrate keys (strict Ed25519). Stdlib only; the RFC 6962 batch root
  reuses `uibc_core.merkle`. Corpus result at build time: 288/288
  (63 accept / 223 reject / 2 indeterminate), reason parity on all
  rejects. Spot-checks live in `tests/test_aee_rail.py` (skipped when
  the corpus package is not installed).

### Fixed

- **Browser verifier (`verify.html`) brought back to parity with the CLI.**
  The page still implemented the v0.3.0 semantics: its seal payload covered
  identity+manifest only, so every package sealed since v1.1 (seal payload
  identity+manifest+lifecycle) failed S6 in the browser while passing
  `uibc verify`. The page now ports the 0.3.3 verifier check-for-check
  (S1–S18 in the reference report order, including S11 strict serialization,
  S12 semantic strictness, and the conditional S7/S10/S13–S18 surfaces),
  canonicalizes with RFC 8785 JCS like the CLI, accepts the legacy payload
  as `coverage=legacy`, supports a pinned checkpoint head (S9), and embeds
  a sample package built with the current release. A 27-run parity corpus
  ships in `tests/verify_html_parity/`; the page and the CLI agree on every
  check. Declared limit: S16 (RFC 3161 tokens) is INCONCLUSIVE on the page
  by design — the port does not parse DER tokens.

v0.3.0 below is the release cut on 2026-11-12: tag `v0.3.0`, GitHub Release published,
and `uibc-core 0.3.0` uploaded to PyPI on 2026-11-12 (sdist + wheel, same bytes as the CI build —
sha256 listed in `docs/pypi-0.3.0-release.md`). The release-triggered `publish-pypi.yml` run
`43150166821` still fails at the upload step because the trusted-publisher registration is not in
place; that workflow is a convenience path, not the only one.


## [0.3.0] — 2026-11-12


### ⚠️ VERDICT-AFFECTING (breaking in effect)

Per this project's own rule above, this release changes what produces
which verdict, in two connected moves. The full semantics are specified
in `docs/verdict-and-seal-semantics.md`.

**1. Three-valued verdicts.** Through 0.2.x the top-level result was
PASS unless a check FAILed, so an INCONCLUSIVE S6 (seal present but not
checkable in open mode) rode under a PASS. An external review (2026-11)
demonstrated the consequence: a fully self-consistent forgery verified
PASS in open mode. From 0.3.0: any FAIL → FAIL; else any INCONCLUSIVE →
INCONCLUSIVE; else PASS. Exactly three fixture cells changed — clean /
malicious / malicious-keyswap in open mode, PASS → INCONCLUSIVE. No
individual check outcome moved; the forgery is still not *detected*
without a key, it is simply no longer *passed*.

**2. Ed25519 public seals.** The v0.2 notes promised an asymmetric seal
for v0.3, pending a `cryptography` dependency decision. The decision
landed differently: Ed25519 (RFC 8032) is implemented in pure Python on
the standard library, and the project stays zero-dependency. An
Ed25519 seal records its public key in the package, so anyone can
verify provenance without the owner's secret (`uibc keygen --ed25519`,
`uibc submit --key`, `uibc verify --pubkey <pin>`). Reports gain an
`assurance` field: `public-key` / `owner-key` / `unattested`.

Also in this release: an unsigned package in open mode is INCONCLUSIVE
at S6 (was SKIP under PASS); `uibc demo` now runs the v0.3 arc
(stranger-verifies → tamper → forge-and-reseal → pinning catch);
`examples/` ships a committed sample package verifiable by any
stranger; the independent verifier mirrors the new semantics so the
two implementations still cross-check; gate HOLD now also results
from an unattested (unsigned) package in open mode.

Note: `CITATION.cff` / `codemeta.json` still pin the archived 0.2.1
artifact and its version DOI; they will be updated when the 0.3.0
archive is deposited.


### ⚠️ VERDICT-AFFECTING (breaking in effect) — released as 0.2.2

Per this project's own rule above, *a change to what produces which verifier
verdict is a breaking change*. This release contains one, in the **memory
migration verifier**:

| Input | Before | After |
|---|---|---|
| migration `target` contains a duplicate `memory_id` | `PASS` when the real entry happened to be kept by dict collapse — reported as "no injections" | `FAIL` / `MALFORMED_INPUT`; duplicate ids rejected on **both** sides |
| `source` and `target` both empty | `PASS` on all four Preservations | `INCONCLUSIVE` / `VACUOUS_INPUT` |

The patch number is used deliberately. `0.3.0` is already committed in the
public narrative to Ed25519 + a public key registry (the standing answer to the
`malicious-keyswap` boundary), and silently renumbering that promise would be a
more confusing change than an honest patch with this notice. **The substance is
breaking; this notice exists so nobody discovers it from a failing suite.**

> **Release status — which version number lives where.**
> `0.2.1` is **already published** (Zenodo DOI `10.5281/zenodo.22821835`; see
> `dist/`) and therefore must never be redefined. So this fix ships as `0.2.2`,
> and the files that describe the *published artifact* — `CITATION.cff`,
> `.zenodo.json`, `codemeta.json`, `dist/` — deliberately still read `0.2.1`.
> `__init__.py` and `pyproject.toml` carry the *working-tree* version.
>
> Consequence worth stating plainly: **the published `0.2.1` contains the two
> memory-migration gaps fixed here.** A `0.2.2` release should be published
> (the existing concept DOI supports "new version"), so that the version a
> researcher cites is not the one with a silent injection path. Publishing is
> an outbound, irreversible action and is left to the maintainer.

### Added
- `fixtures/generate_memory_fixtures.py` — a 22-case memory-migration mutation
  corpus (M0-M5), with the same hand-derived expectation matrix and non-zero
  exit gate as the package fixtures. It is what found the two defects above.
- `fixtures/_matrix_gate.py` — the comparison/rendering/gate logic shared by
  both fixture generators, so the two cannot drift apart.
- `tests/test_fixture_expectations.py` (16 tests) and
  `tests/test_memory_fixtures.py` (19 tests) — gate tests in both directions
  (green when the prior holds, red when it breaks) plus regression locks.
- `MEM_VERIFIER_VERSION` in `uibc_core/memory.py`, carried in every migration
  report so a rubric score can cite which verify produced it (SS31 field).

### Changed
- `fixtures/EXPECTED.md` and `README.md` no longer claim "S4 + S6 signature
  invalid" for the evidence-content mutations. A seal over
  `identity+manifest` cannot be invalidated by rewriting an evidence file, so
  S6 stays `PASS` in those cases and the detection comes from S4/S5/S3. The old
  wording described a defence that never fired.
- Memory migration reports now always carry a `result_code`
  (`OK` / `MALFORMED_INPUT` / `VACUOUS_INPUT`).

### Fixed
- Memory injection was possible through a duplicate `memory_id` in the target:
  the entry was collapsed away before comparison and the report still said
  "no injections" — a silent pass through M2 Fact Preservation (rubric weight
  0.30, the heaviest dimension).
- A migration of nothing scored `PASS` on all four Preservations.
- An empty field value (`{"content": ""}`) was reported as a *missing* field.

### Added
- `LICENSE` (Apache-2.0). Previously `pyproject.toml` declared Apache-2.0 but no
  licence file existed, and `CITATION.cff` warned against redistribution. This
  was a blocking gap for any standards or academic use; it is now closed.
- `codemeta.json` (CodeMeta 2.0) — required for indexing in the Software
  Heritage archive and for cross-repository software metadata exchange.
- `.zenodo.json` — per-deposit metadata so future Zenodo releases inherit the
  correct title, creators, ORCID, licence and keywords.
- `SECURITY.md` — scope, out-of-scope, supported versions, private reporting
  channel, and an explicit statement of the adversarial-testing posture.
- `CONTRIBUTING.md` — ground rules, the full local gate, what we want and what
  we decline.
- `CODE_OF_CONDUCT.md`.
- `CHANGELOG.md` (this file).
- `NOTICE` — third-party attribution.

### Changed
- `CITATION.cff` licence field now points at the real `LICENSE` file.

### Fixed
- `CITATION.cff`: replaced an unverified Software Heritage identifier with the
  values confirmed against the archive API (origin SWHID + snapshot SWHID), and
  corrected the neighbour-benchmark reference — the previous entry paraphrased
  the arXiv title instead of quoting it.
- `sbom.spdx.json` / `tools/gen-sbom.py`: SPDX 2.3 conformance. Element
  identifiers no longer contain underscores, the invalid
  `hasExtractedLicensingInfos` block was dropped (Apache-2.0 is on the SPDX
  licence list, so extracting it as a `licenseId` was wrong), and
  `licenseListVersion` now tracks the current list (3.29.0).
- `NOTICE`: removed a third-party company name from the redistribution note.
- `adapters/tencentdb-agent-memory/SPEC.md`: neutral wording for the runtime
  environment.
- Zenodo record `10.5281/zenodo.22821835`: metadata corrected from MIT to
  Apache-2.0 so the DOI-fixed artifact matches this repository, and the
  description now carries the canonical UIBC expansion and abstract. The
  deposited file bytes are unchanged; only metadata was corrected.
- All of the above came out of an independent three-way expert review
  (standards/compliance, endorsement channels, privacy and credential red
  lines). The review record is `docs/expert-review-2026-09-18.md`.

### Packaging / distribution (no verdict change)

- The MCP server now ships inside the package as `uibc_core.mcp_server`
  with a `uibc-mcp` console script, so `pip install uibc-core` is enough
  to run it; `mcp_server/server.py` remains as a compatibility shim.
- `verify_package` and `gate_check` MCP tools accept `pubkey_hex` to pin
  the expected Ed25519 signer (a substituted key FAILS S6), matching the
  CLI `--pubkey` behaviour.
- README (中文 / English) updated from v0.2.1 to v0.3.0; PyPI metadata
  description and development-status classifier updated to match.

---

## [0.2.1] — 2026-09-17

First publicly archived release. Triple-anchored: GitHub tag + OpenTimestamps
proof + Zenodo DOI.

- **Zenodo DOI:** version `10.5281/zenodo.22821835`, concept
  `10.5281/zenodo.22821834` (resolves to latest version).
- **OpenTimestamps:** `timestamps/uibc-core-0.2.1.zip.ots`, submitted to two
  independent calendars; upgrades to a Bitcoin block attestation on its own
  schedule.
- **Release artifact:** `dist/uibc-core-0.2.1.zip`,
  SHA-256 `59cc1c917ff766af8f6528ceadfea522b8627a2c591e57334aa4afd2a07959f4`.

### Added
- Read-only HTTP registry server (POST refused with 405; corrupt JSONL surfaces
  honestly rather than being swallowed). 9 tests.
- Static registry query page (`registry/index.html`).
- A2A adapter HTTP server — JSON-RPC 2.0 `card` / `verify` / `gate` / `inspect`,
  path-traversal rejection. 15 tests.
- `examples/showcase.py` + `SHOWCASE.md` — a full-lifecycle recorded run.
- `uibc_core/runtime.py` — one-line integration hooks
  (`record_action` / `seal` / `event` / `snapshot`). 9 tests.
- `README.en.md` — full English documentation.
- Contest package: charter, seven curated problems (P-01…P-07) mapped to
  `uibc-core` capabilities with AIGC provenance labels, weighted rubric
  (M2–M5, evidence-required scoring), submission spec with a verify-first gate,
  and a pilot-run record that includes honest tool limitations.
- Resident-benchmark charter v0.2: three-stage evaluation (machine gate →
  hidden set → top-submission re-run), `experiments/` append-only archive,
  starter kits, and a 10-competitor landscape review.

### Changed
- Test counts re-synced across `README.md`, `/ai/faq`, `llms.txt` and the
  manifest (the earlier `71` figure had drifted; the suite is now **115** unit
  cases plus 7 stress scenarios).
- `__version__` and `SPEC_VERSION` aligned to `0.2.1` so that verifier output
  reports match the released package.
- `uibc demo` step 6 now tampers *actual evidence content* instead of appending
  new evidence — the previous version could pass for the wrong reason.
- FAQ clarified the difference between `S6 SKIP` and `S6 INCONCLUSIVE`.
- `llms.txt` no longer implies Merkle-tree construction; the evidence root is a
  canonical hash over the ordered evidence set.

### Fixed
- External-audit findings: FAQ quickstart rewritten and verified command-by-
  command against the CLI; `docs/benchmarks.md` expectations aligned to
  `EXPECTED.md`; README gains an explicit test section; `submit` now returns a
  readable error for an unregistered package instead of failing obscurely.

---

## [0.2.0] — 2026-09-17

The release that closed the v0.1 blind spot.

### Added
- **Seal signatures** (HMAC-SHA256, provisional; Ed25519 planned for v0.3) —
  `seal_sign` / `seal_verify`, CLI `keygen` / `submit --key` / `verify --key`.
- Verifier **S6** with two modes: `open` (unsigned tolerated, verdict stated)
  and `strict` (unsigned or wrongly-keyed ⇒ FAIL).
- `malicious-keyswap` fixture, documenting the out-of-band key-pinning boundary.

### Fixed
- **Full forgery is now detected.** In v0.1, a package whose evidence was
  entirely fabricated verified as clean. `failure_corpus/` keeps the original
  case public rather than quietly patching it away.

### Notes
- Stress scenario `g` added to cover the signing path: 10k `seal_sign` /
  `seal_verify` throughput, and strict `S6` verification on a 500-entry package.
  Re-run live after v0.2: 7/7 OK.

---

## [0.1.0] — 2026-09-17

Initial proposal.

### Added
- Canonical serialization (provisional).
- Lifecycle state machine L1–L7.
- Verifier with scoped report (S1–S5). PASS is explicitly defined as "no
  violation found within the observed evidence boundary" — not absolute trust.
- CLI: `init` / `register` / `event` / `evidence` / `submit` / `verify` /
  `inspect`.
- `uibc demo` — build → seal → verify PASS → tamper → FAIL.
- Golden fixtures across 7 categories (clean / tampered / deleted / duplicated /
  reordered / migrated / malicious), with `EXPECTED.md` recording
  expected-vs-observed. The malicious full-forgery case was **UNDETECTED**; this
  is the documented motivation for v0.2 signatures.
- Determinism check: 7 independent builds produced an identical evidence root.
- Test hardening: 31 unit cases (including a stale-seal S5 regression) and a
  pre-push gate that was itself deliberately violated to confirm it blocks.

### Known issues at this version
- No signatures ⇒ malicious forgery undetected.
- No certificate, gate-decision, memory-migration or registry layer.


## 未发布 — 2026-11-25（修 did:web 策略随传输路径漂移，s02b 三例根因）

- **发现**：`assert_public_host`、禁降级 302、文档体积上限三处限制原先只写在 `_fetch_json` 里。
  任何**自带 fetcher** 的调用方（测试替身、bench 的本地服务用例、适配器）从 `resolve()` 进来时，
  `did:web:127.0.0.1` 会被正常解析——限制"生效与否"取决于哪条代码路径搬字节。这正是 issue #434
  里三个用例 Linux PASS / Windows FAIL 的根因，不是平台差异。
- **修法**：把主机策略与体积上限搬进 `resolve()` 的解析契约（loopback/私网/`.local` 一律拒；返回的文档按
  UTF-8 序列化后超过 2 MiB 一律拒），传输层 `_fetch_json` 保留原检查作为纵深防御。
- 降级 302 仍只能在传输层拒绝（注入 fetcher 时看不到重定向）；这一点在测试与文档里明说，不假装覆盖。
- 新增 `tests/test_did_web_policy.py`（6 条）：注入 fetcher 的 loopback / 私网 / localhost 一律拒，
  公网照常；2.2 MB 文档拒绝、1.5 MB 接受。
