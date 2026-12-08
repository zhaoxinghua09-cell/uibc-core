## 未发布 — 2026-12-09（读者那页的"自检"原先只查形状，现在查什么就说什么）

- **实测发现的谎话**：`node tools/board_check.js docs/OUTSIDER-BOARD.html` 在 main 上返回 `1`（判器写死只认 `#sc` 和行数），而把读者页自己的脚本单独跑起来，它打印 `SELF-CHECK PASS: three digests, 2969 files, 4 steps, 10 gates`。于是做了一件更不客气的事：把 `tree_sha256` 里**一个十六进制字符**改掉，页面**仍然说 PASS**——因为那三条"digest"它只匹配 `/^[0-9a-f]{64}$/`，验的是长度和字符集，不是值。读者页是唯一对外公示的看板，"three digests"四个字读起来像"三个摘要都对上了"。
- **判器改成页面上报**：`tools/board_check.js` 不再写死 `#sc` / `rows`，改成"页面自己的脚本把哪个元素填成 `SELF-CHECK` 开头的行，那个元素就是判词"，并要求**恰好一处**（两处即两套判据、谁也不权威）。同一支命令现在对两页都适用：`docs/parity-board.html` → `rows=42, verdict=sc, rc=0`；`docs/OUTSIDER-BOARD.html` → `verdict=verdict, rc=0`。退出码补成六档（`0` 通过 / `1` 页面判自己错 / `2` 行数不符 / `3` 有外链 / `4` 缺快照或脚本 / `5` 页面根本不自检）。
- **页面改成查能查的**：新增"三条摘要互不相同"和"步骤必须四条"两条断言；判词改为 `SELF-CHECK PASS: three digests in 64-hex shape and mutually distinct, ...`——它没有文件可哈希，就不说"验过摘要"，只说"形状对、且互不相同"。改一个字符仍不会被它发现，这一句现在写明了。
- **测试证明它能失败**：新增 `tests/test_board_selfchecks.py`（7 条）：两页各自 `rc=0`；把 `content_lf_sha256` 抄成 `content_sha256` → `rc=1`（新增的重复摘要检查真能拦）；把某一步 `rc` 改成 `1` → `rc=1` 并指出哪一步；造一页"自己说 PASS 但只渲染 2 行" → `rc=2`；无判词元素 → `rc=5`；加一条外链 → `rc=3`；去掉快照 → `rc=4`。

