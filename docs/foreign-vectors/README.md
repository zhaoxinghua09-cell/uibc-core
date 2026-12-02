# 外来向量：出处与许可

`chirindo-vectors-v1.json` 是别人发布的向量文件，原样放宽在这里，只为了让本仓能在离线状态下把它们跑一遍。

- 来源：`https://github.com/LembaGang/chirindo`，`conformance/vectors-v1.json`
- 取用时的提交：`a885f850fbfbab35888a4daee15473dee94cacd3`（2026-12-03）
- 许可：Apache-2.0（该仓 `LICENSE` / `NOTICE`）
- 我们改了什么：**内容一个字节没改**；只是把换行统一成 LF（该仓 blob 本身就是 LF，Windows 检出时被转成 CRLF）。
- 我们加了什么：本说明文件，以及 `docs/foreign-vectors-crossrun.json`（跑出来的读数）。

用法：

```
python tools/foreign_vectors_crossrun.py --vectors docs/foreign-vectors/chirindo-vectors-v1.json --out docs/foreign-vectors-crossrun.json
```

口径说清楚：向量是他们的，期望哈希也是他们的，跑的人是我们。这证明"他们发布的字节与我们算出的字节相同"，不证明"他们跑过我们的文件"，也不是第三方对我们的测试。

同一份文件里有三类向量，本工具只比可比的：

- `jcs_canonicalization`：12 条，其中 10 条带 `sha256`，逐条比哈希；`V8`/`V9` 的 `sha256` 是 `null`（它们要的是"必须拒"，没有字节可比），本工具不算它们，也不假装算过。
- `strict_parse`、`negative`：需要收据级判器，不在本工具范围内。
