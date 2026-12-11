## 未发布 — 2026-12-11（F6：被撤销的密钥封的包，此前和好包一模一样）

- **洞**：`verify()` 只查签名有效、`key_id` 与记录的公钥相符，密钥本身是否已被撤销，一条检查都没问。零件都在邻近模块里（授权历史状态机、同行撤销列表读者），没有一件碰封。F6 自 2026-11-12 红队审计起开着，今天补上，检查号 **S20**。
- **不造第三种格式**：链就是本包已读的 delta 撤销列表（`revocation_delta.py`，`{roots, lists}`，`key` 条目可带 `successor`）。复用是精确的：delta 的 key id 与封的 `key_id` 都是原始公钥的 SHA-256。根由验证器钉，`--key-chain-root` 可钉死；红队第一轮就抓到攻击者自带根的干净链能 PASS，于是加了这个钉。
- **裁决口径写死**：撤销时已封（已签 manifest 的日期在 `revokedAt` 当时或之后）→ FAIL 并点名；覆盖 `signatures/seal.json` 的已验 RFC 3161 时间戳证明封在撤销前 → PASS，且时间戳双向压过 manifest 自己的日期；其余一律 INCONCLUSIVE（NOT EVALUABLE / HOLD）——manifest 的日期是被撤销的密钥自己签的，不能当证据；诚实封在撤销前的包确实存在，也不能一律拒。覆盖 manifest 的时间戳不够：被撤销的密钥今天能封旧 manifest。链缺失（要求时）、空链、过期、未来日期、截断对不上钉住的链头、伪造 successor、轮换想把已撤销密钥扶正，全部有向量。
- **向量与测试**：`conformance/key-lifecycle/` 11 件（独立于 58 件套件，因为 S20 需要验证器侧输入，包里装不下撤销它的那张表；58 件覆盖表如实记 S20 未覆盖），`tests/test_key_lifecycle_s20.py` 51 条，outsider audit 的 pinned 阶段加了一次「被撤销密钥的有效封」攻击。测试密钥是公开标注的 TEST-ONLY 派生种子，不是 owner 密钥。
- **边界明说**：S20 答「这条链里有没有撤销它」，不答「这把钥有没有权封这个 agent」（那是 S6 的钉）；未钉链头/未设年龄上限时，截断或过期的链藏得住撤销；JS 与独立验证器都还没实现 S20；尚无外部复跑；F6 关闭不等于生命周期防篡改。`CITATION.cff` 里「0.5.5 存档与仓同检查」一句自今天起不成立，引用声明按仓规等 owner 定。

## 未发布 — 2026-12-09（本仓那一行的"计数"是十二个提交前的，而 `--check` 不管它）

