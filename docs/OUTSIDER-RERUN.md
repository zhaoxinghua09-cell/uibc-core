# 外人重跑：换一个目录、换一套环境，还成不成立

<<<<<<< HEAD
生成时间 2026-12-09T22:45:50Z，运行环境 Python 3.13.16 / Windows。
=======
生成时间 2026-12-09T22:12:09Z，运行环境 Python 3.12.11 / Linux。
>>>>>>> origin/main

做法：把仓库整棵拷到临时目录（不含 `.git`、不含任何缓存），用只保留白名单变量的干净环境，在该目录下跑四个公开入口；每一步记录退出码与输出末行；整棵树的 sha256 一并记下。

| 步骤 | 命令 | 必须出现的字样 | 退出码 | 结果 | 耗时 |
|---|---|---|---|---|---|
<<<<<<< HEAD
| gate | `tools/mutation_gate.py` | `0 failed` | 0 | PASS | 0.8s |
| parity | `tools/competitor_gate_parity.py` | `repositories pinned`；`re-scored` | 0 | PASS | 1.5s |
| demo | `tools/demo_bid_binary.py` | `ALL OK` | 0 | PASS | 0.4s |
| tests | `-m pytest tests/test_mutation_gate.py tests/test_competitor_parity.py tests/test_parity_board.py tests/test_refs_check.py tests/test_parity_sensitivity.py tests/test_parity_audit.py tests/test_parity_realrun.py -q` | `passed` | 0 | PASS | 8.8s |
=======
| gate | `tools/mutation_gate.py` | `0 failed` | 0 | PASS | 0.2s |
| parity | `tools/competitor_gate_parity.py` | `repositories pinned`；`re-scored` | 0 | PASS | 0.2s |
| demo | `tools/demo_bid_binary.py` | `ALL OK` | 0 | PASS | 0.1s |
| tests | `-m pytest tests/test_mutation_gate.py tests/test_competitor_parity.py tests/test_parity_board.py tests/test_refs_check.py tests/test_parity_sensitivity.py tests/test_parity_audit.py tests/test_parity_realrun.py -q` | `passed` | 0 | PASS | 4.2s |
>>>>>>> origin/main

**为什么记的是字样而不只是退出码**：`rc=0` 只说明进程没崩。每一步还记下它必须印出的几处字样（例如 `0 failed`、`repositories pinned`、`passed`），重跑时任何一处没出现，这一步就判 FAIL——所以陌生人不必相信 "PASS" 这个词，他可以看这几处字样自己有没有看见。

**环境也记下来，不让你猜**：`Python 3.13.16` / CPython，`PYTHONHASHSEED=0`（集合顺序不会自己变），`PYTHONNOUSERSITE=1`（谁自己 pip 装的包不能替你做决定），`PYTHONPATH` 清空。当时这台机器上的第三方包共 31 个，清单逐行 `name==version` 排好序后取 sha256（全 64 位，不截断）是 `9e393a597b578f8c171e0c03a7f849aa8c0e032c6aaadc719817964af1450cd6`；全表在收据 `environment.distributions` 里，拿它重算一遍应当得到同一个值。
换一台机器时，把 Python 版本对齐、让 pytest 在位即可；若上面那批字样不一致，差异在环境，不在收据。

**每一步的输出也有指纹**（把 `in 5.32s` 这类秒数去掉后逐字节取 sha256）：
- `gate`：`5e12fa3725d323bd994ffa45469fa7ef027fd4f8510357bfc39b900891b4c6f2`
- `parity`：`146cb0a66d006f88c748290d20e083a4a8c65e9fe95362dd5caa44d16f355ab6`
- `demo`：`96ad7c7274e78f4d3b138957aec96cc67f217585d9f1479216a81d8507063309`
- `tests`：`ec2f02dd08839abcf9b2cd9ae69d74d2594ef160ab6a460837c26b4ab34f70cc`
自己按同一规则（去掉秒数、行尾空格、末尾空行）处理后与上面对比：对不上就说明输出真的变了。这同时管住了「脚本只要印出字样就算过」这条路——字样是被测代码印的，而印出的整段字节记在收据里，改动测试逻辑就会改掉这段字节。

**收据还带一枚时间戳**：`docs/outsider-rerun-receipt.json.ots`（OpenTimestamps，同一份字节同时提交给三个日历）。它证明的是「这些字节在提交那一刻就已经是这些字节」——不是我们事后补的。核验：`python tools/anchor_ots.py --verify docs/outsider-rerun-receipt.json`。`--verify` 只会印这几个词：`pending_calendar`（日历收下了，区块还没把它记下来）、`bitcoin_attested`（证明里有区块头证实）、`still_pending_calendar`（升级还没拿到）。它**不**替你核对区块头，所以 `bitcoin_attested` 之后还要拿证明里算出的 merkle root 去和区块浏览器上该高度的 merkle root 逐字节比一次，比中了才叫锚定。本页刻意不写死区块号：每次重封都会换一枚新证明，写死的号会跟着过期；以 `--verify` 当下印出的状态为准。

**锚只属于一枚回执**：证明证的是取戳那一刻这份回执的 sha256。任何一次改动树的提交都会重封回执，旧证明证的就是已经不存在的字节，区块锚随之作废、状态退回 `pending_calendar`。这不是退化，是这套机制的固有代价——重封一次，退一枚。

