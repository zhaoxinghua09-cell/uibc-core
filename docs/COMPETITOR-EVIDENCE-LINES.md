# 竞品表的每一分，指到哪一行（每次 `--run` 重写本页）

审计日 2026-11-26。这张表此前只有计数；本页把计分维度的**原始命中行**贴出来（每维最多 3 条），让你能直接判断那一分是断言还是注释里蹭到的词。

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
  - `packages/dids/test/jws-verification-behavior.test.ts:172` — `await expect(did.verifyJWS(jwsV0)).rejects.toThrow(`
  - `packages/dids/test/jws-verification-behavior.test.ts:207` — `await expect(did.verifyJWS(jwsV0, { atTime: afterRotation })).rejects.toThrow(`
  - `packages/dids/test/jws-verification-behavior.test.ts:238` — `).rejects.toThrow(/invalid_jws: signature authored with a revoked DID version/)`
- **D3**（address_derive，测试 文件）
  - `packages/dids/test/jws-verification-behavior.test.ts:15` — `publicKeyBase58: '2BS946XE3ZGDEsFSq5G3ndodLnAz2TZu1SN1FUw8EwZUC',`
  - `packages/dids/test/jws-verification-behavior.test.ts:21` — `publicKeyBase58: 'HZCZPM7PzCGow5WxopEKeQaKNGQgsZH2d9baiK3FpCYf',`
  - `packages/dids/test/jws-verification-behavior.test.ts:29` — `publicKeyBase58: '2BS946XE3ZGDEsFSq5G3ndodLnAz2TZu1SN1FUw8EwZUC',`

### `decentralized-identity/did-jwt` — 3/10（commit `63663c1f40b4`）

- **D1**（reject_assertion，测试 文件）
  - `src/__tests__/ConditionalAlgorithm.test.ts:148` — `await expect(verifyJWT(jwt, { resolver })).rejects.toThrow(JWT_ERROR.INVALID_SIGNATURE)`
  - `src/__tests__/ConditionalAlgorithm.test.ts:242` — `await expect(verifyJWT(jwt, { resolver })).rejects.toThrow(JWT_ERROR.INVALID_SIGNATURE)`
  - `src/__tests__/ConditionalAlgorithm.test.ts:410` — `await expect(verifyJWT(jwt, { resolver })).rejects.toThrow(JWT_ERROR.INVALID_SIGNATURE)`
- **D3**（address_derive，测试 文件）
  - `src/__tests__/ES256Signer.test.ts:1` — `import { hexToBytes, base58ToBytes, base64ToBytes } from '../util.js'`
  - `src/__tests__/ES256Signer.test.ts:26` — `it('signs data: privateKey base58', async () => {`
  - `src/__tests__/ES256Signer.test.ts:29` — `const signer = ES256Signer(base58ToBytes(privateKey))`
- **D4**（exit_code_gate，源码 文件）
  - `canary/unpack.mjs:38` — `process.exit(1)`
  - `canary/canary.cjs.cjs:56` — `process.exit(1)`
  - `canary/canary.cjs.cjs:178` — `process.exit(1)`

### `decentralized-identity/ethr-did-resolver` — 4/10（commit `6e0bd4770249`）

- **D1**（reject_assertion，测试 文件）
  - `packages/ethr-did-registry/src/__tests__/testUtils.ts:40` — `* explicitly to craft a payload that will be rejected as bad_signature.`
  - `packages/ethr-did-resolver/src/__tests__/wrap-did-document.test.ts:83` — `it('4.4 drops an invalid controller public key instead of crashing', () => {`
  - `packages/ethr-did-resolver/src/__tests__/wrap-did-document.test.ts:85` — `// resolve() rejects such identifiers up front; wrapping defensively drops the key.`
- **D3**（address_derive，测试 文件）
  - `packages/ethr-did-resolver/src/__tests__/resolver.regression.test.ts:70` — `it('Ed25519VerificationKey2020 in base58 (https://github.com/decentralized-identity/ethr-did-resolver/pull/106)', async () => {`
  - `packages/ethr-did-resolver/src/__tests__/resolver.regression.test.ts:75` — `'did/pub/Ed25519/veriKey/base58',`
  - `examples/ethr-7702/test/batched-updates.test.ts:98` — `// 'ed25519pubkey' → publicKeyMultibase (base58btc of 0xed01 || bytes)`
