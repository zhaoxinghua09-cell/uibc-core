# 竞品表的每一分，指到哪一行（每次 `--run` 重写本页）

审计日 2026-12-09。这张表此前只有计数；本页把计分维度的**原始命中行**贴出来（每维最多 3 条），让你能直接判断那一分是断言还是注释里蹭到的词。

| 仓库 | 得分 | 计分明细 |
|---|---|---|
| `WeBankBlockchain/WeIdentity` | 0/10 | — |
| `caict-4iot-dev/uni-registrar-driver-did-bid` | 0/10 | — |
| `caict-4iot-dev/uni-resolver-driver-did-bid` | 0/10 | — |
| `ceramicnetwork/js-did` | 2/10 | D1, D3 |
| `decentralized-identity/did-jwt` | 3/10 | D1, D3, D4 |
| `decentralized-identity/did-resolver` | 0/10 | — |
| `decentralized-identity/ethr-did-resolver` | 4/10 | D1, D3, D4, D5 |
| `decentralized-identity/ion` | 0/10 | — |
| `decentralized-identity/sidetree-core` | 0/10 | — |
| `decentralized-identity/universal-resolver` | 0/10 | — |
| `decentralized-identity/veramo` | 4/10 | D1, D3, D4, D5 |
| `digitalbazaar/did-io` | 0/10 | — |
| `docknetwork/sdk` | 4/10 | D1, D3, D4, D5 |
| `hyperledger/aries-cloudagent-python` | 4/10 | D1, D3, D4, D5 |
| `hyperledger/aries-framework-go` | 3/10 | D1, D3, D4 |
| `hyperledger/indy-sdk` | 4/10 | D1, D3, D4, D5 |
| `hyperledger/indy-vdr` | 3/10 | D1, D3, D4 |
| `ontio/ontology-did` | 0/10 | — |
| `sphereon-opensource/ssi-sdk` | 4/10 | D1, D3, D4, D5 |
| `spruceid/didkit` | 0/10 | — |
| `spruceid/ssi` | 0/10 | — |
| `transmute-industries/sidetree.js` | 0/10 | — |
| `uport-project/ethr-did` | 0/10 | — |
| `w3c-ccg/did-method-key` | 0/10 | — |
| `w3c-ccg/did-test-suite` | 0/10 | — |
| `TBD54566975/ssi-sdk` | 0/10 | — |
| `TBD54566975/dwn-sdk-js` | 2/10 | D1, D5 |
| `cheqd/cheqd-node` | 4/10 | D1, D3, D4, D5 |
| `cheqd/sdk` | 0/10 | — |
| `kiltprotocol/kilt-node` | 0/10 | — |
| `iotaledger/identity.rs` | 2/10 | D1, D5 |
| `digitalbazaar/jsonld-signatures` | 0/10 | — |
| `digitalbazaar/vc` | 0/10 | — |
| `transmute-industries/verifiable-data` | 0/10 | — |
| `alastria/alastria-identity` | 0/10 | — |
| `energywebfoundation/iam-client-lib` | 0/10 | — |
| `hyperledger/aries-framework-javascript` | 4/10 | D1, D3, D4, D5 |
| `openwallet-foundation/acapy-plugins` | 0/10 | — |
| `blockchain-lab-um/masca` | 0/10 | — |
| `web3id/web3id` | 0/10 | — |
| `walt-id/waltid-identity` | 3/10 | D1, D4, D5 |

## 逐家证据行

### `ceramicnetwork/js-did` — 2/10（commit `def0a5fed152`）

- **D1**（reject_assertion，测试 文件）
  - `packages/did-session/test/lib.test.ts:225` — `await expect(DIDSession.get(account, authMethod, {})).rejects.toThrow(/Required:/)`
  - `packages/did-session/test/lib.test.ts:226` — `await expect(DIDSession.get(account, authMethod, { resources: [] })).rejects.toThrow(`
  - `packages/did-session/test/lib.test.ts:311` — `await expect(DIDSession.authorize(authMethod, {})).rejects.toThrow(/Required:/)`
