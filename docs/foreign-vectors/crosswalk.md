# 他们家五个分区，我们家逐格跑过什么

对象：`docs/foreign-vectors/chirindo-vectors-v1.json`（`LembaGang/chirindo` @ `a885f850`）。

这张表只回答一件事：**他们的每个分区，我们跑过没有、跑出来对不对得上**。不回答"谁更好"，也不给分——分数在尺子（`tools/repro_axis.py`）那边，那是四个文件名的事，跟语义覆盖无关。

| 他们分区 | 他们测什么 | 我们的实现 | 2026-12-03 实测 |
|---|---|---|---|
| `jcs_canonicalization` | 12 条 JCS 字节（含 UTF-16 键序、ES6 数字、NFC/NFD、空容器） | `uibc_core.canonical` / `independent_verifier.iverify` / `tools/verify-js` | 两条 Python 腿 **10/10** 可比向量（另 2 条无期望字节）；JS 腿 **9/10**（`2^53` 处拒，已登记） |
| `strict_parse` | 2 条必须拒：`2^53+1`、重复成员 | `uibc_core.aee._strict_payload_parse` | 判决 **2/2 拒**；理由词不同（他们分类码，我们一个笼统码 + 明细）；SP1 是按"不是 JSON 对象"拒的，不是按范围 |
| `key_binding` | RFC 7638 JWK 指纹 + 一个 jwks 文档 | `uibc_core.mcp_authz.jwk_thumbprint` | **对上了**：算出来 `NvrZE4r…vT0`，与他们发布的值同一串 |
| `receipt_chain` | genesis + 3 条收据 + checkpoint | `uibc_core.canonical` + 他们的 `contentOf` 规则（去掉 `sig` 再规范化） | **3/3 对上**：三条 entry hash 逐条相等，prev 链接全通，checkpoint head 等于最后一条 |
| `negative` | 4 条被篡改/畸形收据 | `uibc_core.ed25519.verify` | **N2 拒了**（S ≥ L 的签名）；N1/N3/N4 未跑（要真签名与解析过的公钥，本轮没造） |

## 结论（四句）

1. 逐字节能比的，只有规范化那一格：两条 Python 腿全对，JS 腿差一格且已登记。
2. 判决能比、理由词不能比的，是严格摄入那一格：2/2 都拒，但拒绝码体系不同，对齐要一张码表，不是改一行。
3. **键绑定与收据链这两格，本轮真跑通了**：他们用自己的实现导出 entry hash，我们用我们的规范化器按他们的规则重算，三条全等——这是第一次有外部实现的期望值被我们逐条命中，而不是自己跟自己对。
4. `negative` 只跑了不依赖真签名的那一条（N2）。另外三条要真签名和解析过的公钥，**没跑就不写跑过**。
