# `did:key` 不止 Ed25519：五类前缀、各自该有的关系、一份表

README 与 `docs/DID-LANDSCAPE.md` 里有句话说了两轮：「`did:key` 仅 ed25519-pub」。这句话在生态里早就不真——`did:plc` 的 rotation key 一律是 secp256k1，atproto 的名字服务用 P-256 做密钥协商。本轮把这句话改成事实：

| multicodec | 字节长度 | 文档里的类型 | 得到的关系 | 本构建 |
|---|---|---|---|---|
| `0xed` ed25519-pub | 32 | `Ed25519VerificationKey2020` | `authentication`, `assertionMethod` | 原有，未变 |
| `0xe7` secp256k1-pub | 33（压缩） | `Multikey` | `authentication`, `assertionMethod` | 新增，可验签 |
| `0x1200` p256-pub（varint `80 24`） | 33（压缩） | `Multikey` | `authentication`, `assertionMethod` | 新增，可验签 |
| `0xec` x25519-pub | 32 | `Multikey` | `keyAgreement` **仅此一项** | 新增，不声称认证 |
| `0x1201` p384-pub | 49（压缩） | `Multikey` | `authentication`, `assertionMethod` | 第 67 轮新增：**点必须落在曲线上**才出文档 |

两条设计上的选择，都写进代码注释而不是事后解释：

1. **x25519 不给 `authentication`。** 它是密钥协商键，任何签名都做不出来；给一个文档里背书不了的关系，比不给更糟。
2. **长度不符一律拒。** 规范说 length 不符 MUST raise `invalidPublicKeyLength`；"先按字节解出来看看"这种做法会让一个 31 字节的 secp256k1 键悄悄变成另一个点。

## 顺手拆掉的重复

上一轮 `did_plc.py` 自己抄了一份 multicodec 前缀表（`_KEY_PREFIXES`）和一份 base58 解码。两份表就会漂。本轮把表归到 `did.py::KEY_TYPES`，`did_plc._curve_key()` 改成调 `did.ecdsa_public_key()`，并加一条测试**读 `did_plc.py` 源码**：里面若再出现任何前缀字面量或 `_KEY_PREFIXES`，测试失败。

同一套解码现在被两处共用，且用公开值对上了：

- `zQ3shpKnbdPx…`（公开 atproto 日志里那把 secp256k1 rotation key）解析成 `Multikey`，`publicKeyMultibase` 与输入逐字符相同；
- `zDnaej28VnfL…`（同一条身份目录文档里那把 P-256 键）同样逐字符回环；
- 该日志第 0 条操作的签名，**改由 `did:key` 路径**（不再走 plc 私有解码）验过，且只有第 2 把钥匙能过——与上一轮的结论一致，说明换实现没换结论。

## 抓到的两处自己的错

- `did.py` 里 `did_key_from_ed25519` 被我"新增"了第二次，ruff 报重复定义；`_b58decode` 在 plc 里变成死代码还带着坏掉的格式串。两处都是删掉而不是留着。
- 写文件时一个文档字符串的收尾引号被吞掉，导致整份 `did.py` 语法不通（ruff 报了 130KB 的错误列表）。教训：**改核心文件后先 `ast.parse`，再看 lint**。

## 还没有的

- p384 的签验**从第 71 轮起是真的**（此前只有解码；上一版这里写的是"不做签名/验签"，已翻转，`tests/test_p384.py` 的断言同步翻）。仍不做的写在 `p384.SPEC` 里：`low-S`（FIPS 186-4 对 P-384 没有这条约定，既不假装有也不自造规则）、DER 的 BER 长格式（非 DER 最短编码，按名拒）。
- p384 的**小阶点**不另查：曲线余因子为 1，任何落在曲线上的点都在群里（这条写进 `p384.SPEC`，不是省略）。
- 仍只做文档推导与验签，不做 `did:key` 到其他方法的等价判定。
- `document_ed25519_key()` 仍然只认 Ed25519：靠它取键的老路径（seal 验签）不变，新曲线走 `ecdsa_public_key()`。

## 第 67 轮：p384 从"点名拒"变成"检查过"

点名拒是诚实的，但它同时是一个"这里什么都没检查"的地方：49 字节被拒的理由是前缀，构建从来不需要知道一个压缩的 P-384 点意味着什么。直接认前缀会把同一个缺陷往右挪一格——一个因为没人看而被带下去的值。

所以 `uibc_core/p384.py` 做的是"看"：曲线域参数、点加、标量乘、压缩点解码（`0x02/0x03` 选两个平方根之一）、`compress()`、`jwk()`。`did.py` 里 `did_key_from_raw` 查长度之后，**在出文档那一步**再调 `p384.decompress(raw)`；点不落地就没有文档，而不是有一份带着永远用不了的键的文档。

拒绝的四类，各自带名字：

- 前缀 `0x04/0x06/0x07`（未压缩/混合），**先于长度判定**报出来——否则 97 字节的未压缩点会被报成"长度不对"，读的人会以为"只要 49 字节就行"。
- `x ≥ P`：长度和前缀都对，但不是域元素；当成域元素用等于悄悄模 P 化简。
- `x` 不是任何点的横坐标（`x³-3x+B` 非二次剩余）。
- 49 字节零：前缀 `0x00` 直接判掉。

读数是 24 条新测试，其中一条对 `cryptography` 交叉校验：库压出来的点与本模块压出来的字节逐位相同；`did:key` 串解回的公钥坐标与库里那把钥匙的坐标相等（`private_value` 固定成 `0xABCDEF`，失败可复现而不是随机偶发）。
- 只做文档推导与验签，不做 `did:key` 到其他方法的等价判定。
- `document_ed25519_key()` 仍然只认 Ed25519：靠它取键的老路径（seal 验签）不变，新曲线走 `ecdsa_public_key()`。

## 来源

* did:key Method v0.9，multicodec 表（`0xe7` 33 / `0xec` 32 / `0xed` 32 / `0x1200` 33 / `0x1201` 49）与 `invalidPublicKeyLength`：
  `https://w3c-ccg.github.io/did-key-spec/`
* 同规范的 verification method 类型与 `publicKeyMultibase` / `publicKeyJwk` 两条渲染路径：
  `https://raw.githubusercontent.com/w3c-ccg/did-key-spec/main/index.html`
* 公开值：`tests/fixtures/plc_log.json`（2026-12-12 取自 `plc.directory/<did>/log/audit`），以及该身份目录文档 `https://plc.directory/did:plc:ewvi7nxzyoun6zhxrhs64oiz` 中的 `#atproto`（secp256k1）与 `#atproto_kem`（P-256）两项。