- **D3**（address_derive，测试 文件）
  - `packages/did-session/test/lib.test.ts:450` — `const address = toString(ed25519.getPublicKey(walletKey.subarray(0, 32)), 'base58btc')`
  - `packages/dids/test/jws-verification-behavior.test.ts:15` — `publicKeyBase58: '2BS946XE3ZGDEsFSq5G3ndodLnAz2TZu1SN1FUw8EwZUC',`
  - `packages/dids/test/jws-verification-behavior.test.ts:21` — `publicKeyBase58: 'HZCZPM7PzCGow5WxopEKeQaKNGQgsZH2d9baiK3FpCYf',`

### `decentralized-identity/did-jwt` — 3/10（commit `63663c1f40b4`）

- **D1**（reject_assertion，测试 文件）
  - `src/__tests__/EdDSASigner.test.ts:72` — `}).toThrow(/^bad_key: Invalid private key format.*/)`
  - `src/__tests__/xc20pEncryption.test.ts:198` — `await expect(resolveX25519Encrypters([did3], resolver)).rejects.toThrow(`
  - `src/__tests__/xc20pEncryption.test.ts:201` — `await expect(resolveX25519Encrypters([did4], resolver)).rejects.toThrow(`
- **D3**（address_derive，测试 文件）
  - `src/__tests__/EdDSASigner.test.ts:1` — `import { base64ToBytes, base58ToBytes, hexToBytes } from '../util.js'`
  - `src/__tests__/EdDSASigner.test.ts:26` — `it('signs data with base58 key', async () => {`
  - `src/__tests__/EdDSASigner.test.ts:29` — `const signer = EdDSASigner(base58ToBytes(privKey))`
- **D4**（exit_code_gate，源码 文件）
  - `canary/unpack.mjs:38` — `process.exit(1)`
  - `canary/canary.cjs.cjs:56` — `process.exit(1)`
  - `canary/canary.cjs.cjs:178` — `process.exit(1)`

### `decentralized-identity/ethr-did-resolver` — 4/10（commit `6e0bd4770249`）

- **D1**（reject_assertion，测试 文件）
  - `packages/ethr-did-registry/src/__tests__/testUtils.ts:40` — `* explicitly to craft a payload that will be rejected as bad_signature.`
  - `packages/ethr-did-resolver/src/__tests__/config.test.ts:86` — `it('throws when malformed configuration is provided for a network', () => {`
  - `packages/ethr-did-resolver/src/__tests__/networks.integration.test.ts:272` — `it('gracefully skips invalid 96-byte secp256k1 key on polygon', async () => {`
- **D3**（address_derive，测试 文件）
  - `packages/ethr-did-resolver/src/__tests__/resolver.regression.test.ts:70` — `it('Ed25519VerificationKey2020 in base58 (https://github.com/decentralized-identity/ethr-did-resolver/pull/106)', async () => {`
  - `packages/ethr-did-resolver/src/__tests__/resolver.regression.test.ts:75` — `'did/pub/Ed25519/veriKey/base58',`
  - `examples/ethr-7702/test/batched-updates.test.ts:98` — `// 'ed25519pubkey' → publicKeyMultibase (base58btc of 0xed01 || bytes)`
- **D4**（exit_code_gate，源码 文件）
  - `examples/ethr-7702/scripts/diagnose-did.ts:147` — `main().catch((e) => { console.error('FATAL:', e?.shortMessage ?? e); process.exit(1) })`
  - `examples/ethr-7702/scripts/compile.ts:52` — `process.exit(1)`
  - `examples/ethr-7702/scripts/compile.ts:58` — `process.exit(1)`
- **D5**（falsification，测试 文件）
  - `packages/ethr-did-registry/src/__tests__/delegation.test.ts:97` — `it('should fail', async () => {`
  - `packages/ethr-did-registry/src/__tests__/delegation.test.ts:107` — `it('should fail', async () => {`
  - `packages/ethr-did-registry/src/__tests__/delegation.test.ts:156` — `it('should fail', async () => {`