- **D4**（exit_code_gate，源码 文件）
  - `examples/ethr-7702/scripts/compile.ts:52` — `process.exit(1)`
  - `examples/ethr-7702/scripts/compile.ts:58` — `process.exit(1)`
  - `examples/ethr-7702/scripts/diagnose-did.ts:147` — `main().catch((e) => { console.error('FATAL:', e?.shortMessage ?? e); process.exit(1) })`
- **D5**（falsification，测试 文件）
  - `packages/ethr-did-registry/src/__tests__/registry.test.ts:109` — `it('should fail', async () => {`
  - `packages/ethr-did-registry/src/__tests__/registry.test.ts:115` — `it('should fail', async () => {`
  - `packages/ethr-did-registry/src/__tests__/registry.test.ts:156` — `it('should fail', async () => {`

### `decentralized-identity/veramo` — 4/10（commit `ac953d9a28db`）

- **D1**（reject_assertion，测试 文件）
  - `__tests__/mediation.test.ts:217` — `await new Promise((resolve, reject) => didCommEndpointServer?.close(resolve) ?? reject('no server'))`
  - `__tests__/shared/credentialStatus.ts:42` — `throw new Error('Invalid state.')`
  - `__tests__/shared/credentialStatus.ts:135` — `await expect(agent.verifyCredential({ credential: vc })).rejects.toThrow(`
- **D3**（address_derive，测试 文件）
  - `__tests__/shared/ethrDidFlowSigned.ts:154` — `'base58btc',`
  - `__tests__/shared/didCommWithEthrDidFlow.ts:255` — `bytesToMultibase(hexToBytes(dummyKey.publicKeyHex), 'base58btc', 'ed25519-pub'),`
  - `__tests__/shared/didCommWithEthrDidFlow.ts:597` — `'base58btc',`
- **D4**（exit_code_gate，源码 文件）
  - `packages/test-rn-app/harness/run.mjs:155` — `process.exit(1)`
  - `packages/cli/src/setup.ts:36` — `process.exit(1)`
  - `packages/cli/src/setup.ts:45` — `process.exit(1)`
- **D5**（falsification，测试 文件）
  - `__tests__/shared/credentialStatus.ts:21` — `const simulateStatusVerificationFailure = 'https://example.com/status/unexpected-failure-during-status-verification'`
  - `__tests__/shared/credentialStatus.ts:128` — `it('should fail checking credentialStatus with exception during verification', async () => {`
  - `__tests__/shared/credentialStatus.ts:141` — `it('should fail checking credentialStatus when agent doesn`t have the status type', async () => {`

### `docknetwork/sdk` — 4/10（commit `1eadcdc7a9c1`）

- **D1**（reject_assertion，测试 文件）
  - `packages/vc-delegation-engine/tests/examples.test.js:144` — `staffPresentations.invalid,`
  - `packages/vc-delegation-engine/tests/examples.test.js:148` — `console.error('staff invalid verification failure', invalidResult.verification.failures);`
  - `packages/vc-delegation-engine/tests/integration/policy-examples.integration.test.js:186` — `it('rejects delegationPolicyDigest mismatch', async () => {`
- **D3**（address_derive，测试 文件）
  - `packages/credential-sdk/tests/document.test.js:51` — `// this document contains verificationMaterial in multibase, SDK should detect and convert to base58`
  - `packages/credential-sdk/tests/document.test.js:104` — `"publicKeyBase58": "EEhtFjGByASuuNrtF1ugcke9iLLie213XWnuANif8PJt"`
  - `packages/credential-sdk/tests/document.test.js:348` — `publicKeyBase58: "EaNp37NGpe8KViTKxAdknyvUP44doH1fHnFpYqEcfUjE",`
