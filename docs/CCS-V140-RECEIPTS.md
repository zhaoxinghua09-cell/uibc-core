# 他们的签收据语料：我们的五项检查跑到哪一步

`ccs-conformance-vectors/vectors/v1.4.0-conformance` 是这一层真正的问题：66 个案例
（6 个 valid、60 个 invalid），Ed25519 + JCS，收据、签名输入、签名、公钥都在用例目录里，
格式不用猜。

我们跑四项：**结构表**（从他们 6 个正例学出的字段与类型）、**五个声明哈希重算**、
**JCS 重建**（收据去掉 `signature` 后规范化，与随附的 `signing-input*.jcs`
逐字节比较）、**Ed25519 验签**（用随附的公钥验那些字节）、**收据内公钥绑定**
（收据里的 `public_key` 解码后必须就是随附那把钥）。

## 读数

- manifest 513/513 哈希一致，缺 0，不符 0。
- 案例 66（valid 6 / invalid 60）；有收据可比的 66，无收据（链与重放类，收据另有编号）0。
- 我们的判决与他们的判决一致：**66/66**。
- **6 个 valid 全过**（6/6）；**60 个 invalid 里我们只拦住 60 个**，其余 0 个在我们的五项检查下是"签名有效、字节规范、公钥绑定"——会被我们放行。

结构表不是抄他们散文，而是**从他们自己的 6 个正例里学出来的**：字段集合、每字段允许的类型、
非负数值字段。学出来的表不可能错杀他们的正例（6/6 仍全过），它只能去拦那些键与类型离开这两种形状的负例。

阅读时请注意：66/66 不等于「比他们强」。它等于「他们列出的 60 条负例，我们都有了对应的判据」；其中两条链用例的理由与他们的标签不对齐，一条规则没有正例验证——这两件都写在下面，而不是留在分数里。

## 五个声明哈希：能重算几个、算到了几条链

`request_hash` = JCS(`{tool, tool_call_id, args}`)；`params_hash` = JCS(`{tool, param_keys}`，键排序)；
`config_hash` = JCS(配置信封)；`response_hash` = JCS(响应体)；`args_digest` = JCS(工具参数)。
五个式子**全部在 6 个正例上反推出来并按位对上**，不是从他们散文里读的。


覆盖必须数清而不是「已实现」一句了事：五样全可算的链 32 条，只算得出一处的 30 条，一处都算不了的 11 条——哈希检查只对能算的部分负责，其余记 `input_underivable`，不拿「已实现」掩盖「只覆盖 1/4」。
`config_hash` 还带一个自带前提：`receipt_ttl_seconds` 不在收据里，我们从他们 11c 的配置信封读到
`86400` 并当常量，所以配置检查只在 ttl 真是这个值时才成立——这条写进读数而不是藏起来。

还有一个自己踩的坑：链用例的旁文件带编号（`tool-args-2.json` 配 `receipt-2.json`），
我起初按无编号的 `tool-args.json` 取，结果 44 条链「只算得出一处」，看着像覆盖不足、其实是取错了文件——
取错文件还会给出错误的通过。按收据后缀取之后，满算的链从 0 条变成 32 条；这条写进测试（`suffix` 用例）。

## 时间语义：四条关系，和一个类型教训

`expires_at ≥ issued_at`、`issued_at ≤ timestamp`、`|timestamp − verified_at| ≤ max_clock_skew`、
`verified_at ≤ expires_at + max_clock_skew`。偏移量取自收据自己的 `max_clock_skew`，
**不拿本机时钟比**——拿本机时间去判一份固定向量，会随跑它的日期变红变绿。
08 组五个负例于是全部按时间关系拦住：`08a` 过期早于签发、`08c` 签发晚于时间戳、
`08b`/`08d` 偏移越界（`08d` 是 30.000001 秒对 30 秒的边界）、`08e` 验后过期 2505600 秒。

顺带一个类型教训：他们 `08a`/`08c` 把时间写成 ISO-8601 字符串，其余用例写成 epoch 浮点。
结构表只见过浮点，起初把这两条判成「类型不符」——判决碰巧同为 invalid，但**理由不是他们的理由**，
而且如果将来出现一条用 ISO 的 valid，我们会错杀。改法是：四个时间字段只要有任何一个可解析的时间值就认，
不再限类型。改完结构从 39 降到 37、时间语义 5 条，归因才对得上。

