# 回执承诺书：`docs/outsider-rerun-receipt.json` 里的每个字段说了什么

这一页是**手写的**，不由 `tools/rebuild.py` 生成——它承诺的东西必须比生成器活得久。回执本身是录制型的：`make reseal` 每次重写它，所以它每轮都会变，变到两个分支同时重封就冲突（2026-12-07 实测：PR 因此变 `dirty`，1269 个文件，代码零分歧）。

承诺书解决的是另一个问题：**当回执每轮都变，读者凭什么知道它仍然在说同一件事。** 答案是这里逐字段写死"这个字段保证什么、不保证什么"，再由 `tests/test_receipt_promise_matches_the_receipt.py` 把这一页和真回执对上——字段改名、字段消失、承诺被悄悄放宽，测试就红。

## 它保证什么

| 字段 | 保证 |
| --- | --- |
| `_type` | 回执的 JSON 类型声明，写死 `https://in-toto.io/Statement/v1`。它**只说明这一份文件按 Statement 的形状读**，不说明谁签了名、也不说明签名有效——那是签名字段的事。设这个字段是因为别的 in-toto 消费者要先认出形状再谈内容。 |
| `predicateType` | 谓词类型，写死 `https://github.com/UIBC/uibc-core/attestation/outsider-rerun/v0.1`。它说明"这份 Statement 的载荷是哪种回执"，并且带 `/v0.1`：换形状就要换这一串，读者据此知道自己在读第几版的承诺。改这一串而不同时改这一页，本页的字段表就会先红。 |
| `tree_sha256` | 回执里 `commit.sha` 那棵树在 `git archive` 通道上的摘要。同一个提交、同一套 blob，换机器应得到同一个值。 |
| `files_hashed` | 参与上面那个摘要的文件个数。它不是"仓库里所有文件"，是"被这份回执覆盖的文件"。 |
| `content_sha256` | 同一批文件的**字节**摘要，`commit` 通道；与 `tree_sha256` 的差别来自 blob 与检出字节不同（本仓有文件按 CRLF 存、`.gitattributes` 要求 LF）。 |
| `content_lf_sha256` | 上一行的换行归一化版本。三根轴分开记，是为了把"有人改了字节"与"只是换行不同"分开。 |
| `content_files` | 参与上面两条字节摘要的文件数。它与 `files_hashed` 应当相等；不等就是这棵树里有东西走不过检出。 |
| `commit.sha` | 被量的那个提交。**它永远是携带这份回执的提交的父提交**——提交不能包含自己的哈希，这不是滞后，是算术。 |
| `commit.tree` | 那个提交的树对象名，git 自己算的，算法与 `tree_sha256` 不同。两者同时给出，是为了让"按 git 算"与"按回执自己的算法算"能互相印证。 |
| `files_manifest.path` / `files_manifest.sha256` / `files_manifest.entries` | 逐文件清单的位置、它的摘要、它列了多少行。清单本身是可读的纯文本，读者不用信摘要也能看。 |
| `runner.python` / `runner.machine` / `runner.system` | 跑这四步的解释器版本、机器架构、内核。 |
| `environment.python_implementation` | 解释器实现（`CPython`）。PyPy 或别的实现下少数行为不同，所以记下来而不是假设。 |
| `environment.python_hash_seed` | `PYTHONHASHSEED`。固定成 `0`，集合与字典的遍历顺序就不会自己变——否则同一棵树两次跑出的字样可能不同。 |
| `environment.user_site` | `PYTHONNOUSERSITE`。关掉，意思是作者自己 pip 装的包不能替陌生人做决定。 |
| `environment.pythonpath` | `PYTHONPATH`，清空。理由同上：导入路径里多一条，跑的就是另一份代码。 |
| `environment.distributions_sha256` | 当时这台机器上第三方包的 `name==version` 排序后的摘要。换台机器装出不同的包版本，这个值就不同——它解释"为什么字样可能不一样"，而不是拿来判对错。 |
| `environment.distributions` | 上面那个摘要所概括的全表，逐行 `name==version`。摆出原表是为了让读者不必相信摘要：排序一遍、取 sha256，看是不是同一个值。 |
| `environment.variables_kept` | 干净环境里**保留**了哪些变量名。只保留这些、其余一律不传，是"作者机器上的东西不能替陌生人做决定"这句话的具体形状；保留 macOS/Windows 的路径类变量是必需的，因为解释器要靠它们启动。 |
| `environment.note` | 一句话声明：这次跑没有带 token、没有云凭证、没有作者机器上的任何东西。它是文字，不是机器可判的，读者只能对照 `steps` 自己看。 |
| `steps` | 四步逐条：命令、必须出现的字样、退出码、结果、耗时。记字样而不只记退出码，是因为 `rc=0` 只说明进程没崩。 |
| `ok` | 四步都退出 0 **且**都印出了该印的字样。仅此。 |
| `generated_at` | 收据盖章的时间，**可复算**：设了 `$SOURCE_DATE_EPOCH` 就用它，否则用**「最后一次改到已摘要路径的那个提交」的提交者时间**（不是 HEAD——否则提交收据这个动作会把时间挪一格，重封就变成追自己尾巴），两者都没有才用墙钟。旁边 `generated_at_source` 写明这次用的是哪一个——不写清楚，读者会以为它是时间证明。 |
| `generated_at_source` | `SOURCE_DATE_EPOCH` / `last-commit-touching-hashed-paths` / `clock` 三者之一。它是这一行的来历，不是装饰。 |
| `delivery` | 这次摘要走的是哪条通道（`commit`），以及为什么不是别的。 |
| `digest_excludes` | 明确排除在摘要之外的东西。排除项写出来，读者才知道哪些"不该变"的东西没被算进去。 |