### `decentralized-identity/veramo` — 4/10（commit `ac953d9a28db`）

- **D1**（reject_assertion，测试 文件）
  - `__tests__/mediation.test.ts:217` — `await new Promise((resolve, reject) => didCommEndpointServer?.close(resolve) ?? reject('no server'))`
  - `__tests__/shared/keyManager.ts:85` — `).rejects.toThrow(`
  - `__tests__/shared/keyManager.ts:98` — `).rejects.toThrow('Key type not supported: foobar')`
- **D3**（address_derive，测试 文件）
  - `__tests__/shared/ethrDidFlowSigned.ts:154` — `'base58btc',`
  - `__tests__/shared/didCommWithEthrDidFlow.ts:255` — `bytesToMultibase(hexToBytes(dummyKey.publicKeyHex), 'base58btc', 'ed25519-pub'),`
  - `__tests__/shared/didCommWithEthrDidFlow.ts:597` — `'base58btc',`
- **D4**（exit_code_gate，源码 文件）
  - `packages/cli/src/execute.ts:44` — `process.exit(1)`
  - `packages/cli/src/execute.ts:54` — `process.exit(1)`
  - `packages/cli/src/server.ts:19` — `process.exit(1)`
- **D5**（falsification，测试 文件）
  - `__tests__/shared/didCommWithEthrDidFlow.ts:564` — `it('should fail to pack an anoncrypt message from bob to alice (no receiver key)', async () => {`
  - `__tests__/shared/didCommWithEthrDidFlow.ts:652` — `it('should fail to send jws message from alice to bob (no service endpoint)', async () => {`
  - `__tests__/shared/didCommWithEthrDidFlow.ts:675` — `it('should fail to pack an authcrypt message from bob to alice (no skid)', async () => {`

### `docknetwork/sdk` — 4/10（commit `1eadcdc7a9c1`）

- **D1**（reject_assertion，测试 文件）
  - `packages/ap2/tests/mandates.test.js:188` — `test('rejects a Closed Checkout Mandate with a tampered checkout_hash', async () => {`
  - `packages/ap2/tests/mandates.test.js:225` — `test('rejects a Closed Checkout Mandate closed by an unauthorized key', async () => {`
  - `packages/ap2/tests/mandates.test.js:300` — `test('with userPublicKey, verifies the issuer signature and rejects the wrong key', async () => {`
- **D3**（address_derive，测试 文件）
  - `packages/credential-sdk/tests/pex-utils.test.js:1` — `import bs58 from "bs58";`
  - `packages/credential-sdk/tests/pex-utils.test.js:200` — `function toBase58(u8a) {`
  - `packages/credential-sdk/tests/pex-utils.test.js:201` — `return bs58.encode(Buffer.from(u8a));`
- **D4**（exit_code_gate，源码 文件）
  - `examples/src/schema-validation.js:41` — `process.exit(1);`
  - `examples/src/blob.js:112` — `process.exit(1);`
  - `examples/src/claim-deduction.js:143` — `process.exit(1);`
- **D5**（falsification，测试 文件）
  - `packages/credential-sdk/tests/schema.test.js:116` — `test("credentialSubject is missing required fields from the JSON-schema and it should fail to validate.", async () => {`
  - `packages/credential-sdk/tests/serialize.test.js:9` — `test("VerifiableCredential fromJSON should fail if no type is provided", () => {`
  - `packages/credential-sdk/tests/serialize.test.js:18` — `test("VerifiableCredential fromJSON should fail if no context is provided", () => {`

### `hyperledger/aries-cloudagent-python` — 4/10（commit `daf7ff8d208a`）

