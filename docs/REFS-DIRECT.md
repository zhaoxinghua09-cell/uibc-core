# 引用可达性实测（每次 `--run` 重写本页）

审计日 2026-12-09，实测于 2026-12-09T05:35:38。**42 条引用：32 条 200；10 条被重定向（仓已改名/迁移），其中 10 条按同一 sha 在新名下复核仍为 200；0 条死。**
本表逐条打的是 `github.com/<repo>/tree/<sha>`：sha 固定只保证内容不变，不保证这条链接今天还能打开。被 301 的条目**不算死，也不算完成**——必须到 `Location` 给出的新名下、用同一个 sha 再打一次，拿 200 才算这条引用仍然可点。


| 状态 | 耗时 ms | 仓库 | 引用 | 落点 | 新名下同 sha |
|---|---|---|---|---|---|
| 200 | 877 | `WeBankBlockchain/WeIdentity` | `2f8e4b5a7e20` | — | — |
| 200 | 791 | `caict-4iot-dev/uni-registrar-driver-did-bid` | `68f69ec419c0` | — | — |
| 200 | 758 | `caict-4iot-dev/uni-resolver-driver-did-bid` | `5a933656eb96` | — | — |
| 200 | 867 | `ceramicnetwork/js-did` | `def0a5fed152` | — | — |
| 200 | 840 | `decentralized-identity/did-jwt` | `63663c1f40b4` | — | — |
| 200 | 874 | `decentralized-identity/did-resolver` | `005411b26ac3` | — | — |
| 200 | 909 | `decentralized-identity/ethr-did-resolver` | `6e0bd4770249` | — | — |
| 200 | 882 | `decentralized-identity/ion` | `424ec87dda60` | — | — |
| 301 | 552 | `decentralized-identity/sidetree-core` | `bb4bb16d2383` | https://github.com/decentralized-identity/sidetree/tree/bb4bb16d23838cc02bbde0b4ac634e0491ae85fd | `decentralized-identity/sidetree` 200 |
| 200 | 902 | `decentralized-identity/universal-resolver` | `99838d52a7a6` | — | — |
| 200 | 923 | `decentralized-identity/veramo` | `ac953d9a28db` | — | — |
| 200 | 842 | `digitalbazaar/did-io` | `940555f002fb` | — | — |
| 200 | 954 | `docknetwork/sdk` | `1eadcdc7a9c1` | — | — |
| 301 | 481 | `hyperledger/aries-cloudagent-python` | `daf7ff8d208a` | https://github.com/openwallet-foundation/acapy/tree/daf7ff8d208a56bbfe5f66d879c638b2d2fb4a77 | `openwallet-foundation/acapy` 200 |
| 301 | 477 | `hyperledger/aries-framework-go` | `64dd8acc0750` | https://github.com/hyperledger-aries/aries-framework-go/tree/64dd8acc07506884f480719f7d9d960447d9a5ac | `hyperledger-aries/aries-framework-go` 200 |
| 301 | 479 | `hyperledger/indy-sdk` | `2d47f2ff1ca6` | https://github.com/hyperledger-indy/indy-sdk/tree/2d47f2ff1ca62563f0f85e52cc9378f133ad8a0d | `hyperledger-indy/indy-sdk` 200 |
| 301 | 494 | `hyperledger/indy-vdr` | `e4902fcd5638` | https://github.com/hyperledger-indy/indy-vdr/tree/e4902fcd5638efb0aaded3a854a56e077f8b32f3 | `hyperledger-indy/indy-vdr` 200 |
| 200 | 738 | `ontio/ontology-did` | `9902c8f80f06` | — | — |
| 200 | 724 | `sphereon-opensource/ssi-sdk` | `4f8b21c24659` | — | — |
| 200 | 955 | `spruceid/didkit` | `57a3b45111f8` | — | — |
| 200 | 839 | `spruceid/ssi` | `726f49e7fefb` | — | — |
| 200 | 848 | `transmute-industries/sidetree.js` | `0b17eb9ed7aa` | — | — |
| 200 | 797 | `uport-project/ethr-did` | `4bbd2ef539ba` | — | — |
| 301 | 466 | `w3c-ccg/did-method-key` | `2cc490c38c5a` | https://github.com/w3c-ccg/did-key-spec/tree/2cc490c38c5aacf58497a87fc0cf8794668bf716 | `w3c-ccg/did-key-spec` 200 |
| 200 | 842 | `w3c-ccg/did-test-suite` | `addafb08c84e` | — | — |
| 200 | 907 | `TBD54566975/ssi-sdk` | `5ff932dc6d35` | — | — |
| 301 | 550 | `TBD54566975/dwn-sdk-js` | `0e9030144643` | https://github.com/decentralized-identity/dwn-sdk-js/tree/0e903014464388bcfcdcd42da74c40fdd902fd23 | `decentralized-identity/dwn-sdk-js` 200 |
| 200 | 822 | `cheqd/cheqd-node` | `ae52af92966e` | — | — |
| 200 | 833 | `cheqd/sdk` | `72e87f391829` | — | — |
| 200 | 792 | `kiltprotocol/kilt-node` | `2a3bd554a54c` | — | — |
| 301 | 481 | `iotaledger/identity.rs` | `7dd527087b96` | https://github.com/iotaledger/identity/tree/7dd527087b96bf26ea97d486225eff8278c9a89c | `iotaledger/identity` 200 |
| 200 | 909 | `digitalbazaar/jsonld-signatures` | `4bbef4646d91` | — | — |
| 200 | 855 | `digitalbazaar/vc` | `7ddb985a67e4` | — | — |
| 200 | 810 | `transmute-industries/verifiable-data` | `6e77985eb585` | — | — |
| 200 | 865 | `alastria/alastria-identity` | `edffdfaaa0fb` | — | — |
| 200 | 808 | `energywebfoundation/iam-client-lib` | `14156ae0b22f` | — | — |
| 301 | 475 | `hyperledger/aries-framework-javascript` | `06930296a96c` | https://github.com/digital-credential-frameworks/credo-ts/tree/06930296a96c02519b8c01c0d1822f2a08bde646 | `digital-credential-frameworks/credo-ts` 200 |
| 200 | 825 | `openwallet-foundation/acapy-plugins` | `8acf77865188` | — | — |
| 200 | 763 | `blockchain-lab-um/masca` | `fcfb07c9dd09` | — | — |
| 200 | 822 | `web3id/web3id` | `0f6f7bb0eb25` | — | — |
| 200 | 803 | `walt-id/waltid-identity` | `5bf2ca51be1f` | — | — |
| 301 | 480 | `zhaoxinghua09-cell/uibc-core` | `23d95b3b6e45` | https://github.com/UIBC/uibc-core/tree/23d95b3b6e45f0abecf60351785829fa12e47218 | `UIBC/uibc-core` 200 |

复跑：`python tools/refs_check.py --run`（联网）；`--check` 离线比对快照与报告。