## 它不保证什么

- **`ok: true` 不等于"外人验过"。** 这四步是作者在这台机器上跑的；`runner` 里写的就是这台机器。真正的外人回执要另一个人在自己的机器上跑一遍再签，那件事到今天为止是 **0 次**。
- **`generated_at` 要配 `generated_at_source` 才读得懂，而且不是时间证明。** 墙钟那一档就是本机时间；`last-commit-touching-hashed-paths` 那一档是「被描述的内容最后一次变化是什么时候」，所以提交收据本身不影响它；两者都不是第三方见证。除非旁边的 `.ots` 里有 Bitcoin attestation，否则它只说明某台机器在某个时刻写了它。**改这一行的理由（2026-12-08 实测）**：墙钟让每次重封都动字节，一轮重封要五次提交；`tools/chase_report.py` 现在把这件事量出来——同一棵树上再跑一次 `rebuild --all`，是否 0 个字段变化。**再实测（同日）**：改成上面那一档后，先 `--all` 再提交再 `--all`，只余 `commit.sha`/`commit.tree` 两项（收据无法预先写出承载自己的提交），`make chase` 读 `CHASE OK-WITH-NAMES`、退出码 0；而此前同一现场读的是 9 个未声明字段。
- **`tree_sha256` 不证明"代码是对的"。** 它证明"这份回执描述的是这棵树"，不证明树里的东西有用或无害。
- **回执不覆盖构建产物与缓存**，`digest_excludes` 里列了哪些。

## 怎么重算

```
make reseal          # 重写回执与它旁边所有生成件
make reseal-check    # 两遍连绿，或它说 UNSTABLE
python tools/outsider_rerun.py --check   # 只判"回执是不是这棵树"，不写任何东西
```

判定 `MEMBERSHIP DISAGREES` 时，正确的反应是**重跑 `make reseal`**，不是手工编辑回执——手工编辑等于手写一份证据。合并中遇到回执冲突，用 `make merge-check` 看它是不是生成件，是就 `git checkout --theirs` 后重封。

## 为什么这一页是手写的

生成页会随树变，承诺不能随树变。如果哪天要改这里的某条保证，改动会出现在 diff 里，而且下面这个测试会连同回执一起检查它是否还成立——**一句承诺被删掉，比一个字段被删掉更值得红。**

## 它在 CI 里只跑一半，并且自称一半

`make chase` 要跑整套测试与时间戳服务（本机 640 s + 网络），所以进不了 CI。`make chase-fast`
把它拆开：跳过 `rerun`、`stamp`、`board`、`matrix`、`ledger` 五个写入者，只问"其余七个生成器再跑一遍
会不会动字节"，16 s、不联网。其中 `matrix` 与 `ledger` 是 2026-12-09 第一次进 CI 时被读出来的：
同一棵树在 CI runner 上报 4 个解释器里 3 个绿，在本机上报 4 个绿，而 `ledger` 记录的正是那份矩阵的
`reading_sha256`——它们描述的是**跑在什么机器上**，不是树。它因此在 `generated-in-sync` job 里成了一条真门，也因此在输出第一行就写明
**"receipt, page and timestamp are not rebuilt; this says nothing about them"**——一个把范围说小的
检查，比一个假装覆盖全部的检查有用。反例也在 CI 里：手工往 `docs/EVIDENCE-INDEX.md` 追一行，
`make chase-fast` 必须判红并点名字段。