- **D4**（exit_code_gate，源码 文件）
  - `scripts/create-jira-ticket-on-release.js:17` — `process.exit(1);`
  - `scripts/create-jira-ticket-on-release.js:242` — `process.exit(1);`
  - `examples/src/claim-deduction.js:143` — `process.exit(1);`
- **D5**（falsification，测试 文件）
  - `packages/credential-sdk/tests/serialize.test.js:9` — `test("VerifiableCredential fromJSON should fail if no type is provided", () => {`
  - `packages/credential-sdk/tests/serialize.test.js:18` — `test("VerifiableCredential fromJSON should fail if no context is provided", () => {`
  - `packages/credential-sdk/tests/serialize.test.js:27` — `test("VerifiablePresentation fromJSON should fail if no type is provided", () => {`

### `hyperledger/aries-cloudagent-python` — 4/10（commit `daf7ff8d208a`）

- **D1**（reject_assertion，测试 文件）
  - `acapy_agent/didcomm_v2/tests/test_adapters.py:58` — `invalid = await self.res_adapter.is_resolvable(self.invalid_did)`
  - `acapy_agent/didcomm_v2/tests/test_adapters.py:59` — `assert not invalid`
  - `acapy_agent/config/tests/test_injector.py:107` — `"""Test empty and invalid provider results."""`
- **D3**（address_derive，测试 文件）
  - `acapy_agent/did/tests/test_did_key_bls12381g1.py:10` — `TEST_BLS12381G1_BASE58_KEY = (`
  - `acapy_agent/did/tests/test_did_key_bls12381g1.py:19` — `[b"\xea\x01", b58_to_bytes(TEST_BLS12381G1_BASE58_KEY)]`
  - `acapy_agent/did/tests/test_did_key_bls12381g1.py:25` — `key_bytes = b58_to_bytes(TEST_BLS12381G1_BASE58_KEY)`
- **D4**（exit_code_gate，源码 文件）
  - `demo/runners/performance.py:339` — `sys.exit(1)`
  - `demo/runners/agent_container.py:1475` — `sys.exit(1)`
  - `demo/runners/support/utils.py:258` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `acapy_agent/config/tests/test_argparse.py:107` — `"""JWKS validation without an audience must fail (aud binding)."""`
  - `acapy_agent/config/tests/test_argparse.py:154` — `"""--oauth-enabled alone must fail: no way to validate tokens."""`
  - `acapy_agent/wallet/tests/test_askar.py:42` — `# Set endpoint for a Web DID should fail`

### `hyperledger/aries-framework-go` — 3/10（commit `64dd8acc0750`）

- **D1**（reject_assertion，测试 文件）
  - `test/component/storage/storage.go:2168` — `t.Run("Invalid expression formats", func(t *testing.T) {`
  - `test/component/storage/storage.go:3777` — `"Invalid test case. Expected keys, values and tags slices must be the same length.")`
  - `test/bdd/bddtests_test.go:118` — `panic(fmt.Sprintf("Invalid value found in 'TEST_SLEEP': %s", e))`
- **D3**（address_derive，测试 文件）
  - `test/bbs/package-lock.json:21` — `"bs58": "4.0.1",`
  - `test/bbs/package-lock.json:33` — `"bs58": "4.0.1",`
  - `test/bbs/package-lock.json:419` — `"bs58": {`
- **D4**（exit_code_gate，源码 文件）
  - `component/log/internal/modlog/deflog.go:44` — `// Fatalf is CRITICAL log formatted followed by a call to os.Exit(1).`
  - `component/log/internal/modlog/deflog.go:47` — `os.Exit(1)`
  - `component/models/verifiable/test-suite/verifiable_suite_test.go:327` — `os.Exit(1)`

### `hyperledger/indy-sdk` — 4/10（commit `2d47f2ff1ca6`）

- **D1**（reject_assertion，测试 文件）
  - `libindy/tests/payments.rs:438` — `let res = payments::prepare_extra_with_acceptance_data(Some("Invalid extra string"),`
  - `libindy/tests/anoncreds_demos.rs:1791` — `// - provide valid proof for invalid time`
  - `libindy/tests/anoncreds_demos.rs:1792` — `// - provide hacked proof: specify requested timestamp, actually use invalid TS`
