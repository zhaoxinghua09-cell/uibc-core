# 引用可达性实测（每次 `--run` 重写本页）

审计日 2026-12-09，实测于 2026-12-09T20:49:05。**42 条引用：33 条 200；6 条被重定向（仓已改名/迁移），其中 5 条按同一 sha 在新名下复核仍为 200；0 条死。**
本表逐条打的是 `github.com/<repo>/tree/<sha>`：sha 固定只保证内容不变，不保证这条链接今天还能打开。被 301 的条目**不算死，也不算完成**——必须到 `Location` 给出的新名下、用同一个 sha 再打一次，拿 200 才算这条引用仍然可点。
其中 12 条在本机网络里页面打不开（约 20 s 被切断），改用 REST API 的 commit 对象复核：sha 命中才算过，并在表里标 `200 (api)` —— 这证明固定提交存在且公开，不证明页面在你那边能打开。

| 状态 | 耗时 ms | 仓库 | 引用 | 落点 | 新名下同 sha |
|---|---|---|---|---|---|
| 200 | 2341 | `WeBankBlockchain/WeIdentity` | `2f8e4b5a7e20` | — | — |
| 200 (api) | 20003 | `caict-4iot-dev/uni-registrar-driver-did-bid` | `68f69ec419c0` | — | — |
| 200 (api) | 20019 | `caict-4iot-dev/uni-resolver-driver-did-bid` | `5a933656eb96` | — | — |
| 200 (api) | 20009 | `ceramicnetwork/js-did` | `def0a5fed152` | — | — |
| 200 (api) | 20003 | `decentralized-identity/did-jwt` | `63663c1f40b4` | — | — |
| 200 | 16392 | `decentralized-identity/did-resolver` | `005411b26ac3` | — | — |
| 200 | 1099 | `decentralized-identity/ethr-did-resolver` | `6e0bd4770249` | — | — |
| 0 | 0 | `decentralized-identity/ion` | `424ec87dda60` | https://github.com/decentralized-identity/ion/tree/424ec87dda60c89c0b3c4e46c274eff3124fe484 | — |
| 0 | 0 | `decentralized-identity/sidetree-core` | `bb4bb16d2383` | https://github.com/decentralized-identity/sidetree-core/tree/bb4bb16d23838cc02bbde0b4ac634e0491ae85fd | — |
| 0 | 0 | `decentralized-identity/universal-resolver` | `99838d52a7a6` | https://github.com/decentralized-identity/universal-resolver/tree/99838d52a7a6c7424bf8c895d03d317dcd8cdb3a | — |
| 200 (api) | 20344 | `decentralized-identity/veramo` | `ac953d9a28db` | — | — |
| 200 (api) | 20009 | `digitalbazaar/did-io` | `940555f002fb` | — | — |
| 200 (api) | 20007 | `docknetwork/sdk` | `1eadcdc7a9c1` | — | — |
| 200 (api) | 20011 | `hyperledger/aries-cloudagent-python` | `daf7ff8d208a` | — | — |
| 200 (api) | 20010 | `hyperledger/aries-framework-go` | `64dd8acc0750` | — | — |
| 301 | 8995 | `hyperledger/indy-sdk` | `2d47f2ff1ca6` | https://github.com/hyperledger-indy/indy-sdk/tree/2d47f2ff1ca62563f0f85e52cc9378f133ad8a0d | `hyperledger-indy/indy-sdk` URLError |
| 200 (api) | 20009 | `hyperledger/indy-vdr` | `e4902fcd5638` | — | — |
| 200 (api) | 20004 | `ontio/ontology-did` | `9902c8f80f06` | — | — |
| 200 (api) | 20005 | `sphereon-opensource/ssi-sdk` | `4f8b21c24659` | — | — |
| 200 | 4997 | `spruceid/didkit` | `57a3b45111f8` | — | — |
| 200 | 4927 | `spruceid/ssi` | `726f49e7fefb` | — | — |
| 200 | 1311 | `transmute-industries/sidetree.js` | `0b17eb9ed7aa` | — | — |
| 200 | 3364 | `uport-project/ethr-did` | `4bbd2ef539ba` | — | — |
| 301 | 935 | `w3c-ccg/did-method-key` | `2cc490c38c5a` | https://github.com/w3c-ccg/did-key-spec/tree/2cc490c38c5aacf58497a87fc0cf8794668bf716 | `w3c-ccg/did-key-spec` 200 |
| 200 | 1430 | `w3c-ccg/did-test-suite` | `addafb08c84e` | — | — |
| 200 | 1581 | `TBD54566975/ssi-sdk` | `5ff932dc6d35` | — | — |
| 301 | 1673 | `TBD54566975/dwn-sdk-js` | `0e9030144643` | https://github.com/decentralized-identity/dwn-sdk-js/tree/0e903014464388bcfcdcd42da74c40fdd902fd23 | `decentralized-identity/dwn-sdk-js` 200 |
| 200 | 1646 | `cheqd/cheqd-node` | `ae52af92966e` | — | — |
| 200 | 1280 | `cheqd/sdk` | `72e87f391829` | — | — |
| 200 | 1572 | `kiltprotocol/kilt-node` | `2a3bd554a54c` | — | — |
| 301 | 1076 | `iotaledger/identity.rs` | `7dd527087b96` | https://github.com/iotaledger/identity/tree/7dd527087b96bf26ea97d486225eff8278c9a89c | `iotaledger/identity` 200 |
| 200 | 1146 | `digitalbazaar/jsonld-signatures` | `4bbef4646d91` | — | — |
| 200 | 1099 | `digitalbazaar/vc` | `7ddb985a67e4` | — | — |
| 200 | 1084 | `transmute-industries/verifiable-data` | `6e77985eb585` | — | — |
| 200 | 1958 | `alastria/alastria-identity` | `edffdfaaa0fb` | — | — |
| 200 | 1458 | `energywebfoundation/iam-client-lib` | `14156ae0b22f` | — | — |
| 301 | 1535 | `hyperledger/aries-framework-javascript` | `06930296a96c` | https://github.com/digital-credential-frameworks/credo-ts/tree/06930296a96c02519b8c01c0d1822f2a08bde646 | `digital-credential-frameworks/credo-ts` 200 |
| 200 | 1649 | `openwallet-foundation/acapy-plugins` | `8acf77865188` | — | — |
| 200 | 1154 | `blockchain-lab-um/masca` | `fcfb07c9dd09` | — | — |
| 200 | 1282 | `web3id/web3id` | `0f6f7bb0eb25` | — | — |
| 200 | 1212 | `walt-id/waltid-identity` | `5bf2ca51be1f` | — | — |
| 301 | 696 | `zhaoxinghua09-cell/uibc-core` | `386c3c85a284` | https://github.com/UIBC/uibc-core/tree/386c3c85a2842377156a81174192fb2e30e64d52 | `UIBC/uibc-core` 200 |

复跑：`python tools/refs_check.py --run`（联网）；`--check` 离线比对快照与报告。