- **D1**（reject_assertion，测试 文件）
  - `acapy_agent/protocols/present_proof/dif/tests/test_jsonpath_guard.py:49` — `assert not is_safe_jsonpath(path), f"expected rejected: {path!r}"`
  - `acapy_agent/protocols/didexchange/v1_0/tests/test_manager.py:2325` — `report = await self.manager.reject(mock_conn, reason=reason)`
  - `acapy_agent/protocols/didexchange/v1_0/tests/test_manager.py:2338` — `report = await self.manager.reject(mock_conn, reason=reason)`
- **D3**（address_derive，测试 文件）
  - `acapy_agent/protocols/coordinate_mediation/v1_0/tests/test_mediation_manager.py:34` — `TEST_BASE58_VERKEY = "3Dn1SJNPaCXcvvJvSbsFWP2xaCjMom3can8CQNhWrTRx"`
  - `acapy_agent/protocols/coordinate_mediation/v1_0/tests/test_mediation_manager.py:137` — `connection_id=TEST_CONN_ID, recipient_key=TEST_BASE58_VERKEY`
  - `acapy_agent/protocols/coordinate_mediation/v1_0/tests/test_mediation_manager.py:172` — `connection_id=TEST_CONN_ID, recipient_key=TEST_BASE58_VERKEY`
- **D4**（exit_code_gate，源码 文件）
  - `demo/runners/agent_container.py:1475` — `sys.exit(1)`
  - `demo/runners/performance.py:339` — `sys.exit(1)`
  - `demo/runners/support/utils.py:258` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `acapy_agent/messaging/decorators/tests/test_attach_decorator.py:599` — `# Sign with key 0; require key 1 -> should fail`
  - `acapy_agent/database_manager/databases/sqlite_normalized/tests/test_sqlite_generic.py:539` — `print("Attempting to open with the old key 'strong_key' (should fail)...")`
  - `acapy_agent/database_manager/databases/sqlite_normalized/tests/test_sqlite_generic.py:602` — `print("Trying a wrong key 'wrong_key' (should fail)...")`

### `hyperledger/aries-framework-go` — 3/10（commit `64dd8acc0750`）

- **D1**（reject_assertion，测试 文件）
  - `test/aries-js-worker/init.js:47` — `return new Promise((resolve, reject) => {`
  - `test/aries-js-worker/fixtures/data/agent-startup-contexts.json:82` — `"invalid":          "odrl:invalid",`
  - `test/aries-js-worker/test/common.js:21` — `return new Promise((resolve, reject) => {`
- **D3**（address_derive，测试 文件）
  - `test/aries-js-worker/karma.conf.js:34` — `pattern: "node_modules/base-58/Base58.js",`
  - `test/aries-js-worker/test/presentproof/presentproof.js:11` — `import "/base/node_modules/base-58/Base58.js";`
  - `test/aries-js-worker/test/presentproof/presentproof.js:418` — `let methodID = Base58.encode(`
- **D4**（exit_code_gate，源码 文件）
  - `cmd/aries-js-worker/src/worker-impl-node.js:24` — `process.exit(1);`
  - `component/log/internal/modlog/deflog.go:44` — `// Fatalf is CRITICAL log formatted followed by a call to os.Exit(1).`
  - `component/log/internal/modlog/deflog.go:47` — `os.Exit(1)`

### `hyperledger/indy-sdk` — 4/10（commit `2d47f2ff1ca6`）

- **D1**（reject_assertion，测试 文件）
  - `libnullpay/tests/payments.rs:1046` — `//Invalid payment address`
  - `vcx/wrappers/java/src/test/java/com/evernym/sdk/vcx/ProofApiTest.java:39` — `@DisplayName("throw illegal argument exception if invalid arguments are provided")`
  - `vcx/wrappers/java/src/test/java/com/evernym/sdk/vcx/ProofApiTest.java:114` — `@DisplayName("update state of invalid proof")`
- **D3**（address_derive，测试 文件）
  - `wrappers/rust/tests/did.rs:14` — `use utils::b58::{FromBase58};`
  - `wrappers/rust/tests/did.rs:32` — `assert_eq!(32, verkey.from_base58().unwrap().len());`
  - `wrappers/rust/tests/did.rs:41` — `assert_eq!(16, did.from_base58().unwrap().len());`
