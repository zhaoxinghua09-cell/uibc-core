# 外来证据到哪里去了：七轮读数，一个产品模块

这份台账不是手写的。`tools/foreign_to_product.py` 每次重新读七份读数、重算摘要、
并按字段路径把数字抠出来；唯一那条进了产品代码的判定还会被**重跑一遍**：
四份外来夹具重新走 `uibc_core.receipt_only.verify_detached_receipt`，判决必须与读数里
记的一致。模块漂了，台账就报错，而不是继续复述一句旧话。

`tests/test_foreign_to_product.py` 断言已提交的两份产物与重新生成的结果逐字节相同，
所以这份表没法被手改成“看起来一致”。

## 七轮

| 轮 | 语料 | 类型 | 读数 | 进产品代码 |
|---|---|---|---|---|
| 101 | foreign-vectors (@zambodotdev) | vectors | `docs/foreign-vectors-crossrun.json` | 否（只在 `tools/`） |
| 102 | foreign-vectors (@zambodotdev) / negative fixtures | negative | `docs/foreign-negative-receipts.json` | 否（只在 `tools/`） |
| 103 | agent-receipts@0.1.0 | vectors | `docs/agent-receipts-crossrun.json` | 否（只在 `tools/`） |
| 104 | ccs-conformance-vectors / canonicalization-v1 | adversarial | `docs/ccs-canonicalization-crossrun.json` | 否（只在 `tools/`） |
| 105 | ccs-conformance-vectors / detached-sig-v1 | adversarial | `docs/ccs-detached-sig-crossrun.json` | 否（只在 `tools/`） |
| 106 | ccs-conformance-vectors / detached-sig-v1 | attribution | `docs/ccs-detached-sig-gate-order.json` | 否（只在 `tools/`） |
| 107 | ccs-conformance-vectors / detached-sig-v1 | product_entry | `docs/ccs-detached-sig-entry.json` | 是 |
| 109 | ccs-conformance-vectors / mustfail-v1 | coverage | `docs/ccs-mustfail-coverage.json` | 否（只在 `tools/`） |
| 110 | ccs-conformance-vectors / v1.4.0-conformance | signed_receipts | `docs/ccs-v140-receipts-crossrun.json` | 否（只在 `tools/`） |
| 113 | ccs-conformance-vectors / v1.4.0-conformance (their valid cases, mutated) | mutation | `docs/ccs-v140-mutation.json` | 否（只在 `tools/`） |
| 114 | ccs-conformance-vectors / v1.4.0-conformance (their reason sentences) | reason_parity | `docs/ccs-v140-reason-parity.json` | 否（只在 `tools/`） |
| 116 | ccs-conformance-vectors / v1.4.0-conformance (their negatives, repaired) | repair | `docs/ccs-v140-repair.json` | 否（只在 `tools/`） |
| 117 | ccs-conformance-vectors / v1.4.0-conformance (their chain cases, re-signed here) | chain_blocked | `docs/ccs-v140-chain-blocked.json` | 否（只在 `tools/`） |
| 118 | docs/outsider-bundle (their 01-allow and 04-tampered, checked without our package) | outsider_bundle | `docs/outsider-bundle.json` | 否（只在 `tools/`） |
| 119 | the bundle's own output (a stranger's receipt, before one exists) | outsider_receipt_slot | `docs/independent-run-slot.json` | 否（只在 `tools/`） |
| 120 | docs/outsider-bundle.zip, run as a subprocess and fed to the slot | outsider_loop | `docs/outsider-loop.json` | 否（只在 `tools/`） |
| 121 | the re-issued bundle: receipts pinned to a bundle version, and a hand-written one | bundle_binding | `docs/outsider-loop.json` | 否（只在 `tools/`） |
| 122 | docs/outsider-bundle cases, judged by a Go checker | third_language | `docs/verifier-languages.json` | 否（只在 `tools/`） |
| 123 | the peer's own repository files and PyPI metadata, snapshotted | peer_snapshot | `docs/peer-reading-20261203.json` | 否（只在 `tools/`） |
| 124 | the challenge the bundle ships and the slot that reads it | challenge_boundary | `docs/independent-run-slot.json` | 否（只在 `tools/`） |
| 125 | the ledger of issued challenges and the invitation that carries one | challenge_ledger | `docs/outsider-loop.json` | 否（只在 `tools/`） |
| 126 | the issue date on each challenge and the run time on each receipt | challenge_timing | `docs/outsider-loop.json` | 否（只在 `tools/`） |
| 127 | the date each receipt landed, recorded by the merge rather than by the runner | arrival | `docs/outsider-loop.json` | 否（只在 `tools/`） |
| 128 | the window GitHub assigned to the pull request that carried the file | arrival_bracket | `docs/arrival-third-clock.json` | 否（只在 `tools/`） |
| 129 | whether a receipt's arrival has a window outside this repository | arrival_count | `docs/outsider-loop.json` | 否（只在 `tools/`） |
| 130 | the two doors a receipt can come in by, kept as two numbers | channel_split | `docs/mail-channel.json` | 否（只在 `tools/`） |
| 131 | the stored count against a formula recomputed from the receipts and the two logs | standing_formula | `docs/standing-formula.json` | 否（只在 `tools/`） |
| 132 | the standing page printing a count the formula supports | count_source | `docs/our-standing.json` | 否（只在 `tools/`） |
| 133 | every rule run in order, as one verdict | chain | `docs/trust-check.json` | 否（只在 `tools/`） |
| 134 | the same chain on four interpreters | matrix | `docs/trust-matrix.json` | 否（只在 `tools/`） |
| 135 | one planted inconsistency, caught per interpreter | negative-control | `docs/trust-negative.json` | 否（只在 `tools/`） |
| 136 | the first CI run of the chain, and what it caught | ci-observation | `docs/trust-negative.json` | 否（只在 `tools/`） |
| 137 | the base oracle's red line, case by case | explained-red | `docs/trusted-verify.json` | 否（只在 `tools/`） |

