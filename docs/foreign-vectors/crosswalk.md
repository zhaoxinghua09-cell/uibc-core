# 他们家五个分区，我们家逐格跑过什么

对象：`docs/foreign-vectors/chirindo-vectors-v1.json`（`LembaGang/chirindo` @ `a885f850`）。

这张表只回答一件事：**他们的每个分区，我们跑过没有、跑出来对不对得上**。不回答"谁更好"，也不给分——分数在尺子（`tools/repro_axis.py`）那边，那是四个文件名的事，跟语义覆盖无关。

| 他们分区 | 他们测什么 | 我们的实现 | 2026-12-03 实测 |
|---|---|---|---|
| `jcs_canonicalization` | 12 条 JCS 字节（含 UTF-16 键序、ES6 数字、NFC/NFD、空容器） | `uibc_core.canonical` / `independent_verifier.iverify` / `tools/verify-js` | 两条 Python 腿 **10/10** 可比向量（另 2 条无期望字节）；JS 腿 **9/10**（`2^53` 处拒，已登记） |
| `strict_parse` | 2 条必须拒：`2^53+1`、重复成员 | `uibc_core.aee._strict_payload_parse` | 判决 **2/2 拒**；理由词不同（他们分类码，我们一个笼统码 + 明细）；SP1 是按"不是 JSON 对象"拒的，不是按范围 |
| `key_binding` | RFC 7638 JWK 指纹 + 一个 jwks 文档 | `uibc_core.mcp_authz.jwk_thumbprint` | **对上了**：算出来 `NvrZE4r…vT0`，与他们发布的值同一串 |
| `receipt_chain` | genesis + 3 条收据 + checkpoint | `uibc_core.canonical` + 他们的 `contentOf` 规则（去掉 `sig` 再规范化） | **3/3 对上**：三条 entry hash 逐条相等，prev 链接全通，checkpoint head 等于最后一条 |
| `negative` | 4 条被篡改/畸形收据 | `uibc_core.ed25519.verify` + 按他们五步写的适配层 | **N1 用他们原字节：拒（签名）；N2 拒（S ≥ L）；N3 断开在 seq2，两条信号都在（prev_hash 不符 + seq 不连续）；N4 在绑定阶段就拒**——N3/N4 是他们只给了描述、我们自造的样本，见 `docs/foreign-negative-receipts.json` |

## 结论（四句）

1. 逐字节能比的，只有规范化那一格：两条 Python 腿全对，JS 腿差一格且已登记。
2. 判决能比、理由词不能比的，是严格摄入那一格：2/2 都拒，但拒绝码体系不同，对齐要一张码表，不是改一行。
3. **键绑定与收据链这两格，本轮真跑通了**：他们用自己的实现导出 entry hash，我们用我们的规范化器按他们的规则重算，三条全等——这是第一次有外部实现的期望值被我们逐条命中，而不是自己跟自己对。
4. `negative` 四格都跑到了，但**证据等级不一样**：N1 是他们给的原字节（签名明知是编的，测的是我们拒的理由对不对）；N2 用原签名喂原语；N3、N4 他们只给了描述、没给字节——他们的字节里签名全是编的，签名那一关会先响，把链/绑定那一关盖掉，所以这两条只能自造样本。自造样本能证明"这一关存在且顺序对"，**不能证明他们的字节**。