- **D4**（exit_code_gate，源码 文件）
  - `vcx/libvcx/scripts/provision_agent_keys.py:36` — `sys.exit(1)`
  - `vcx/libvcx/scripts/provision_agent_keys.py:48` — `sys.exit(1)`
  - `vcx/ci/scripts/create_npm_deb.py:15` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `wrappers/nodejs/test/index.js:59` — `t.fail('should fail b/c not enough arguments were given')`
  - `wrappers/nodejs/test/index.js:65` — `t.fail('should fail b/c too many arguments were given')`
  - `wrappers/python/tests/crypto/test_pack_message.py:42` — `# This test is expected to fail because the type is not a list`

### `hyperledger/indy-vdr` — 3/10（commit `e4902fcd5638`）

- **D1**（reject_assertion，测试 文件）
  - `libindy_vdr/tests/nym.rs:673` — `helpers::check_response_type(&err, "REJECT");`
  - `libindy_vdr/tests/author_agreement.rs:371` — `helpers::check_response_type(&err, "REJECT");`
  - `libindy_vdr/tests/author_agreement.rs:396` — `// Try to send transactions using invalid TAA`
- **D3**（address_derive，测试 文件）
  - `libindy_vdr/tests/utils/crypto.rs:23` — `let verkey = public_key.as_base58().unwrap().to_string();`
  - `libindy_vdr/tests/utils/fixtures.rs:1` — `use bs58;`
  - `libindy_vdr/tests/utils/fixtures.rs:65` — `let did = bs58::encode(rand_arr).into_string();`
- **D4**（exit_code_gate，源码 文件）
  - `wrappers/javascript/indy-vdr-shared/installBinary.js:77` — `process.exit(1)`

### `sphereon-opensource/ssi-sdk` — 4/10（commit `4f8b21c24659`）

- **D1**（reject_assertion，测试 文件）
  - `packages/sd-jwt/src/__tests__/sd-jwt-dc-itb.test.ts:120` — `await expect(sdjwt.verify(ITB_SD_JWT)).rejects.toThrow('Invalid JWT Signature')`
  - `packages/sd-jwt/src/__tests__/sd-jwt-vc.test.ts:128` — `).rejects.toThrow('No issuer (iss or VCDM 2 issuer) found in SD-JWT or no VCDM2 SD-JWT or SD-JWT VC')`
  - `packages/sd-jwt/src/__tests__/sd-jwt-vc.test.ts:246` — `await expect(presentation).rejects.toThrow('credential does not include a holder reference')`
- **D3**（address_derive，测试 文件）
  - `packages/credential-vcdm-jsonld-provider/src/__tests__/issue-verify-flow.test.ts:58` — `sponsorPrivateKeyBase58: '5gqCU5NbwU4gc62be39LXDDALKj8opj1KZszx7ULJc2k33kk52prn8D1H2pPPwm6QVKvkuo72YJSoUhzzmAFmDH8',`
  - `packages/credential-vcdm-jsonld-provider/src/__tests__/diwala.test.ts:121` — `// publicKeyBase58: 'DYGA3LbwgD66VokM9CQsB3XwrPNzoyX79P19mpPjTp4m',`
  - `packages/credential-vcdm-jsonld-provider/src/__tests__/mocks.ts:21` — `publicKeyBase58: 'AM7FSkt3ZfySQZjBEyeCLP9yCdCsv8UPKJRpfBNBUXCT',`
- **D4**（exit_code_gate，源码 文件）
  - `packages/agent-config/src/agentCreator.ts:68` — `process.exit(1)`
  - `packages/agent-config/src/agentCreator.ts:77` — `process.exit(1)`
  - `packages/agent-config/src/agentCreator.ts:82` — `process.exit(1)`
