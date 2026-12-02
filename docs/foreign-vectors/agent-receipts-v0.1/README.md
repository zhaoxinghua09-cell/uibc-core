# agent-receipts v0.1 —— 第二份外来语料

这份目录是别人家的东西，vendored 进来只为跑一遍、留读数，不是我们的规范。

## 出处

- npm 包：`agent-receipts@0.1.0`（`dist.tarball` 取下，`257741dce0c491cdafea886deb7a96275110a0c69396f6faa06d2b73929a2ce1`，69,517 字节）
- npm 上给的仓库地址：`github.com/agent-viscro/agent-receipts` —— **匿名访问 404 / 要用户名**，即仓库不公开。所以这份语料是从包里取的，不是从仓库取的。
- 许可：MIT（`LICENSE` 原样保留，版权行未改）

## 改了什么

**只做了两件事**：从 tarball 里挑出这些文件（`test-vectors/` 9 条向量 + `canonical.md`、`signing.md`、`chain.md`、`errors.md` + `reference_impl.py` + `LICENSE`），以及确认换行是 LF。**内容一个字节没改**（sha256 可与 tarball 里对应文件逐一对上，`tools/agent_receipts_crossrun.py` 里没有改写它们的代码）。

没搬进来的：`SPEC.md`、`schema.json`、`keys.md`、`disclosure.md`、`dist/`（编译产物）。理由：本轮要跑的是"语料 + 规则 + 参考实现"，上面这几份读完不影响读数。

## 他们的规则（原文见 `canonical.md` / `signing.md`）

1. 签名载荷 = 收据去掉 `sig`，加 `_sig_meta{key_id, alg}`，再做 JCS（RFC 8785）规范化，UTF-8 编码。
2. `canonical.md` 第 2 条：对象的键**按 UTF-16 码元顺序**排序。
3. 链：`parents` 是收据 `id` 的列表，父不存在即 `E_CHAIN_BROKEN`；签名不对即 `E_SIG_INVALID`。

## 已记下的一处分歧（不是猜的，是跑出来的）

他们的 `reference_impl.py` 排序键时写的是：

```python
keys = sorted((k for k in v if v[k] is not None), key=lambda k: [ord(c) for c in k])
```

`ord()` 是**码点**顺序，不是 UTF-16 码元顺序。两者在"补充平面字符 vs U+E000–U+FFFF"混合时不同。实测：`{"\uFF00":1,"a":3,"\U0001F600":2}` 他们的参考实现输出 `{"a":3,"＀":1,"😀":2}`，按他们自己 `canonical.md` 第 2 条应为 `{"a":3,"😀":2,"＀":1}`。**他们的语料里没有这种键**（06 那条向量的键全是 ASCII），所以这条分歧永远不会被他们自己的测试抓到。

我们按 RFC 8785 的 UTF-16 码元序，**跟他们规范原文一致、跟他们的参考实现不一致**。这句话只陈述实测到的差异，不构成"我们对他们错"的主张：两边都在自己的文档里说不一致的话，这是他们文档与实现之间的事。
