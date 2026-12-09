# 反脆弱维度的竞品对照（41 家，固定 commit）

> 本页由 `tools/resilience_compare.py --write` 生成。评分只回答「有没有」：一个文件存在，不等于机制生效。

样本与 `docs/COMPETITOR-GATE-PARITY.md` 完全同一批 41 家、同一批 commit；下载后先验身份：**字节级复核 39 家，树级复核 0 家，未能取得 2 家**（字节不同的再用四元组校验：文件数、测试数、代码行数、测试行数与上一轮 `survey_tree()` 逐项相等才算同一棵树）。

以下百分比的分母是**已取得并验明身份的 39 家**，不是 41。

| 信号 | 有 | 占比 |
|---|---|---|
| R1 安全披露文件 | 10 of 39 | 26% |
| R2 事故/复盘/运行手册 | 0 of 39 | 0% |
| R3 fail-closed 表述 | 5 of 39 | 13% |
| R4 拒绝性断言（≥5 行） | 13 of 39 | 33% |
| R5 故障注入/混沌 | 2 of 39 | 5% |
| R6 CI 多运行时 | 6 of 39 | 15% |

**最高分：3 / 6。本仓：6 / 6。**（本仓不是被评分样本的一部分，单列出来只为对照同一把尺子。）

## 逐家明细

| 仓库 | R1 | R2 | R3 | R4 | R5 | R6 | 分 |
|---|---|---|---|---|---|---|---|
| `cheqd/cheqd-node` | ✓ | — | ✓ | ✓ | — | — | 3 |
| `hyperledger/aries-cloudagent-python` | ✓ | — | — | ✓ | ✓ | — | 3 |
| `hyperledger/aries-framework-javascript` | ✓ | — | — | ✓ | — | ✓ | 3 |
| `TBD54566975/dwn-sdk-js` | — | — | — | ✓ | — | ✓ | 2 |
| `ceramicnetwork/js-did` | — | — | — | ✓ | — | ✓ | 2 |
| `cheqd/sdk` | ✓ | — | ✓ | — | — | — | 2 |
| `decentralized-identity/veramo` | — | — | ✓ | ✓ | — | — | 2 |
| `docknetwork/sdk` | — | — | ✓ | ✓ | — | — | 2 |
| `hyperledger/aries-framework-go` | ✓ | — | — | ✓ | — | — | 2 |
| `hyperledger/indy-sdk` | ✓ | — | — | ✓ | — | — | 2 |
| `hyperledger/indy-vdr` | ✓ | — | — | ✓ | — | — | 2 |
| `TBD54566975/ssi-sdk` | ✓ | — | — | — | — | — | 1 |
| `decentralized-identity/did-jwt` | — | — | — | ✓ | — | — | 1 |
| `decentralized-identity/ethr-did-resolver` | — | — | — | ✓ | — | — | 1 |
| `digitalbazaar/did-io` | — | — | — | — | — | ✓ | 1 |
| `digitalbazaar/jsonld-signatures` | — | — | — | — | — | ✓ | 1 |
| `digitalbazaar/vc` | — | — | — | — | — | ✓ | 1 |
| `iotaledger/identity.rs` | ✓ | — | — | — | — | — | 1 |
| `kiltprotocol/kilt-node` | — | — | — | — | ✓ | — | 1 |
| `openwallet-foundation/acapy-plugins` | — | — | ✓ | — | — | — | 1 |
| `sphereon-opensource/ssi-sdk` | — | — | — | ✓ | — | — | 1 |
| `transmute-industries/sidetree.js` | ✓ | — | — | — | — | — | 1 |
| `WeBankBlockchain/WeIdentity` | — | — | — | — | — | — | 0 |
| `alastria/alastria-identity` | — | — | — | — | — | — | 0 |
| `caict-4iot-dev/uni-registrar-driver-did-bid` | — | — | — | — | — | — | 0 |
| `caict-4iot-dev/uni-resolver-driver-did-bid` | — | — | — | — | — | — | 0 |
| `decentralized-identity/did-resolver` | — | — | — | — | — | — | 0 |
| `decentralized-identity/ion` | — | — | — | — | — | — | 0 |
| `decentralized-identity/sidetree-core` | — | — | — | — | — | — | 0 |
| `decentralized-identity/universal-resolver` | — | — | — | — | — | — | 0 |
| `energywebfoundation/iam-client-lib` | — | — | — | — | — | — | 0 |
| `ontio/ontology-did` | — | — | — | — | — | — | 0 |
| `spruceid/didkit` | — | — | — | — | — | — | 0 |
| `spruceid/ssi` | — | — | — | — | — | — | 0 |
| `transmute-industries/verifiable-data` | — | — | — | — | — | — | 0 |
| `uport-project/ethr-did` | — | — | — | — | — | — | 0 |
| `w3c-ccg/did-method-key` | — | — | — | — | — | — | 0 |
| `w3c-ccg/did-test-suite` | — | — | — | — | — | — | 0 |
| `web3id/web3id` | — | — | — | — | — | — | 0 |