- **D5**（falsification，测试 文件）
  - `packages/sd-jwt/src/__tests__/sd-jwt-dc-itb.test.ts:101` — `it('should fail sd-jwt verification due to signature mismatch', async () => {`
  - `packages/linked-vp/src/__tests__/shared/linkedVPManagerAgentLogic.ts:81` — `it('should fail to publish already published credential', async () => {`
  - `packages/linked-vp/src/__tests__/shared/linkedVPManagerAgentLogic.ts:98` — `it('should fail to publish duplicate linkedVpId (after tenant appending)', async () => {`

### `TBD54566975/dwn-sdk-js` — 2/10（commit `0e9030144643`）

- **D1**（reject_assertion，测试 文件）
  - `tests/core/protocol-authorization.spec.ts:40` — `method: 'invalid-method'`
  - `tests/jose/jws/general.spec.ts:132` — `it('should throw an error for invalid Ed25519 JWK', async () => {`
  - `tests/jose/jws/general.spec.ts:134` — `kty : 'RSA', // Invalid key type`
- **D5**（falsification，测试 文件）
  - `tests/features/author-delegated-grant.spec.ts:868` — `it('should fail if author-delegated grant has a mismatching protocol scope - write', async () => {`
  - `tests/features/author-delegated-grant.spec.ts:921` — `it('should fail if author-delegated grant has a mismatching protocol scope - query, subscribe & read', async () => {`
  - `tests/features/author-delegated-grant.spec.ts:1063` — `it('should fail if author-delegated grant has a mismatching protocol scope - delete', async () => {`

### `cheqd/cheqd-node` — 4/10（commit `ae52af92966e`）

- **D1**（reject_assertion，测试 文件）
  - `x/oracle/client/tests/suite.go:61` — `name: "invalid operator address",`
  - `x/oracle/client/tests/suite.go:70` — `name: "invalid feeder address",`
  - `x/oracle/client/tests/suite.go:131` — `name: "invalid address",`
- **D3**（address_derive，测试 文件）
  - `x/did/tests/deactivate_diddoc_test.go:47` — `NotFoundDID := testsetup.GenerateDID(testsetup.Base58_16bytes)`
  - `x/did/tests/create_diddoc_test.go:23` — `did := testsetup.GenerateDID(testsetup.Base58_16bytes)`
  - `x/did/tests/create_diddoc_test.go:58` — `did := testsetup.GenerateDID(testsetup.Base58_16bytes)`
- **D4**（exit_code_gate，源码 文件）
  - `cmd/cheqd-noded/main.go:16` — `os.Exit(1)`
  - `installer/installer.py:2814` — `sys.exit(1)`
  - `installer/installer.py:2831` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `x/did/tests/update_diddoc_test.go:591` — `It("Should fail with error", func() {`
  - `x/resource/tests/create_resource_test.go:148` — `It("Should fail with error", func() {`
  - `tests/integration/query_convert_test.go:104` — `It("should fail WMA CUSTOM with mismatched weights", func() {`

### `iotaledger/identity.rs` — 2/10（commit `7dd527087b96`）

- **D1**（reject_assertion，测试 文件）
  - `identity_stronghold/src/tests/test_jwk_storage.rs:149` — `// INVALID: Inserting a Jwk without an `alg` parameter should fail.`
  - `identity_stronghold/src/tests/test_jwk_storage.rs:157` — `// INVALID: Inserting a Jwk with all private key components unset should fail.`
  - `identity_stronghold/src/tests/test_jwk_storage.rs:167` — `// INVALID: Inserting an Ed25519 key with the ES256 alg is not compatible.`
- **D5**（falsification，测试 文件）
  - `identity_stronghold/src/tests/test_jwk_storage.rs:149` — `// INVALID: Inserting a Jwk without an `alg` parameter should fail.`
  - `identity_stronghold/src/tests/test_jwk_storage.rs:157` — `// INVALID: Inserting a Jwk with all private key components unset should fail.`
  - `identity_iota_core/tests/e2e/identity.rs:496` — `// Trying to update a deleted DID Document must fail.`

