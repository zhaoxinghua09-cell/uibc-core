# `did:plc`：标识符就是摘要，这一条能被外人离线重算

`did:plc` 是 AT Protocol 的身份标识，2022 年起由 Bluesky 启用，规范称已有超过 4000 万个账号用它。它是这里接过的**第一个标识符本身带算术的方法**——不是形状校验，而是可复算的绑定：

```
did:plc:<base32(SHA-256(DAG-CBOR(创世操作)))[:24]>
```

规范原文（`did-method-plc` 仓库 `website/spec/v0.1/did-plc.md`）：

> The DID itself is derived from the hash of the first operation in the log, called the "genesis" operation. The signed operation is encoded in DAG-CBOR; the bytes are hashed with SHA-256; the hash bytes are `base32`-encoded … and that string is truncated to 24 chars …

所以一个 `did:plc` 字符串和创建它的那条操作，被算术绑在一起；任何人在任何年后都能离线重算，不需要目录服务器。

## 落了什么（`uibc_core/did_plc.py`，23 条测试）

| 层 | 规则 | 怎么做 |
|---|---|---|
| 语法 | 段长 24，整体 32，仅小写 base32 字母表 `a-z2-7`（因此 `0 1 8 9` 不出现），不归一化大写 | 逐条拒，并说清是哪一项不满足 |
| 规范编码 | DAG-CBOR 确定性形式：map 键**先按编码长度、再按字节序**；整数取最短形式 | `encode_dag_cbor()` |
| 摘要一：CID | CIDv1 + dag-cbor(0x71) + sha256(0x12) + multibase base32（`b…`） | `operation_cid()` |
| 摘要二：标识符 | 同一个 SHA-256，取 base32 前 24 字符 | `identifier_from_operation()` |
| 签名 | ECDSA-SHA256，raw `r‖s` 64 字节，base64url 无填充且尾位为零，必须 low-S；被签字节是**去掉 `sig` 字段**的 DAG-CBOR | `_decode_signature()` / `_verify_with()` |
| 整条日志 | 逐条 CID、逐条 `prev` 链接、逐条签名 | `log_is_a_chain()` |

## 两处只有做出来才知道的细节

1. **标识符哈希的是含 `sig` 的操作，签名哈希的是不含 `sig` 的。** 两种读法都试过，只有这一种能复现公开值；写进模块文档字符串与 `docs/PLC.md`，不靠记忆。
2. **`prev` 在签名覆盖的字节里。** 因此"改历史"不是改一个字段，而是必须重签——`did:plc` 的 72 小时恢复窗口之所以有意义，靠的就是这条。测试里把 `prev` 改指向首条操作，签名立刻验不过，并且报出**位置 2**。

## 用的公开钉

`tests/fixtures/plc_log.json` 是一条公开身份的 4 条操作（2026-12-12 从 `plc.directory/<did>/log/audit` 取回，原样保留；裸请求曾返回 503，带 `User-Agent` 才 200）。用途只有一个：**这些 CID 是别人的编码器算的**，如果本模块的键序、整数形式、base32 或签名读法有一处错，这四个字符串就出不来。

| 位置 | 复现的 CID | 签名者 |
|---|---|---|
| 0（创世） | `bafyreibfvkh3n6od…` | 第 2 把 rotation key |
| 1 | `bafyreihljrd4zlm…` | 第 2 把 |
| 2 | `bafyreihevsrjgmed…` | 第 2 把 |
| 3 | `bafyreibubop456c…` | 第 2 把 |

四条全过：CID 逐位复现、`prev` 首尾相接、签名全部验过；`log_is_a_chain()` 返回 `VERIFIED`。

关于夹具只说一句：号本身是公开的，本仓**不主张**它属于谁，也没做任何归属查询。

## 判定上限与"证明了什么"

`verify_operation()` 只有三件事同时成立才给 `VERIFIED`，并把 `proven` 逐条写出来：

1. 标识符确实等于这条操作的摘要（创世才成立；更新操作走 `genesis=False`，不比标识符）；
2. 出版 CID 与本地重算一致（调用方给了才比）；
3. 签名能由**它自己列出的** rotation key 验过，且 low-S、尾位为零、64 字节。

同时 `not_proven` 永远带三条，不打折：

- 目录服务器**有没有接受**这条操作（注册表的事实）；
- 签名时那把 rotation key **是否持有**它声称的权限（历史授权）；
- 任何 handle / `at://` 名字**是否解析**到这个 DID。

换句话说：`VERIFIED` 证的是"自洽"——标识符是这条操作的摘要，这条操作由它自己点名的钥匙签过。它不证"这个身份被发过"。上一轮 LEI 的上限是"校验位只证字符串错"，这一轮的上限是"摘要只证字符串与操作对上"——两件事同构。

## 来源

* `did-method-plc` 规范 v0.1（标识符语法、DAG-CBOR 推导、签名编码、low-S、`prev` 为 CID、rotation key 仅 secp256k1/P-256）：
  `https://raw.githubusercontent.com/did-method-plc/did-method-plc/main/website/spec/v0.1/did-plc.md`
* 方法总述（4000 万账号、2026 年 PLC Organization 中立托管）：
  `https://atproto.com/specs/did-plc`
* 目录服务器实测（文档与操作日志，2026-12-12）：
  `https://plc.directory/did:plc:ewvi7nxzyoun6zhxrhs64oiz` 与 `…/log/audit`