## 没能取得的仓库（不记分，不进分母）

- `blockchain-lab-um/masca`：Compressed file ended before the end-of-stream marker was reached
- `walt-id/waltid-identity`：Compressed file ended before the end-of-stream marker was reached

## 证据指针（每一条 ✓ 对应的文件）

- `cheqd/cheqd-node`：R1 → `SECURITY.md`；R3 → `app/upgrades/incidentrecovery/handler.go`；R4 → `docs/competitor-parity.json:assertion_lines=16`
- `hyperledger/aries-cloudagent-python`：R1 → `SECURITY.md`；R4 → `docs/competitor-parity.json:assertion_lines=22`；R5 → `acapy_agent/config/default_context.py`
- `hyperledger/aries-framework-javascript`：R1 → `SECURITY.md`；R4 → `docs/competitor-parity.json:assertion_lines=335`；R6 → `.github/workflows/continuous-integration.yml`
- `TBD54566975/dwn-sdk-js`：R4 → `docs/competitor-parity.json:assertion_lines=6`；R6 → `.github/workflows/integrity-check.yml`
- `ceramicnetwork/js-did`：R4 → `docs/competitor-parity.json:assertion_lines=28`；R6 → `.github/workflows/build-test.yml`
- `cheqd/sdk`：R1 → `SECURITY.md`；R3 → `CHANGELOG.md`
- `decentralized-identity/veramo`：R3 → `packages/credential-w3c/src/__tests__/issue-verify-flow-w3c.test.ts`；R4 → `docs/competitor-parity.json:assertion_lines=66`
- `docknetwork/sdk`：R3 → `packages/vc-delegation-engine/DELEGATION_REFERENCE.md`；R4 → `docs/competitor-parity.json:assertion_lines=15`
- `hyperledger/aries-framework-go`：R1 → `SECURITY.md`；R4 → `docs/competitor-parity.json:assertion_lines=11`
- `hyperledger/indy-sdk`：R1 → `SECURITY.md`；R4 → `docs/competitor-parity.json:assertion_lines=10`
- `hyperledger/indy-vdr`：R1 → `SECURITY.md`；R4 → `docs/competitor-parity.json:assertion_lines=9`
- `TBD54566975/ssi-sdk`：R1 → `SECURITY.md`
- `decentralized-identity/did-jwt`：R4 → `docs/competitor-parity.json:assertion_lines=51`
- `decentralized-identity/ethr-did-resolver`：R4 → `docs/competitor-parity.json:assertion_lines=6`
- `digitalbazaar/did-io`：R6 → `.github/workflows/main.yml`
- `digitalbazaar/jsonld-signatures`：R6 → `.github/workflows/main.yml`
- `digitalbazaar/vc`：R6 → `.github/workflows/main.yml`
- `iotaledger/identity.rs`：R1 → `.github/SECURITY.md`
- `kiltprotocol/kilt-node`：R5 → `nodes/standalone/src/chain_spec.rs`
- `openwallet-foundation/acapy-plugins`：R3 → `oid4vc/mso_mdoc/mdoc/cred_verifier.py`
- `sphereon-opensource/ssi-sdk`：R4 → `docs/competitor-parity.json:assertion_lines=123`
- `transmute-industries/sidetree.js`：R1 → `SECURITY.md`

## 本仓在同一把尺子上的读数

| 信号 | 有 | 证据 |
|---|---|---|
| R1 安全披露文件 | ✓ | `SECURITY.md` |
| R2 事故/复盘/运行手册 | ✓ | `tools/resilience_compare.py` |
| R3 fail-closed 表述 | ✓ | `action.yml` |
| R4 拒绝性断言（≥5 行） | ✓ | `docs/competitor-parity.json:assertion_lines=94` |
| R5 故障注入/混沌 | ✓ | `tests/test_resilience_compare.py` |
| R6 CI 多运行时 | ✓ | `.github/workflows/ci.yml` |

## 这张表不能说明什么

- 不能说明别家的安全机制更弱：有 `SECURITY.md` 不代表响应更快，没有也不代表没有渠道。
- 不能说明我们更强：同一把尺子量出来的是**文件与断言的存在**，不是它们被执行过。
- 不能说明样本完整：41 家来自上一轮的取样规则（DID 解析/驱动/工具类仓库），不是全网。
