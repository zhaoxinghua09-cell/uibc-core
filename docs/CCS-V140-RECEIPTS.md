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
- 我们的判决与他们的判决一致：**55/66**。
- **6 个 valid 全过**（6/6）；**60 个 invalid 里我们只拦住 49 个**，其余 11 个在我们的五项检查下是"签名有效、字节规范、公钥绑定"——会被我们放行。

结构表不是抄他们散文，而是**从他们自己的 6 个正例里学出来的**：字段集合、每字段允许的类型、
非负数值字段。学出来的表不可能错杀他们的正例（6/6 仍全过），它只能去拦那些键与类型离开这两种形状的负例。

但要说清代价：密码学正确 ≠ 一致性。剩下 11 个负向已经不靠键集与哈希，而靠时间语义、跨字段、链、重放，以及 4 个残留结构类——这些我们仍然没实现，仍会把它们放行。把「全面超越」从句号改成一张能数的缺口表，是这个用法唯一诚实的地方。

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

## 时间语义：三个关系，和一个类型教训

`expires_at ≥ issued_at`、`issued_at ≤ timestamp`、`|timestamp − verified_at| ≤ max_clock_skew`、
`verified_at ≤ expires_at + max_clock_skew`。偏移量取自收据自己的 `max_clock_skew`，
**不拿本机时钟比**——拿本机时间去判一份固定向量，会随跑它的日期变红变绿。
08 组五个负例于是全部按时间关系拦住：`08a` 过期早于签发、`08c` 签发晚于时间戳、
`08b`/`08d` 偏移越界（`08d` 是 30.000001 秒对 30 秒的边界）、`08e` 验后过期 2505600 秒。

顺带一个类型教训：他们 `08a`/`08c` 把时间写成 ISO-8601 字符串，其余用例写成 epoch 浮点。
结构表只见过浮点，起初把这两条判成「类型不符」——判决碰巧同为 invalid，但**理由不是他们的理由**，
而且如果将来出现一条用 ISO 的 valid，我们会错杀。改法是：四个时间字段只要有任何一个可解析的时间值就认，
不再限类型。改完结构从 39 降到 37、时间语义 5 条，归因才对得上。

## 缺口：他们靠哪一组拦住的那 11 个

- `structure`：4 个
- `chain`：4 个
- `hash`：3 个
- `cross-field`：2 个
- `nonce`：2 个

## 按族

| 族 | 案例 | 一致 | 不一致 | 未比 |
|---|---|---|---|---|
| 01-allow | 1 | 1 | 0 | 0 |
| 02-deny-pre-admission | 1 | 1 | 0 | 0 |
| 03-chain-of-3 | 1 | 1 | 0 | 0 |
| 04-tampered-negative | 1 | 1 | 0 | 0 |
| 05-cross-field-semantic | 4 | 2 | 2 | 0 |
| 06-l2-behavior | 4 | 3 | 1 | 0 |
| 07-structure-negatives | 36 | 36 | 0 | 0 |
| 08-temporal-negatives | 5 | 5 | 0 | 0 |
| 09-identity-negatives | 3 | 2 | 1 | 0 |
| 10-chain-negatives | 5 | 0 | 5 | 0 |
| 11-integrity-negatives | 3 | 3 | 0 | 0 |
| 12-nonce-negatives | 2 | 0 | 2 | 0 |

## 不一致的每一条，原因都点名

- `05-cross-field-semantic/05b-sandbox-flag-mismatch`：他们说 `invalid`（sandbox flag not bound to principal），我们说 `valid`；他们靠而我们没实现的组：cross-field、structure
- `05-cross-field-semantic/05d-verdict-response-inconsistency`：他们说 `invalid`（deny verdict carries response commitment），我们说 `valid`；他们靠而我们没实现的组：cross-field、structure
- `06-l2-behavior/06d-behavior-wrong-l1-digest`：他们说 `invalid`（linked_l1_receipt_digest mismatch），我们说 `valid`；他们靠而我们没实现的组：hash
- `09-identity-negatives/09b-wrong-algorithm`：他们说 `invalid`（signing_algorithm must be 'Ed25519'），我们说 `valid`；他们靠而我们没实现的组：structure
- `10-chain-negatives/10a-sequence-gap`：他们说 `invalid`（sequence gap），我们说 `valid`；他们靠而我们没实现的组：chain
- `10-chain-negatives/10b-prev-hash-mismatch`：他们说 `invalid`（prev_hash mismatch），我们说 `valid`；他们靠而我们没实现的组：hash
- `10-chain-negatives/10c-trace-id-mismatch`：他们说 `invalid`（trace_id differ），我们说 `valid`；他们靠而我们没实现的组：chain
- `10-chain-negatives/10d-empty-chain`：他们说 `invalid`（no predecessor receipt in chain），我们说 `valid`；他们靠而我们没实现的组：chain
- `10-chain-negatives/10e-prev-hash-unanchored`：他们说 `invalid`（prev_hash mismatch），我们说 `valid`；他们靠而我们没实现的组：hash
- `12-nonce-negatives/12a-nonce-replay`：他们说 `invalid`（duplicate nonce detected across chain），我们说 `valid`；他们靠而我们没实现的组：chain、nonce
- `12-nonce-negatives/12b-empty-nonce`：他们说 `invalid`（nonce must be non-empty），我们说 `valid`；他们靠而我们没实现的组：nonce、structure

## 使用的与未使用的

- 我们的组：signature
- 未实现的组：structure、hash、timestamp、cross-field、chain、nonce

每个案例把「他们靠的是哪个组」记进 `decisive_gap`，所以「我们一致」不能被读成
「我们验了他们验的全部」；「我们不判」也不会被混进分母。

## 口径

Two checks, not seven groups. Where we disagree with their verdict, the cause is a named group we do not implement — recorded per case rather than averaged away. Where we agree on an invalid case, our agreement can still rest on a different reason than theirs.
