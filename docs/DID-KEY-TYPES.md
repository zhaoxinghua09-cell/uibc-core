# `did:key` 不止 Ed25519：四类前缀、各自该有的关系、一份表

README 与 `docs/DID-LANDSCAPE.md` 里有句话说了两轮：「`did:key` 仅 ed25519-pub」。这句话在生态里早就不真——`did:plc` 的 rotation key 一律是 secp256k1，atproto 的名字服务用 P-256 做密钥协商。本轮把这句话改成事实：

| multicodec | 字节长度 | 文档里的类型 | 得到的关系 | 本构建 |
|---|---|---|---|---|
| `0xed` ed25519-pub | 32 | `Ed25519VerificationKey2020` | `authentication`, `assertionMethod` | 原有，未变 |
| `0xe7` secp256k1-pub | 33（压缩） | `Multikey` | `authentication`, `assertionMethod` | 新增，可验签 |
| `0x1200` p256-pub（varint `80 24`） | 33（压缩） | `Multikey` | `authentication`, `assertionMethod` | 新增，可验签 |
| `0xec` x25519-pub | 32 | `Multikey` | `keyAgreement` **仅此一项** | 新增，不声称认证 |
| `0x1201` p384-pub | 49 | — | — | **点名拒**，不是顺手拒 |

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

- p384 只被点名，没实现（`cryptography` 支持 SECP384R1，但签名编码（48 字节 r‖s）与关系怎么给，规范没给可用向量，不猜）。
- 只做文档推导与验签，不做 `did:key` 到其他方法的等价判定。
- `document_ed25519_key()` 仍然只认 Ed25519：靠它取键的老路径（seal 验签）不变，新曲线走 `ecdsa_public_key()`。

## 来源

* did:key Method v0.9，multicodec 表（`0xe7` 33 / `0xec` 32 / `0xed` 32 / `0x1200` 33 / `0x1201` 49）与 `invalidPublicKeyLength`：
  `https://w3c-ccg.github.io/did-key-spec/`
* 同规范的 verification method 类型与 `publicKeyMultibase` / `publicKeyJwk` 两条渲染路径：
  `https://raw.githubusercontent.com/w3c-ccg/did-key-spec/main/index.html`
* 公开值：`tests/fixtures/plc_log.json`（2026-12-12 取自 `plc.directory/<did>/log/audit`），以及该身份目录文档 `https://plc.directory/did:plc:ewvi7nxzyoun6zhxrhs64oiz` 中的 `#atproto`（secp256k1）与 `#atproto_kem`（P-256）两项。