## 三条字符串规则：算法白名单、空 nonce、重放 nonce

他们用一句话给出一条规则，这三条都能直接判：`signing_algorithm` 只认 `Ed25519`（他们的语料只发这一种，白名单因此只有一项——这是限制而不是宣称：若他们将来发 Ed448，我们会拒到名单放宽为止）；`nonce` 不得为空；同一案例里两条收据用同一个 nonce 即重放。三条各拦住一个：`09b`（`ES256`）、`12b`（空串）、`12a`（同 nonce 两次）。
注意 `09b` 的签名本身是真的——收据上写着 `ES256`，底下却是有效的 Ed25519 签名。也就是说，验签通过不等于他们说的是真的算法；这是我们第一次必须按声明而不是按结果拒绝。

## 链与跨字段：66/66 之后必须说清的三件事

**第一件：他们的 `10b` 里没有它标签说的那个缺陷。** 全部链用例的收据里 `prev_receipt_digest` 都是 `null`，所以「prev 哈希不符」根本读不到收据上；能读的只有 `chain.json`，而它给的期望摘要 `sha256:dbdfa699…` 恰好等于 receipt-1 的真实摘要（我们按 JCS 去签名重算，一致）。也就是说，按他们自己的材料，`10b` 的 prev 是「锚得住」的。真正不符的是序列：`10b` 的 receipt-2 写着 sequence 2，前一条是 0。同一处缺口也出现在 `10c`。

**第二件：`10a`/`10b`/`10c` 三条里有三条都被序列缺口拦住，只有 `10a` 的标签与理由一致。** 我们照实记：`10a` 命中它自己的理由；`10b`/`10c` 判决对、但我们先命中的是序列缺口，`10c` 的 trace_id 不一致我们同时也检出并记在 `chain_check.violations` 里。这不是「全对」，是「判决全对、理由两条不对齐」。

**第三件：有一条规则没有任何正例验证过。** `sandbox: true` 与 `environment: production` 并存算自相矛盾，出自他们 `05b` 的一句话；6 个正例没有一个带运行时上下文，所以这条只被它的负例检验过，风险写在读数里（`cross_field_rules_without_a_positive`）。另两条有正例撑着：deny 判决必须带 `{blocked: true}` 包络（正例 `02`），`linked_l1_receipt_digest` 必须等于被链接 L1 收据的 JCS 去签名摘要（正例 `06a`/`06b`/`06c` 三条都验过）。

## 缺口：他们靠哪一组拦住的那 0 个


## 按族

| 族 | 案例 | 一致 | 不一致 | 未比 |
|---|---|---|---|---|
| 01-allow | 1 | 1 | 0 | 0 |
| 02-deny-pre-admission | 1 | 1 | 0 | 0 |
| 03-chain-of-3 | 1 | 1 | 0 | 0 |
| 04-tampered-negative | 1 | 1 | 0 | 0 |
| 05-cross-field-semantic | 4 | 4 | 0 | 0 |
| 06-l2-behavior | 4 | 4 | 0 | 0 |
| 07-structure-negatives | 36 | 36 | 0 | 0 |
| 08-temporal-negatives | 5 | 5 | 0 | 0 |
| 09-identity-negatives | 3 | 3 | 0 | 0 |
| 10-chain-negatives | 5 | 5 | 0 | 0 |
| 11-integrity-negatives | 3 | 3 | 0 | 0 |
| 12-nonce-negatives | 2 | 2 | 0 | 0 |

## 不一致的每一条，原因都点名

- 无。

## 使用的与未使用的

- 我们的组：signature
- 未实现的组：structure、hash、timestamp、cross-field、chain、nonce

每个案例把「他们靠的是哪个组」记进 `decisive_gap`，所以「我们一致」不能被读成
「我们验了他们验的全部」；「我们不判」也不会被混进分母。

## 口径

Two checks, not seven groups. Where we disagree with their verdict, the cause is a named group we do not implement — recorded per case rather than averaged away. Where we agree on an invalid case, our agreement can still rest on a different reason than theirs.