- **D3**（address_derive，测试 文件）
  - `libindy/tests/anoncreds.rs:3823` — `let res = anoncreds::issuer_create_schema(INVALID_BASE58_DID,`
  - `libindy/tests/did.rs:266` — `let res = did::set_did_metadata(setup.wallet_handle, INVALID_BASE58_DID, METADATA);`
  - `libindy/tests/did.rs:382` — `use rust_base58::FromBase58;`
- **D4**（exit_code_gate，源码 文件）
  - `vcx/ci/scripts/gzip_so_file.py:35` — `sys.exit(1)`
  - `vcx/ci/scripts/create_npm_deb.py:15` — `sys.exit(1)`
  - `vcx/ci/scripts/create_npm_deb.py:19` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `libindy/tests/pool.rs:420` — `/* Now any request to API can failed, if pool::close works incorrect in case of pending requests.`
  - `wrappers/nodejs/test/index.js:59` — `t.fail('should fail b/c not enough arguments were given')`
  - `wrappers/nodejs/test/index.js:65` — `t.fail('should fail b/c too many arguments were given')`

### `hyperledger/indy-vdr` — 3/10（commit `e4902fcd5638`）

- **D1**（reject_assertion，测试 文件）
  - `libindy_vdr/tests/nym.rs:673` — `helpers::check_response_type(&err, "REJECT");`
  - `libindy_vdr/tests/genesis.rs:54` — `//     let mut txns = GenesisTransactions::from_transactions([r#"{invalid}"#]);`
  - `libindy_vdr/tests/get_txn.rs:93` — `// Get txn by invalid seq_no`
- **D3**（address_derive，测试 文件）
  - `libindy_vdr/tests/utils/crypto.rs:23` — `let verkey = public_key.as_base58().unwrap().to_string();`
  - `libindy_vdr/tests/utils/fixtures.rs:1` — `use bs58;`
  - `libindy_vdr/tests/utils/fixtures.rs:65` — `let did = bs58::encode(rand_arr).into_string();`
- **D4**（exit_code_gate，源码 文件）
  - `wrappers/javascript/indy-vdr-shared/installBinary.js:77` — `process.exit(1)`

### `sphereon-opensource/ssi-sdk` — 4/10（commit `4f8b21c24659`）

- **D1**（reject_assertion，测试 文件）
  - `packages/vc-status-list-issuer/__tests__/status-list-vc-handling.test.ts:155` — `it('should reject non-JWT proof formats like LD-Signatures when creating OAuth status list', async () => {`
  - `packages/vc-status-list-issuer/__tests__/status-list-vc-handling.test.ts:167` — `).rejects.toThrow("Invalid proof format 'lds' for OAuthStatusList")`
  - `packages/vc-status-list-issuer/__tests__/status-list-vc-handling.test.ts:439` — `await expect(agent.slGetStatusList({ id: 'nonexistent' })).rejects.toThrow('No status list found for id nonexistent')`
- **D3**（address_derive，测试 文件）
  - `packages/credential-vcdm/src/__tests__/message-handler.test.ts:52` — `publicKeyBase58: 'CHWxr7EA5adxzgiYUzq1Gn7zZxVudLR4wM47ioEcSd1F',`
  - `packages/credential-vcdm/src/__tests__/message-handler.test.ts:58` — `publicKeyBase58: 'A92PXJXX1ddJJdj6Av89WYvSWV5KgrhuqNcPMgpvPxj8',`
  - `packages/did-resolver-key/src/__tests__/secp521r1.test.ts:3` — `import { base58btc } from 'multiformats/bases/base58'`
- **D4**（exit_code_gate，源码 文件）
  - `packages/agent-config/src/agentCreator.ts:68` — `process.exit(1)`
  - `packages/agent-config/src/agentCreator.ts:77` — `process.exit(1)`
  - `packages/agent-config/src/agentCreator.ts:82` — `process.exit(1)`
