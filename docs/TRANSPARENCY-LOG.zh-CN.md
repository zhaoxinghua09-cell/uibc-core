# 证据透明日志（中文页）

英文生成页：[docs/TRANSPARENCY-LOG.md](TRANSPARENCY-LOG.md)。生成器 `tools/transparency_gate.py`，判据在 `uibc_core/transparency.py`，测试 38 条（`tests/test_transparency.py`）。

## 一、这一页要回答什么

第十九轮对照下来，我们最缺的不是"再写一份声明"，而是**别人能不能在离开我们这个仓库之后，仍然判断我们没有改过账**。Sigstore/Rekor 的答案是只追加透明日志 + 独立 witness；Debian 的答案是第二台机器、第二个组织重建。这一轮做的是前者在我们规模上的可执行版本：把证据摘要做成 RFC 6962 Merkle 树。

## 二、可被外人独立执行的判定

不需要克隆、不需要装包、不信任我们的进程退出码——只要三样东西：一条记录、树的根、这条记录的审计路径。

```text
verify_inclusion(leaf, index, size, path, root) -> bool
```

RFC 6962 的 `PATH(m, D[n])` 构造，`tests/test_transparency.py` 对 1–9 个叶、全部索引逐个自测；改一个字节的叶子、换一个索引、截短路径、给一个盖不住索引的 size，四种都判 False。

历史有没有被改写，用**记录的旧头**判：

```text
verify_append_only(entries, old_head) -> bool
```

它会重算前 `old_head.size` 个叶的根并和旧根比对。**这里必须说清方向**：返回 True 只证明"相对你手里的那个旧头，日志是追加的"；旧头如果是伪造的，这个函数什么都证明不了。False 不需要任何假设就能说明问题——这也正是为什么它是真正有用的方向。

## 三、当前读数（实跑，不是计划）

```text
TRANSPARENCY OK: 5 entries, root=d936c20509c0b6f1, append_only=True, witnesses 0 (0 independent), witness_established=False, 1 finding(s)
```

八条证据：验证探针、验证者网络报告、竞品对照表、引用核查报告、SBOM、**采用与试点的读数**（`governance/pilot-report.json`），以及**监控自己的产物**（`governance/event-log.json` 与 `governance/observability-report.json`）。前一条是故意放上去的：`trials=0 pilots=0` 这种"还没人用"的结论，是我们将来最想悄悄改漂亮的一句话；后两条同理——令二十一 §七 说监控系统不能变成新的单点信任，一个事后能改的监控输出恰恰就是单点信任。

一条 finding：`WITNESS_NONE`——没有任何第三方记录过树头。

`append_only=True` 在这里的含义要打折读：目前的历史链是我们自己写、自己存的，改一遍再写一遍，链看起来同样干净。**所以 `witness_established` 是 FALSE，并且在有人真的存下树头之前会一直是 FALSE。**

## 四、什么算一个见证

写进 `governance/witnesses.json` 的一条见证需要四样：谁（`operator`）、属于哪（`affiliation`）、看到了哪个树头（`sth_digest`，必须精确等于当前 `governance/transparency-log.json` 里算出的 head id）、什么时候看到（`observed_at`）。判器拒绝：

| 情形 | 判红 |
|---|---|
| 一条见证都没有 | `WITNESS_NONE` |
| 少于 2 条 | `WITNESS_TOO_FEW`（一条是第二份拷贝，不是第二个见证） |
| 日志维护者本人当见证 | 维护者不能见证自己的日志 |
| 两条见证同属一个机构 | `WITNESS_SAME_AFFILIATION` |
| 记的树头不是当前树头 | `WITNESS_UNKNOWN_STH` |
| 没有观察时间 | 缺 `observed_at` 即缺口 |

## 五、树头不是签名

`sth_id` 是树头自身字段的 SHA-256，形状和任何摘要一样，但**它不说明是谁签的**。在没有公开密钥历史与验签器之前写"已签名"，和"画了一张网络图就说网络存在"是同一个错误。所以页面上只写 head id，不写签名。

## 六、还差什么

1. **见证人**：至少两个、来自两个不同机构、且不是本方维护者。这一条只能由发起人任命，代码替不了。
2. **旧头的异地留存**：witness 的价值来自"他手里有一份你改不掉的旧头"。目前这份留存为零。
3. **树头的对外锚定**：`pending_calendar → bitcoin_attested` 仍未完成（`standing_check` 里 `OTS=PENDING`），这也是 S9/G5 一类外部证据的前置。
4. **第二实现**：协议要能被别人实现才算协议，这一条本轮没有推进。
## 七、为什么回执不在树上

回执会摘要树上每一个被跟踪文件，如果又把它自己放进树里，两边就互相失效——每次重封一次回执，树就得重算，树一变回执又不认。方向只能单边：**日志证报告，回执证日志**。回执本身有 OTS 时间戳（`pending_calendar`），是这条链上更强的一环。两个构件互相证明，等于什么都没证明。
