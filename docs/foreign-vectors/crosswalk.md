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

## 第二份语料：agent-receipts v0.1（npm 包，仓库私有）

不同的厂商、不同的收据形状（`{"v":"0.1", ...}`，签名载荷里把 `sig` 换成 `_sig_meta`）。同一张尺子：**他们的规则跑在我们的代码上，判决对不对**。

| 项 | 他们给的东西 | 我们跑出来 |
|---|---|---|
| 8 条用例（6 正 2 负） | 每条一个 `.expected.json`，写着签名载荷的 sha256、签名、应报的错误码 | 载荷 sha256 **8/8**；签名判决 **8/8**；错误码 **8/8**（`E_SIG_INVALID`、`E_CHAIN_BROKEN`） |
| 链（`parents` 存收据 id） | 02 正常三链、08 中间那条父不存在 | 我们按"父 id 不在集合里即断"判，08 正确报 `E_CHAIN_BROKEN` |
| 他们自己的参考实现 | `reference_impl.py verify-all` | 我们也跑了：8 passed / 0 failed（需 pynacl 1.6.2） |

**顺手量出他们自家的两个口子**（是他们文档与实现之间的事，不是我们的主张）：

1. `canonical.md` 第 2 条要 UTF-16 码元序，`reference_impl.py` 用的是 `[ord(c) for c in k]`（码点序）。键混了补充平面与 U+E000–U+FFFF 时两者不同；他们语料里没有这种键，所以永远抓不到。
2. 他们的 `verify_all` **根本不读** `expected_signing_payload_sha256`——只比签名错误码。也就是说他们自己的规范化实现坏了，自己的合规跑仍然会全绿。

读数：`docs/agent-receipts-crossrun.json`；出处与改动说明：`docs/foreign-vectors/agent-receipts-v0.1/README.md`。

## 第三份语料：ccs-conformance-vectors / canonicalization-v1

这份不是产品自己的语料，是第三方专门造的**对抗性**向量集：打 RFC 8785 的两个经典坑（整数 `-0` 字面量、数值与其字符串形式混淆）。它的关键设计是——**把非合规实现的预像字节直接发布**（`rejected-literal.json`、`confusion-*.json`），外加一条对非合规预像的真签名。于是测"拒绝"不必自己造坏规范化器。

| 项 | 读数 |
|---|---|
| 断言（我们的原语能判的） | **20/20**（规范字节 hex/utf8/sha256、`canonical.jcs` 文件字节、原始输入 sha256、正签名 VALID、正签名在 rejected-literal 与每个 confusion 上 INVALID、negzero 的负签名在 rejected 上 VALID 在规范上 INVALID） |
| 他们的 manifest | **16/16 钉住并核对通过**；磁盘上没有被 manifest 漏掉的文件 |
| 跨案例控制 | 两个案例规范字节不同、签名字节不同 |
| 他们自己的检查器 | 81/81 检查、2/2 案例全过（要 `jcs` + `cryptography`，不进我们 CI） |

**没跑**：`detached-sig-v1`、`mustfail-v1`、`l3-rollback-evidence-v0.1`、`v1.4.0-conformance` —— 那四组考的是他们 CCS 的准入语义，不是我们这一层。

读数：`docs/ccs-canonicalization-crossrun.json`；出处：`docs/foreign-vectors/ccs-canonicalization-v1/PROVENANCE.md`（**他们的 `README.md` 一字未动**，manifest 钉着它的 sha256）。

## 同一片语料，门的顺序

上一节说的是判决对不对；这一节说判决是**哪个门**给的。

| 门 | 这一片上的触发 |
|---|---|
| G1 信封字节本身是 JCS 规范 | **4/4 触发**——他们是两空格缩进打印，我们要求原字节即规范；若让它判决，`allow` 会被读成 FAIL（**一个假阴性**） |
| G2 能解析、拒重复成员 | 0/4 |
| G3 `signed_payload` 字符串对自身对象规范 | 1/4（`payload-tamper`：多一字节，载荷不再是 JSON） |
| G4 载荷等于信封本体 | 1/4（同上） |
| G5 指纹绑定 | 0/4 |
| G6 签名对载荷原串验过 | 3/4 |

结论：他们的**信封不规范、载荷规范**，而我们的严格门是针对包（package）的，不是针对收据的。把两者混同，代价是拒掉一份有效收据。读数：`docs/ccs-detached-sig-gate-order.json`。

## 从工具搬进产品：`uibc_core.receipt_only`

前两节在说判决与门序；这一节把它搬进会被调用的代码里。

| 项 | 读数 |
|---|---|
| 入口 | `uibc_core.receipt_only.verify_detached_receipt(a, b)`，只读，不碰 `verify()`/包路径 |
| 他们四例 | **4/4 形状对上**，判决互不相同：`SELF_DECLARED_KEY_MATCHES` / `PAYLOAD_UNPARSEABLE` / `INVALID_SIGNATURE` / `MISSING_SIGNATURE` |
| 词表差异 | 他们的 `FAIL` 在我们这里分成两种原因；他们的 `ERROR` 对应我们的 `MISSING_SIGNATURE` 且 `not_judged: true` |
| 不声称 | 成功路径也写 `provenance: false`——密钥是收据自带的，铸一份自洽收据是免费的 |
| 自造六个门 | 谎报指纹 / 签后改本体 / 加空格载荷 / 重复成员 / 短签名 / 任意密钥铸造，14 条测试全绿 |

读数：`docs/ccs-detached-sig-entry.json`；说明：`docs/RECEIPT-ONLY.md`。

迁移台账：哪些外来读数进了产品代码、哪些只在 `tools/`，见 `docs/FOREIGN-TO-PRODUCT.md`（由 `tools/foreign_to_product.py` 重建，测试锁逐字节）。

| mustfail-v1（准入） | 15 向量 / 14 MUST-FAIL + 1 对照；我们只对 `MF-S05` 的 `receipt_offer` 发判决（拒绝，`algorithm_allowlist` → `KEY_BINDING_MISMATCH` → `MISSING_SIGNATURE`），其余 14 个不判——对象是工具调用 | `docs/CCS-MUSTFAIL-COVERAGE.md`、`docs/ccs-mustfail-coverage.json` |

| v1.4.0-conformance（签收据） | 66 案例（6 valid / 60 invalid）；我们跑 JCS+验签+公钥绑定三项：正例 6/6 过，负例只拦 4/60，56 个缺口按组点名（结构 39/时间 7/哈希 7/跨字段 5/链 5/重放 2） | `docs/CCS-V140-RECEIPTS.md`、`docs/ccs-v140-receipts-crossrun.json` |