- **D5**（falsification，测试 文件）
  - `packages/linked-vp/src/__tests__/shared/linkedVPManagerAgentLogic.ts:81` — `it('should fail to publish already published credential', async () => {`
  - `packages/linked-vp/src/__tests__/shared/linkedVPManagerAgentLogic.ts:98` — `it('should fail to publish duplicate linkedVpId (after tenant appending)', async () => {`
  - `packages/sd-jwt/src/__tests__/sd-jwt-dc-itb.test.ts:101` — `it('should fail sd-jwt verification due to signature mismatch', async () => {`

### `TBD54566975/dwn-sdk-js` — 2/10（commit `0e9030144643`）

- **D1**（reject_assertion，测试 文件）
  - `tests/store/index-level.spec.ts:57` — `await expect(successfulIndex).to.eventually.not.be.rejected;`
  - `tests/store/index-level.spec.ts:218` — `it('returns empty array if sort property is invalid', async () => {`
  - `tests/store/index-level.spec.ts:236` — `// sort by invalid property returns no results`
- **D5**（falsification，测试 文件）
  - `tests/handlers/records-write.spec.ts:881` — `it('should fail with 400 if modifying a record but its initial write cannot be found in DB', async () => {`
  - `tests/handlers/records-write.spec.ts:2345` — `it('should fail authorization if protocol definition cannot be found for a protocol-based RecordsWrite', async () => {`
  - `tests/handlers/records-write.spec.ts:2362` — `it('should fail authorization if record schema is incorrect for a protocol-based RecordsWrite', async () => {`

### `cheqd/cheqd-node` — 4/10（commit `ae52af92966e`）

- **D1**（reject_assertion，测试 文件）
  - `tests/integration/cli_diddoc_negative_test.go:280` — `//	   ii. fuzzed private key, invalid and non-matching`
  - `tests/integration/cli_diddoc_negative_test.go:290` — `//	   ii. fuzzed private key, invalid and non-matching`
  - `tests/integration/cli_diddoc_negative_test.go:359` — `//   b. sign inputs invalid length`
- **D3**（address_derive，测试 文件）
  - `tests/integration/cli_diddoc_test.go:325` — `publicKeyBase58 := testsetup.GenerateEd25519VerificationKey2018VerificationMaterial(publicKey)`
  - `tests/integration/cli_diddoc_test.go:334` — `"publicKeyBase58": publicKeyBase58,`
  - `tests/integration/cli_diddoc_test.go:361` — `newPublicKeyBase58 := testsetup.GenerateEd25519VerificationKey2018VerificationMaterial(newPublicKey)`
- **D4**（exit_code_gate，源码 文件）
  - `installer/installer.py:2814` — `sys.exit(1)`
  - `installer/installer.py:2831` — `sys.exit(1)`
  - `installer/installer.py:2835` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `tests/integration/cli_diddoc_pricing_negative_test.go:157` — `It("should fail in create diddoc message - case: fixed fee, lower amount than required", func() {`
  - `tests/integration/cli_diddoc_pricing_negative_test.go:169` — `It("should fail in update diddoc message - case: fixed fee, lower amount than required", func() {`
  - `tests/integration/cli_diddoc_pricing_negative_test.go:203` — `It("should fail in deactivate diddoc message - case: fixed fee, lower amount than required", func() {`

### `iotaledger/identity.rs` — 2/10（commit `7dd527087b96`）

- **D1**（reject_assertion，测试 文件）
  - `identity_storage/src/storage/tests/credential_validation.rs:65` — `// Test invalid expiration date.`
  - `identity_storage/src/storage/tests/credential_validation.rs:88` — `// Test invalid issuance date.`
  - `identity_storage/src/storage/tests/presentation_validation.rs:161` — `// > Validation fails due to invalid signature since key material changed.`
- **D5**（falsification，测试 文件）
  - `identity_storage/src/key_storage/tests/utils.rs:25` — `// INVALID: Inserting a Jwk without an `alg` parameter should fail.`
  - `identity_storage/src/key_storage/tests/utils.rs:33` — `// INVALID: Inserting a Jwk with all private key components unset should fail.`
  - `bindings/wasm/identity_wasm/tests/jwk_storage.ts:48` — `// INVALID: Inserting a JWK without the private key component should fail.`