合计：33 轮读数、23 份外来语料、**1 个产品模块**。

## 读数原文里的数字（每次重建都重新抠一遍）

- 第 101 轮：vectors_total=12、legs_matching=9、key_binding_match=true、receipt_chain_all_match={"count": 3, "all_true": true}
- 第 102 轮：all_refusals_landed=true、cases_from_their_bytes=["N1_tampered_decision", "N2_high_S_malleability"]、cases_constructed=["C0_constructive_control", "N3_seq_gap", "N4_thumbprint_mismatch", "N4_ordering_discriminator"]
- 第 103 轮：cases=8、payload_hash_match=8、signature_verdict_match=8、errors_match=8
- 第 104 轮：assertions_passed=20、assertions=20、manifest_pinned=16、manifest_ok=true
- 第 105 轮：cases_match_expected="4/4"、manifest_pinned_ok=7、manifest_pinned_total=7、cross_case_ok=true
- 第 106 轮：labels_agree=4、labels_total=4、false_negatives_if_envelope_canonical_required=["detached-allow.json"]
- 第 107 轮：shape_matches="4/4"、verdicts_total=4、distinct_verdicts=["INVALID_SIGNATURE", "MISSING_SIGNATURE", "PAYLOAD_UNPARSEABLE", "SELF_DECLARED_KEY_MATCHES"]、read_only=true、provenance_false_everywhere=true
- 第 109 轮：vectors_total=15、must_fail_total=14、verdicts_we_issued=1、verdicts_refused=1、dimensions_out_of_our_layer=["Cost", "Latency", "Security", "Structure"]
- 第 110 轮：cases_total=66、positives_verified="6/6"、negatives_caught=60、negatives_total=60、agreement="66/66"
- 第 113 轮：positives_available=8、neutral_receipts_applied=48、neutral_still_admitted=48、neutral_false_positives=0
- 第 114 轮：negatives=60、reason_agrees=60、ship_their_own_checks=5
- 第 116 轮：negatives=60、repair_attempted=21、admitted_after_repair=21
- 第 117 轮：cases_with_a_chain_json=6、cases_blocked_to_outsiders=6、private_key_files=[]
- 第 118 轮：files=17、cases=[{"case": "01-allow", "expected_verdict": "valid", "files": ["expected.json", "public-key.b64", "receipt.json", "signature.sig", "signing-input.jcs"]}, {"case": "04-tampered", "expected_verdict": "invalid", "files": ["expected.json", "public-key.b64", "receipt-tampered.json", "signature.sig", "signing-input-tampered.jcs"]}]、independent_runs=0、selfcheck_ok=true
- 第 119 轮：slots=1、receipts_found=0、receipts_accepted=0、occupied=false
- 第 120 轮：loop_closed=true、runs=[{"agrees_with_expected": true, "case": "01-allow", "challenge_file": "CHALLENGE.json", "exit_code": 0, "path": "allow-receipt.json", "stdout_tail": "01-allow -> valid (expected valid, agrees True)", "verdict": "valid"}, {"agrees_with_expected": true, "case": "04-tampered", "challenge_file": "CHALLENGE.json", "exit_code": 0, "path": "tampered-receipt.json", "stdout_tail": "04-tampered -> invalid (expected invalid, agrees True)", "verdict": "invalid"}]、our_own_dry_run_refused=false
- 第 121 轮：loop_closed=true、fabrication_accepted=false
- 第 122 轮：status="ran"、agree_with_python=true、languages=["python", "javascript", "go"]
- 第 123 轮：peer_rows_with_public_record=8、peer_own_languages=["Go", "Python", "Rust", "TypeScript"]、corrections_to_our_reading=[{"field": "interop_registry.rows_with_public_record", "now": 8, "previous": 9, "why": "the legend row '| `ran & verified` | result is on the public record…' was counted as an entry; recounting the table gives 8"}]
- 第 124 轮：challenge_issued="791c4c636be150457bdce532eccce0133aa321d1465528da6cc004ab43368acb"、one_receipt_per_case=true、receipts_accepted=0、occupied=false
- 第 125 轮：issued=2、spent_by_this_run=["bundle"]、unissued_challenge_refused=true、two_challenges_two_runs=true
- 第 126 轮：backdated_refused=false、fabricator_with_a_time_still_accepted=true
- 第 127 轮：run_after_arrival_refused=false、loop_runs_judged_with_an_arrival=2
- 第 128 轮：arrivals_before_the_pull_request=0、arrivals_after_it_closed=0
- 第 129 轮：bracketed_run_counts=true、unbracketed_run_does_not_count=false
- 第 130 轮：bracketed_runs=0、mail_runs=0
- 第 131 轮：counted=0、disagreements_with_the_reading=0
- 第 132 轮：formula_agrees=true、independent_party_runs=0
- 第 133 轮：all_steps_agree=true、failed_steps=0
- 第 134 轮：versions_green=4、all_green=false、ci_observed=true
- 第 135 轮：versions_caught=4、all_caught=true、planted_step="channels"
- 第 136 轮：versions_caught=4、all_caught=true
- 第 137 轮：cases_total=58、disagreeing=0、base_verifier=["0.5.8"]

## 唯一的产品入口，重跑结果

- 模块 `uibc_core.receipt_only`，函数 `verify_detached_receipt`
- 重放夹具 4 份，判决与读数一致：是
- 当前判决词：`INVALID_SIGNATURE`、`MISSING_SIGNATURE`、`PAYLOAD_UNPARSEABLE`、`SELF_DECLARED_KEY_MATCHES`
- 每行 `provenance: false`：是

为什么只有一个是产品模块：第 101–106 轮量的是别人发布的东西，测量留在 tools/ 里就够了。第 107 轮的发现是一个调用方必须能调用的规则，所以只有它挣到一个产品模块。为了让东西看着齐全而多加模块，是让产品变宽，不是变真。

## 口径

七轮读数，一个产品模块。这不是广度声明，而是“形状上是调用方必须能调用的规则”的发现计数。landed_in_product 只表示它从 uibc_core 可调用，不表示它对；每份读数各自带着自己的 limit，这份台账不把其中任何一条复述成保证。
