# 他们家五个分区，我们家对得上哪些

对象：`docs/foreign-vectors/chirindo-vectors-v1.json`（`LembaGang/chirindo` @ `a885f850`）。

这张表只回答一件事：**他们的每个分区，我们有没有能跑的东西**。不回答"谁更好"，也不给分——分数在尺子（`tools/repro_axis.py`）那边，四个文件名的事情，跟语义覆盖无关。

| 他们分区 | 他们测什么 | 我们家对得上的 | 覆盖到什么程度 |
|---|---|---|---|
| `jcs_canonicalization` | 12 条 JCS 字节（含 UTF-16 键序、ES6 数字、NFC/NFD、空容器） | `uibc_core.canonical`、`independent_verifier.iverify`、`tools/verify-js` | **逐条比过哈希**：两条 Python 腿 10/10 可比向量（另 2 条无期望字节），JS 腿 9/10（`2^53` 处拒），见 `docs/foreign-vectors-crossrun.json` |
| `strict_parse` | 2 条必须拒：`2^53+1`、重复成员 | `uibc_core.aee._strict_payload_parse` | **判决对得上（2/2 拒），理由词不同**：他们 `unsafe_number`/`duplicate_member`，我们统一 `payload-not-ijson` + 明细；且 SP1 是裸数字，我们按"不是 JSON 对象"拒，不是按范围拒，解析层单独看是放过的 |
| `key_binding` | RFC 7638 JWK 指纹 + 一个 jwks 文档 | 我们多个模块里有 `thumbprint`（`mcp_authz`、`agent_card_receipt`、`key_revocation_list`、`revocation_delta`、`cli`） | **有代码，没比过**：本轮没有把他们那一个 `rfc7638_thumbprint` 喂进来算 |
| `receipt_chain` | 一条 genesis + receipts 列表 + 签名公钥 | `uibc_core.chain`、`merkle`、`tlog`、`translog` | **有实现，没比过**：他们的收据格式与我们不同（`evidence.action/1`），链不通用，比字节没有意义，能比的是"同一批叶子算出的根" |
| `negative` | 4 条被篡改的收据（改判决、改链等） | `verify.py` 的各 S 检查 + 我们的 negative 语料 | **有判器，没比过**：要在他们的收据上跑我们的判器，得先写一个适配层，本轮没做 |

## 结论（就说这三句）

1. 能逐字节比的，只有规范化那一格：两条 Python 腿全对，JS 腿差一格且已登记。
2. 能比判决、不能比理由词的，是严格摄入那一格：2/2 都拒，但我们的拒绝码是**一个笼统码 + 明细**，他们的是**分类码**——要真的对齐，得有一张码表，不是改一行。
3. 剩下三格（键绑定、收据链、negative）我们**有实现、没比过**。这三格是本轮之后的活，不写"已覆盖"。
