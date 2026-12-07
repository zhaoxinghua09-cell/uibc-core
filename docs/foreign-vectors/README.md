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

---

## 每个家族是什么，以及有没有读数

| 家族 | 是什么 | 有读数吗 |
|---|---|---|
| `chirindo-vectors-v1.json` | 别人发布的一份单文件向量表（见上文） | 有：`docs/foreign-vectors-crossrun.json`，只比可比的 10 条 |
| `ccs-canonicalization-v1` | 2 个用例目录，各带 `expected.json`、`canonical.jcs`、`signature.sig` | 有：`docs/ccs-canonicalization-crossrun.json`，20/20 断言 |
| `ccs-v140-conformance` | 66 个用例目录，覆盖允许、拒绝、链、篡改、跨字段 | 有：`docs/ccs-v140-receipts-crossrun.json`，66/66 一致 |
| `ccs-detached-sig-v1` | 分离签名：允许、缺签名、载荷被改、签名被改，各一份 | **没有读数**。字节在这里，用来给"拒绝要拒绝得对"留素材；谁读它、读到什么程度，没有任何文件写过 |
| `ccs-mustfail-v1` | 必须失败的用例集合 | **没有读数**。同上 |
| `agent-receipts-v0.1` | 从 npm 包 `agent-receipts@0.1.0` 取的第三方语料（其仓库不公开） | **没有读数**。只有出处与许可 |

最后三行是这份清单里唯一诚实的地方：**它们在这里，但没有任何读数证明它们被跑过**。写下来的目的是让"没有读数"成为一个已知状态，而不是一个默认假设。`tests/test_foreign_vector_cases_match_their_readings.py` 会检查前三个家族的用例目录与读数**双向一致**（新加一个用例目录而不出读数 → 红），并检查这三行里点到的家族确实被本页点到。

口径：向量是他们的，期望结果也是他们的，跑的人是我们。这证明"我们算出的字节与他们的期望一致"，不证明他们跑过我们的实现，也不是第三方对我们的测试。