**归档的来历也签了名**：`build-provenance` 作业在每次 main 推送时，用本仓库自己的 OIDC 身份，为 `dist` 下的 sdist、wheel 和你下载的那只归档各签一份构建来源证明（SLSA build provenance）。核验：`gh attestation verify conformance/uibc-conformance-0.7.0.zip --repo zhaoxinghua09-cell/uibc-core`。它证明的是「这些字节在本仓库某次由本仓库签发的运行里出现过」；它**不**证明归档是隔离构建出来的——归档是仓库里的文件，不是当场构建的产物。这句区别写在这里，免得被当成比实际更强的东西。

**环境也可以不由标签决定**：`docker/base-image.pin` 写的是基础镜像的 manifest 摘要，`docker/Dockerfile` 只许引用这一条（`tools/check_base_image_pin.py` 两边不一致就判红，并去注册表确认这个摘要还能拉到、顺带告诉你标签如今漂到哪儿去了）；容器里只装四个按 sha256 钉住的 wheel，然后跑同一条 `--check`。自己跑两条命令：
`docker build -f docker/Dockerfile -t uibc-verify . && docker run --rm uibc-verify`。
第二实现也要在这个环境里成立：`docker/node.pin` 用 tarball 的 sha256 钉住 Node（不是版本号），解包前重算摘要，解包只装 node/npm/npx 三个链接，不装 apt 包；于是容器里那条依赖 node 的测试不再被跳过，`python tools/tree_digest_second_impl.py --check` 也在同一个镜像里跑出 `VERDICT: TREE OK`。（第一版镜像没装 node，第四步报的是「40 passed, 1 skipped」——数字对，理由没说，现在理由没了。）
它证明的是「这四步在一个由摘要决定、而不是由标签决定的解释器里同样成立」；它**不**证明容器文件系统逐字节可复现——层里的时间戳是构建那一刻的钟。这是钉住的环境，不是可复现的环境。

<<<<<<< HEAD
**树摘要 `905913fd728e971d…`（3119 个文件，排除本页与 receipt 自身）**。
**内容摘要 `d4eebfc12bb5966b…`（只看每个文件的字节，不看文件名）**。
=======
**树摘要 `b86db04670f3d958…`（3103 个文件，排除本页与 receipt 自身）**。
**内容摘要 `21bcf834e65ba084…`（只看每个文件的字节，不看文件名）**。
>>>>>>> origin/main

为什么有两根轴：路径与内容一起算的那个摘要最严，但也会被解包器连累。Windows 自带的 `tar` 把 UTF-8 文件名当 CP936 解，出来的 `r茅sum茅.md` 一个字节都没错，严摘要却红。于是收据同时记一根只算内容的摘要，`--check` 因此能说出是 `NAMES-ONLY`（字节全同、名字坏了，问题在你的解包器）还是 `CONTENT`（真的有字节动了）。
在 Windows 上解包请用 `python -c "import tarfile,sys;tarfile.open(sys.argv[1]).extractall(sys.argv[2])" <包> <目录>`，或直接在 POSIX 上解包。

<<<<<<< HEAD
**第三根轴 `947a76619b76239f…`：内容摘要再折一次换行（CRLF→LF）**，收据记的是 `commit` 这一路的字节。原因实测：本仓有 83 个文件的 blob 按 CRLF 存，而 `.gitattributes` 写的是 `text=auto eol=lf`——`git archive` 给的是存储的字节，检出给的是规整后的字节，同一个提交两条通道给两套字节。这一根轴用来把"换行差异"与"有人改了字节"分开，`--check` 因此能报 `VERDICT: DELIVERY MATCH`（同名同内容、只差换行）。
=======
**第三根轴 `b0efea883beeb5fe…`：内容摘要再折一次换行（CRLF→LF）**，收据记的是 `commit` 这一路的字节。原因实测：本仓有 83 个文件的 blob 按 CRLF 存，而 `.gitattributes` 写的是 `text=auto eol=lf`——`git archive` 给的是存储的字节，检出给的是规整后的字节，同一个提交两条通道给两套字节。这一根轴用来把"换行差异"与"有人改了字节"分开，`--check` 因此能报 `VERDICT: DELIVERY MATCH`（同名同内容、只差换行）。
>>>>>>> origin/main

**先拿归档**：`conformance/uibc-conformance-0.7.0.zip`，1087869 字节，sha256 `fbdb7b80d341f9fd7761b201175fdcfde40b3f227f1426f95184730865604602`。
这一份不需要我们的任何程序，也不需要信任本页的任何数字——下载后自己算 sha256，对上就说明拿到的正是收据描述的那一份：
- `https://raw.githubusercontent.com/zhaoxinghua09-cell/uibc-core/main/conformance/uibc-conformance-0.7.0.zip`
- `https://codeload.github.com/zhaoxinghua09-cell/uibc-core/zip/refs/heads/main`（解开后在同一个路径下）

对不上就停下：说明有人换过字节，或者你的解包器动过它。

复核：`python tools/outsider_rerun.py --check`（重算两根摘要＋逐步判定），或 `--run` 重新跑一遍。