### `hyperledger/aries-framework-javascript` — 4/10（commit `06930296a96c`）

- **D1**（reject_assertion，测试 文件）
  - `tests/setup.ts:45` — `console.error('Unhandled rejection in test', {`
  - `tests/setup.ts:49` — `testLogger.error('Unhandled rejection in test', {`
  - `tests/setup.ts:58` — `JSON.stringify([{ testPath: relativeTestPath, source: 'unhandled-rejection' }, ...logEntries])`
- **D3**（address_derive，测试 文件）
  - `packages/node/tests/NodeFileSystem.test.ts:35` — `hash: TypedArrayEncoder.fromBase58('4B1NxYuGxwYMe5BAyP9NXkUmbEkDATo4oGZCgjXQ3y1p'),`
  - `packages/didcomm/tests/dcql-proof-format.e2e.test.ts:741` — `recipientKeys: [TypedArrayEncoder.toBase58(publicJwk.publicKey.publicKey)],`
  - `packages/didcomm/src/__tests__/getDidCommOutboundMessageContext.test.ts:33` — `publicKey: TypedArrayEncoder.fromBase58(ourVerkey),`
- **D4**（exit_code_gate，源码 文件）
  - `packages/drizzle-storage/cli/cli.ts:10` — `process.exit(1)`
  - `packages/drizzle-storage/cli/cli-definition.ts:61` — `process.exit(1)`
  - `packages/drizzle-storage/cli/cli-definition.ts:107` — `process.exit(1)`
- **D5**（falsification，测试 文件）
  - `packages/webvh/src/dids/__tests__/WebVhDidRegistrar.test.ts:123` — `it('should fail if DID record already exists', async () => {`
  - `packages/webvh/src/dids/__tests__/WebVhDidRegistrar.test.ts:162` — `it('should fail if DID record not exists', async () => {`
  - `packages/core/src/modules/w3c-di/__tests__/EddsaJcs2022Cryptosuite.test.ts:343` — `// Even if context prefix would fail in step 4.1, an invalid proofValue MUST fail at decode first.`

### `walt-id/waltid-identity` — 3/10（commit `5bf2ca51be1f`）

- **D1**（reject_assertion，测试 文件）
  - `waltid-services/waltid-wallet-api/src/test/resources/credential-status/status-list-credential/revocation-list-with-status-message-vc-wrapped.json:19` — `"message": "invalid"`
  - `waltid-services/waltid-wallet-api/src/test/resources/credential-status/status-list-credential/revocation-list-with-status-message.json:18` — `"message": "invalid"`
  - `waltid-services/waltid-wallet-api/src/test/kotlin/E2EWalletTestLocal.kt:157` — `check(localWalletClient.get("/wallet-api/wallet/$user1Wallet/credentials").status == HttpStatusCode.Forbidden) { "Accessing strangers wallet should not work" }`
- **D4**（exit_code_gate，源码 文件）
  - `scripts/qualify-wallet-recovery.py:220` — `sys.exit(1)`
- **D5**（falsification，测试 文件）
  - `waltid-services/waltid-wallet-api/src/test/kotlin/E2EWalletTestBase.kt:373` — `* Test importing a credential with a DID mismatch (should fail)`
  - `waltid-services/waltid-wallet-api/src/test/kotlin/E2EWalletTestBase.kt:376` — `println("\nUse Case -> Test Import Credential with Mismatched DID (should fail)\n")`
  - `waltid-services/waltid-wallet-api/src/test/kotlin/E2EWalletTestBase.kt:388` — `// Should fail with BadRequest or NotFound`

## 怎么读

本页只证一件事：**每个 1 分都能指到具体的 test 行**。它不证那一行写得好、也不证它跑过。
如果某一分下面是注释或字符串，你看到的就是原样——请按 `docs/COMPETITOR-EVIDENCE-LINES.md` 的行号回仓核对，并在 Issue 里点名；`--check` 只能保证"有行可指"，判断"这行算不算证据"仍然是人做的事。