- **一条指向不存在的取证**：`docs/COMPETITOR-GATE-PARITY.md` 第三节把"RFC-011 本轮前没有公开实现"的证据指到 `docs/CODEC.md`；`git log --all -- docs/CODEC.md` 一条都没有——这个文件从来没有存在过。取证其实在 `docs/COMPETITOR-EVIDENCE.md` 的"附：RFC-011"一节（四个 code search 查询 `total_count` 全是 1、全站 `unitId bidDocument` 51 条只命中正文）。已改指过去，并且是在**生成器字符串**里改的，重渲染后文档与生成器不会再说两套话。
- **重渲染顺手暴露的第二个洞**：`docs/competitor-parity.json` 的 `ours` 块记的是 `commit fb727c69` 的读数（`code_files 2031 / test_files 284 / test_text_kb 1108`），而当前树是 `2495 / 419 / 1692`——十二个提交的漂移。分数 10/10 没变，所以 `--check` 一直说 `PARITY OK`：它只重算五维，不重算计数。
- **`--check` 现在重算计数**：新增"本仓计数现算"一条，五个字段（`code_files` / `test_files` / `test_text_kb` / `test_hits` / `nontest_hits`）任一与树现算不符即 `FAIL ... counts are stale (...): snapshot ..., tree now ... (re-run --render)`。`tests/test_ours_score.py` 新增第 6 条：把 `code_files` 加 100，`check()` 必须返回 1 并点名这个字段。
- **这条新门第一次跑就自己红了，红得有用**：`--run` 的四个步骤是在**没有 `.git` 的树副本**里跑的（`copy_tree` 按 `IGNORE` 排除 `.git`），我在副本里重算计数，`_git_head()` 返回 `unknown`，`--check` 于是判红——`FAIL parity rc=1`。也就是说这条门在克隆里成立、在副本里成立不了。改法是让它说清楚：SKIP counts: this copy has no .git, only a clone can recompute them，而不是在没法算的地方假装算过。同一轮顺手发现一致性的第二层：快照里本仓那一行的 `commit` 一变，`docs/refs-report.json` 覆盖的引用集就不再等于快照——`tools/refs_check.py --run` 重跑 42 条引用，0 条死链，本仓旧名 `zhaoxinghua09-cell/uibc-core` 301 到 `UIBC/uibc-core`（新名 200）。
- **两条口径能在 CI 上红，是因为它们量的是我的磁盘**：`--check` 加的计数一上 CI 就 `test_clean_tree_passes` 红——`code_files` 快照 2495、干净检出 2494。差的那一个不是代码，是 `.pytest_cache/README.md`：`survey_tree()` 按磁盘走，`CODELIKE` 里含 `.md`，于是本地跑过一次测试就把读数顶上去。改法：`build_ours()` 与 `--check` 都只数 `git ls-files -z` 给出的路径（用 `-z` 是因为不带它 git 会把中文文件名转义成 C 字面，`docs/LGD-MedAI_问题应对手册.md` 这类名字会被集合悄悄丢掉，实测 2492 vs 2494）；`SKIP_DIRS` 另加 `.pytest_cache`/`.ruff_cache`/`.mypy_cache`/`__pycache__`。重算后 2495 是干净检出也能得到的数。
- **引用不能指向还没推的提交**：本仓那一行的 `commit` 原先取 `HEAD`，于是本地提交 `d3cd521` 在 `refs_check --run` 里是 **404**（引用集里出现一条死链）。改成优先 `origin/main`、只在没有远端时退回 `HEAD`：`commit` 现在指已推送的提交（实测 `23d95b3b` 在新名下 200）。
- **读数不能以自己为输入**：计数门一上 CI 又红，这次是 `property_based` 快照 14、树 13。差额不在代码里——`docs/competitor-parity.json` 与 `docs/COMPETITOR-GATE-PARITY.md` 都写着上一次的计数，而它们自己也在被数的集合里，于是每次重渲染都在拿上一次的读数当输入，同一棵树能给出 14 和 13。改法：这四张发布表（`.md`/`.json`/`.svg`/`parity-board.html`）从本仓那一行的测量集里剔除（`SELF_OUTPUTS`），并加一条测试证明剔除真的起作用（带发布表 2495 / 不带 2493，`nontest_hits` 必须不同）。竞品行不受影响：这些路径只属于本仓。剔除后连续两次渲染逐字节相同。
- **引用的提交必须是装着这棵树的那个提交**：`ours.commit` 取 `origin/main`，而本行是在合并前的树上量的，于是读者按 `commit` 取到的树比被量的树少 13 个文件。合并前这个提交并不存在，只能引用"最近的已推提交"；合并后重渲染一次，`commit` 就落到真正装着这棵树的合并提交上（计数不变，因为树没变）。
- **CRLF 的代价说清楚**：这四份生成物（`docs/COMPETITOR-GATE-PARITY.md`、`.svg`、`docs/competitor-parity.json`、`docs/parity-board.html`）在仓里是 CRLF。直接 `--render` 会把整文件 LF 化（上一次假 diff 2851 行）。这次先渲染、再按字节把 LF 还原成 CRLF，diff 收敛到 `docs/COMPETITOR-GATE-PARITY.md` 3 行、`docs/competitor-parity.json` 26 行，`svg` 与 `parity-board.html` **零字节变化**——说明还原是无损的，也说明以后的渲染改动可以按这个办法做。

## 未发布 — 2026-12-09（读者那页的"自检"原先只查形状，现在查什么就说什么）

- **实测发现的谎话**：`node tools/board_check.js docs/OUTSIDER-BOARD.html` 在 main 上返回 `1`（判器写死只认 `#sc` 和行数），而把读者页自己的脚本单独跑起来，它打印 `SELF-CHECK PASS: three digests, 2969 files, 4 steps, 10 gates`。于是做了一件更不客气的事：把 `tree_sha256` 里**一个十六进制字符**改掉，页面**仍然说 PASS**——因为那三条"digest"它只匹配 `/^[0-9a-f]{64}$/`，验的是长度和字符集，不是值。读者页是唯一对外公示的看板，"three digests"四个字读起来像"三个摘要都对上了"。
- **判器改成页面上报**：`tools/board_check.js` 不再写死 `#sc` / `rows`，改成"页面自己的脚本把哪个元素填成 `SELF-CHECK` 开头的行，那个元素就是判词"，并要求**恰好一处**（两处即两套判据、谁也不权威）。同一支命令现在对两页都适用：`docs/parity-board.html` → `rows=42, verdict=sc, rc=0`；`docs/OUTSIDER-BOARD.html` → `verdict=verdict, rc=0`。退出码补成六档（`0` 通过 / `1` 页面判自己错 / `2` 行数不符 / `3` 有外链 / `4` 缺快照或脚本 / `5` 页面根本不自检）。
- **页面改成查能查的**：新增"三条摘要互不相同"和"步骤必须四条"两条断言；判词改为 `SELF-CHECK PASS: three digests in 64-hex shape and mutually distinct, ...`——它没有文件可哈希，就不说"验过摘要"，只说"形状对、且互不相同"。改一个字符仍不会被它发现，这一句现在写明了。
- **测试证明它能失败**：新增 `tests/test_board_selfchecks.py`（7 条）：两页各自 `rc=0`；把 `content_lf_sha256` 抄成 `content_sha256` → `rc=1`（新增的重复摘要检查真能拦）；把某一步 `rc` 改成 `1` → `rc=1` 并指出哪一步；造一页"自己说 PASS 但只渲染 2 行" → `rc=2`；无判词元素 → `rc=5`；加一条外链 → `rc=3`；去掉快照 → `rc=4`。