### `hyperledger/aries-framework-javascript` — 4/10（commit `06930296a96c`）

- **D1**（reject_assertion，测试 文件）
  - `tests/setup.ts:45` — `console.error('Unhandled rejection in test', {`
  - `tests/setup.ts:49` — `testLogger.error('Unhandled rejection in test', {`
  - `tests/setup.ts:58` — `JSON.stringify([{ testPath: relativeTestPath, source: 'unhandled-rejection' }, ...logEntries])`
- **D3**（address_derive，测试 文件）
  - `packages/core/src/storage/__tests__/recordEncoding.test.ts:65` — `publicKeyBase58: 'CQZzRfoJMRzoESU2VtWrgx3rTsk9yjrjqXL2UdxWjX2q',`
  - `packages/core/src/storage/__tests__/recordEncoding.test.ts:153` — `publicKeyBase58: 'CQZzRfoJMRzoESU2VtWrgx3rTsk9yjrjqXL2UdxWjX2q',`
  - `packages/core/src/storage/__tests__/recordEncoding.test.ts:170` — `publicKeyBase58: '7SbWSgJgjSvSTc7ZAKHJiaZbTBwNM9TdFUAU1UyZfJn8',`
- **D4**（exit_code_gate，源码 文件）
  - `packages/drizzle-storage/cli/cli.ts:10` — `process.exit(1)`
  - `packages/drizzle-storage/cli/cli-definition.ts:61` — `process.exit(1)`
  - `packages/drizzle-storage/cli/cli-definition.ts:107` — `process.exit(1)`
- **D5**（falsification，测试 文件）
  - `packages/core/src/modules/sd-jwt-vc/__tests__/SdJwtVcService.test.ts:3177` — `test('Fetch type metadata with invalid vct#integrity should fail', async () => {`
  - `packages/core/src/modules/sd-jwt-vc/__tests__/SdJwtVcService.test.ts:3250` — `test('Fetch type metadata with invalid vct#integrity type (non-string) should fail', async () => {`
  - `packages/core/src/modules/vc/linked-data-proofs/__tests__/W3cJsonLdCredentialService.test.ts:526` — `it('should fail to sign credential when proofType is Ed25519Signature2020 but verificationMethod is Ed25519VerificationKey2018', async () => {`

### `walt-id/waltid-identity` — 3/10（commit `5bf2ca51be1f`）

- **D1**（reject_assertion，测试 文件）
  - `waltid-applications/waltid-web-portal2/tests/paymentProxy.test.mjs:52` — `await new Promise((resolve, reject) => {`
  - `waltid-applications/waltid-web-portal2/tests/paymentProxy.test.mjs:53` — `const timeout = setTimeout(() => reject(new Error("Built portal did not start; run npm run build first")), 15_000);`
  - `waltid-applications/waltid-web-portal2/tests/paymentProxy.test.mjs:55` — `portal.once("error", reject);`
- **D4**（exit_code_gate，源码 文件）
  - `scripts/qualify-wallet-recovery.py:220` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `waltid-applications/waltid-wallet-demo-test-fixtures/visual/test_report.py:218` — `def test_unrecognized_and_expected_failure_results_never_pass(self):`
  - `waltid-applications/waltid-wallet-demo-test-fixtures/visual/test_report.py:219` — `for result in ("unknown", "Expected Failure", None):`
  - `waltid-services/waltid-issuer-api/src/test/kotlin/id/walt/OidcIssuanceTest.kt:165` — `"Exactly one concurrent redemption must fail"`

## 怎么读

本页只证一件事：**每个 1 分都能指到具体的 test 行**。它不证那一行写得好、也不证它跑过。
如果某一分下面是注释或字符串，你看到的就是原样——请按 `docs/COMPETITOR-EVIDENCE-LINES.md` 的行号回仓核对，并在 Issue 里点名；`--check` 只能保证"有行可指"，判断"这行算不算证据"仍然是人做的事。
