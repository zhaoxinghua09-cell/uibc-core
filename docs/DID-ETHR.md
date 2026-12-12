# did:ethr：标识那一半，离线做完了

2026-12-12。`did:ethr` 长期挂在"接不上"的名单上，理由是"文档由 ERC-1056 注册表事件拼出来，要 RPC"。这个理由本身没错，也保留。错的是从它推出的结论：**标识根本不在链上**。

`did:ethr:0x<40 hex>` 命名一个地址；`did:ethr:0x<66 hex>` 命名一把压缩 secp256k1 公钥，它的地址可以算出来。两件事都不需要网络，任何人都能多年后逐字节复现。

## 1. 现在能给出的判定

| 项 | 判定 |
|---|---|
| 标识形状（地址 / 压缩公钥） | 校验，不符即拒 |
| 网络段（命名网络、`0x<chain-id>`、缺省 mainnet） | 校验，`chain_id` 为十进制数用于 CAIP-10 |
| EIP-55（混合大小写时的校验和） | 校验，错则拒并**报出正确拼写** |
| 公钥 → 地址推导 | `keccak256(uncompressed x‖y)[-20:]`，本仓自己算 |
| 文档（`#controller`、公钥型的 `#controllerKey`） | 按规范最小形态生成 |
| ERC-1056 注册表状态（owner / delegate / attribute / service） | **不查**，需 RPC；`verdict()` 返回 `INCONCLUSIVE` 并写明 |
| 网络是否活着 | 不查 |

`verdict()` 不返回一个"看起来完整"的文档然后让你以为解析过了——它明说没读注册表。

## 2. 规范原文里被当成硬条文的两个坑

**(a) `network-chain-id = "0x" *HEXDIG` 的 `*` 允许零个十六进制位。** 也就是 `did:ethr:0x:<address>` 在 ABNF 上是合法的，但它指不出任何链。本仓拒，报"`0x` 后面没有 chain id"。同理 `0x0` 拒：EIP-155 的 chain id 从 1 开始。

**(b) 标识"大小写不敏感"，但 EIP-55 的混合大小写是一个关于字节的主张。** `0x5Aeb6053…` 与 `0x5aAeb6053…` 是 40 个相同的十六进制字符、两个不同的字符串；除了校验和，没有任何东西能告诉你哪个是抄错的。所以：

- 全小写、全大写：接受（EIP-55 对两者都豁免，因为它们不携带校验和信息）；
- 混合大小写：必须过校验和，不过就拒，并报出期望的拼写。

## 3. 上游同一件事怎么做的（核过，不是猜）

`decentralized-identity/ethr-did-resolver` @ `6e0bd4770249`：

- `helpers.ts:14` 的 `identifierMatcher = /^(.*)?(0x[0-9a-fA-F]{40}|0x[0-9a-fA-F]{66})$/` —— 对大小写完全放开，错校验和的写法在正则这一层是**通过**的。
- 校验和是靠 `helpers.ts:216` 的 `getAddress(id)`（ethers）抛异常实现的。所以拒绝确实存在，但它以"解析过程中抛了个异常"的形态出现，不是对标识本身给出的回答。
- 公钥→地址用的是 ethers 的 `computeAddress`；本仓是在自己仓库里算的（`uibc_core/keccak.py` + 一次模平方根），没有依赖。

这条写在这里而不是写成"竞品不做"：竞品做，只是形态不同。差异是可核对的，不是修辞。

## 4. Keccak-256 为什么自己实现

以太坊用的是 SHA-3 竞赛提交时的 Keccak-256：rate 1088、容量 512、填充字节 `0x01`。NIST 后来把填充改成 `0x06` 并叫它 SHA3-256；两者只共用置换，输出毫无关系。`hashlib.sha3_256` **不是**这个函数，用它算地址，每一把钥匙都会得到另一个地址，而且看起来完全正常。

`uibc_core/keccak.py` 是纯标准库（无 `pycryptodome`），`tests/test_keccak.py` 用公开常量钉住空串（`c5d246…`）、`abc`、fox 句子、以及 135/136/137 字节三个 rate 边界，并有一条专门断言"它不等于 `hashlib.sha3_256`"。

## 5. 读数

| 项 | 读数 |
|---|---|
| `tests/test_keccak.py` | 9 passed（6 个常量 + 空串 + 非 SHA3 + 类型/bytearray） |
| `tests/test_did_ethr.py` | 23 passed |
| EIP-55 官方向量 | 4 条逐字符复现 |
| 生成元 → 地址 | `0x7E5F4552091A69125d5DfCb7b8C2659029395Bdf`（私钥 1 的公开地址） |
| 规范三条等价写法 | `did:ethr:mainnet:…` / `did:ethr:0x1:…` / `did:ethr:…` 同一 `blockchainAccountId` |

## 6. 还没做的

- 注册表解析：owner / delegate / attribute / service，需要 RPC 端点；本仓不发链上请求。
- `ecrecover`：`EcdsaSecp256k1RecoveryMethod2020` 的验签要恢复公钥，本仓没做；所以 `did:ethr` 目前能验"标识对不对"，不能验"这个签名是不是它签的"。
- 命名网络只认规范列的两个（`mainnet`、`goerli`）；`sepolia` 这类要写 `0x<chain-id>`，写名字会被拒并提示。
