# 跳过账：每一个「不跑」的决定，和它说的理由

生成：`python tools/skip_ledger.py --write`。核验：`--check`（`make check` 里跑）。

一个被跳过的检查和一个通过的检查，在终端里看起来是一回事——都算「没红」。这份账把每一次「决定不跑」摊开：在哪个文件、第几行、决定的是一整个文件还是一个用例、当时写的理由是哪句话。

**它不判理由对不对。**「sdist 不带 `.github/`」和「这个检查老红先跳过」在这张表里长得一样；区别只能由读的人判断。它只拒绝沉默：没有理由、或理由短于 25 个字符的跳过，`--check` 直接红。

## 总量

- 跳过点 **166** 个，分布在 **95** 个文件里。
- 其中整文件级 **18** 个（一个条件让整个模块不跑），装饰器级 **78** 个，用例级 **70** 个。

## 整文件级：一个条件挡住了什么

装饰器和用例级的跳过让一条测试不跑；整文件级的让**一个文件里所有用例都不跑**。文件还在、import 还成功、套件还是绿的，所以单独列出来：条件是哪一句、本文件写了多少条用例（静态数 `def test_`，不是收集数，也不含夹具驱动的参数化）。

| 文件 | 守卫条件（源码原文） | 本文件用例 | 理由 |
| --- | --- | ---: | --- |
| `tests/test_agent_card_receipt_corpus.py` | `not CORPUS or not os.path.isfile(os.path.join(CORPUS or '', 'MANIFEST.json'))` | 4 | set UIBC_AGENT_CARD_RECEIPT_CORPUS to the corpus directory to read it |
| `tests/test_authority_at_dispatch_corpus.py` | `not CORPUS or not os.path.isdir(CORPUS or '')` | 8 | set UIBC_AUTHORITY_AT_DISPATCH_CORPUS to the corpus directory to read it |
| `tests/test_bid_crossjs.py` | `shutil.which('node') is None` | 4 | node is not installed; the cross-check cannot run |
| `tests/test_delegation_chain_corpus.py` | `not CORPUS or not os.path.isdir(CORPUS or '')` | 5 | set UIBC_DELEGATION_CHAIN_CORPUS to the corpus directory to read it |
| `tests/test_delegator_right_corpus.py` | `not CORPUS or not os.path.isdir(CORPUS or '')` | 5 | set UIBC_DELEGATOR_RIGHT_CORPUS to the corpus directory to read it |
| `tests/test_family_coverage.py` | `not os.path.isfile(TOOL)` | 4 | tools/ is not shipped in every archive; this guard runs in a checkout |
| `tests/test_key_revocation_list_corpus.py` | `not CORPUS or not os.path.isfile(os.path.join(CORPUS or '', 'MANIFEST.json'))` | 2 | set UIBC_KEY_REVOCATION_CORPUS to the corpus directory to read it |
| `tests/test_nightly_covers_the_documents.py` | `not os.path.isfile(WORKFLOW)` | 6 | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_pre_push_hook.py` | `not os.path.exists(HOOK)` | 7 | .githooks/ ships with the repository, not with the sdist |
| `tests/test_refusal_reason_corpus.py` | `not CORPUS` | 5 | UIBC_REFUSAL_REASON_CORPUS is not set |
| `tests/test_release_bytes_are_per_tag.py` | `not os.path.isfile(_WORKFLOW) or not os.path.isfile(_ARCHIVE)` | 6 | needs the workflow file and a published archive; an sdist has neither |
| `tests/test_release_chain_is_wired.py` | `not all((os.path.isfile(p) for p in (WORKFLOW, os.path.join(REPO, 'docs', 'LAB-PROTOCOL.md'), os.path.join(REPO, 'docs', 'COMPETITIVE-STATE.md'), os.path.join(REPO, 'tools', 'anchor_release_digests.py'))))` | 13 | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_report_schema.py` | `not (os.path.isdir(FIXTURES) and os.path.exists(SCHEMA) and os.path.exists(LINT))` | 6 | interop/ and fixtures/ are repository material, not sdist payload; run this from a checkout |
| `tests/test_report_schema_families.py` | `not (os.path.exists(LINT) and all((os.path.exists(p) for p in SCHEMAS.values())))` | 38 | interop/ and tools/ are repository material, not sdist payload; run this from a checkout |
| `tests/test_revocation_delta_corpus.py` | `not CORPUS or not os.path.isfile(CORPUS or '')` | 5 | set UIBC_REVOCATION_DELTA_CORPUS to the shared vectors file to read it |
| `tests/test_the_gate_runs_on_the_branch_not_only_on_the_pull_request.py` | `not os.path.isfile(CI)` | 6 | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_vendored_corpus.py` | `not os.path.isdir(CORPUS)` | 6 | docs/ is not shipped in the sdist; the vendored corpus lives there |
| `tests/test_verify_report.py` | `not os.path.isdir(FIXTURES)` | 7 | fixtures directory absent |

## 整文件级按机制分：挡的是「材料」还是「环境」

同一句「条件不满足」，背后的东西不一样：有的是**仓库里有、压缩包里没有**（`.github/`、`tools/`、`interop/`），装 sdist 的人本来就看不到；有的是**机器上没设那个变量**，在 CI 里也不一定设。三档数字如下，文件清单跟着列，方便判断「这一档该不该在 CI 里补」。

| 机制 | 文件 | 用例（静态数） | 意思 | 文件清单 |
| --- | ---: | ---: | --- | --- |
| `path` | 10 | 99 | material that a checkout has and an archive does not (.github/, tools/, interop/, fixtures/) | `test_family_coverage.py`、`test_nightly_covers_the_documents.py`、`test_pre_push_hook.py`、`test_release_bytes_are_per_tag.py`、`test_release_chain_is_wired.py`、`test_report_schema.py`、`test_report_schema_families.py`、`test_the_gate_runs_on_the_branch_not_only_on_the_pull_request.py`、`test_vendored_corpus.py`、`test_verify_report.py` |
| `environment` | 7 | 34 | a directory or file named by an environment variable, unset on this machine | `test_agent_card_receipt_corpus.py`、`test_authority_at_dispatch_corpus.py`、`test_delegation_chain_corpus.py`、`test_delegator_right_corpus.py`、`test_key_revocation_list_corpus.py`、`test_refusal_reason_corpus.py`、`test_revocation_delta_corpus.py` |
| `interpreter` | 1 | 4 | a program that has to be on PATH (node) | `test_bid_crossjs.py` |

## 环境变量那一档：8 个语料，仓库里没有，CI 里也没设

这 8 个文件读的是**别人的语料**（逐条向量），故意不 vendor 进本仓——把别人的树抄进来，证据就变成我们的了。所以它们在 checkout 里、在 CI 里、在 sdist 里都不会跑，只有有人把目录挂上、并把变量指过去时才跑。这一节把变量名逐个写出来，`--check` 要求页面上的名字与源码里出现的名字完全一致：多一个、少一个都红。

**这一节回答的是「为什么不补」，不是「已经补了」。**

| 变量 | 文件 | 挂上之后会跑几条用例 |
| --- | --- | ---: |
| `UIBC_AGENT_CARD_RECEIPT_CORPUS` | `test_agent_card_receipt_corpus.py` | 4 |
| `UIBC_AUTHORITY_AT_DISPATCH_CORPUS` | `test_authority_at_dispatch_corpus.py` | 8 |
| `UIBC_DELEGATION_CHAIN_CORPUS` | `test_delegation_chain_corpus.py` | 5 |
| `UIBC_DELEGATOR_RIGHT_CORPUS` | `test_delegator_right_corpus.py` | 5 |
| `UIBC_KEY_REVOCATION_CORPUS` | `test_key_revocation_list_corpus.py` | 2 |
| `UIBC_REFUSAL_REASON_CORPUS` | `test_refusal_reason_corpus.py` | 5 |
| `UIBC_REVOCATION_DELTA_CORPUS` | `test_revocation_delta_corpus.py` | 5 |

## 逐条（含整文件级重复列一次，因为那一行也决定了一条装饰器）

| 文件 | 行 | 范围 | 理由（原文） |
| --- | ---: | --- | --- |
| `tests/test_aac_emit.py` | 63 | marker | pip install agent-action-capsule |
| `tests/test_aac_emit.py` | 69 | marker | pip install agent-action-capsule |
| `tests/test_aee_rail.py` | 50 | marker | agent_evidence_vectors corpus not installed |
| `tests/test_agent_card_receipt_corpus.py` | 26 | module | set UIBC_AGENT_CARD_RECEIPT_CORPUS to the corpus directory to read it |
| `tests/test_agent_card_receipt_corpus.py` | 26 | marker | set UIBC_AGENT_CARD_RECEIPT_CORPUS to the corpus directory to read it |
| `tests/test_anchor_replan.py` | 76 | test | this tree has no Makefile, and the make targets are what the plan reads |
| `tests/test_anchor_second_impl.py` | 55 | marker | node is not installed here, so the second implementation cannot be compared |
| `tests/test_archive_carries_its_verifier.py` | 43 | marker | needs a published archive |
| `tests/test_archive_carries_its_verifier.py` | 66 | marker | needs a published archive |
| `tests/test_authority_at_dispatch_corpus.py` | 31 | module | set UIBC_AUTHORITY_AT_DISPATCH_CORPUS to the corpus directory to read it |
| `tests/test_authority_at_dispatch_corpus.py` | 31 | marker | set UIBC_AUTHORITY_AT_DISPATCH_CORPUS to the corpus directory to read it |
| `tests/test_axis_provenance.py` | 82 | marker | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_axis_registry.py` | 90 | test | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_axis_rule.py` | 55 | marker | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_axis_snapshot.py` | 52 | marker | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_bid_crossjs.py` | 25 | module | node is not installed; the cross-check cannot run |
| `tests/test_bid_crossjs.py` | 25 | marker | node is not installed; the cross-check cannot run |
| `tests/test_bring_your_own.py` | 35 | test | published archive not in this tree |
| `tests/test_build_from_commit.py` | 24 | test | no git here: --from-commit is a question about a commit |
| `tests/test_candidates.py` | 20 | test | sdist has no .git; the candidate claims need a checkout to rebuild |
| `tests/test_canonicalize_threeway_gate.py` | 26 | marker | the sdist ships no docs table, so the gate has nothing to compare |
| `tests/test_canonicalize_threeway_gate.py` | 33 | marker | the sdist ships no docs table, so the gate has nothing to compare |
| `tests/test_chain_second_impl.py` | 49 | marker | node is not installed here, so the chain second implementation cannot run |
| `tests/test_ci_entry_parity.py` | 31 | test | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_ci_gate_commands.py` | 34 | test | this file runs a checkout's commands; an sdist has no HEAD |
| `tests/test_ci_gate_commands.py` | 121 | marker | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_ci_gate_commands.py` | 137 | marker | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_ci_gate_commands.py` | 145 | marker | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_ci_gate_commands.py` | 153 | marker | a worktree's .git is a pointer; --stable would compare this copy against the other clone's HEAD |
| `tests/test_ci_ships_its_own_results.py` | 22 | test | the sdist ships no workflows, so there is no CI leg to read here |
| `tests/test_ci_step_audit.py` | 51 | marker | the source archive does not ship .github/workflows |
| `tests/test_ci_step_audit.py` | 72 | marker | the source archive does not ship .github/workflows |
| `tests/test_ci_step_body.py` | 37 | marker | the source archive does not ship .github/workflows, so there is no ci.yml to read |
| `tests/test_ci_step_body.py` | 39 | marker | this machine has no bash, and the step bodies are bash; the runner does |
| `tests/test_ci_verdict_job.py` | 38 | test | this archive is an sdist and does not carry .github/, so the workflow cannot be read here - the check runs in a git clone |
| `tests/test_ci_verdict_job.py` | 137 | test | this archive carries no docs/, so the declaration table is not here - the check runs in a git clone, not in an sdist |
| `tests/test_ci_verdict_job.py` | 168 | test | no make binary on this machine, so GNU make's flattening cannot be measured here |
| `tests/test_claims_against_receipts.py` | 17 | test | an sdist carries no docs/claims-register.md |
| `tests/test_claims_against_receipts.py` | 52 | test | an sdist carries no docs/ receipts |
| `tests/test_competitor_defects.py` | 106 | test | this archive carries no .github/workflows; the CI step is checked where the workflow lives, in the repository |
| `tests/test_competitor_sigstore_inclusion.py` | 19 | test | receipt not built in this checkout |
| `tests/test_competitor_sigstore_inclusion.py` | 47 | test | an sdist carries no docs/ receipts |
| `tests/test_conformance_regen.py` | 110 | marker | needs .git (the generator walks tracked files) and a reading taken on this platform |
| `tests/test_controls_are_real.py` | 28 | test | the controls page or the workflow is not in this tree (sdist) |
| `tests/test_crosscheck_go.py` | 24 | marker | third-party Go check unavailable: no go toolchain on this runner's PATH |
| `tests/test_crosscheck_pymerkle.py` | 34 | marker | third-party cross-check unavailable: pymerkle absent from this interpreter |
| `tests/test_decision_kernel_smt.py` | 20 | marker | z3-solver is not installed; proofs cannot run here |
| `tests/test_decision_kernel_smt.py` | 33 | marker | z3-solver is not installed; proofs cannot run here |
| `tests/test_delegation_chain_corpus.py` | 33 | module | set UIBC_DELEGATION_CHAIN_CORPUS to the corpus directory to read it |
| `tests/test_delegation_chain_corpus.py` | 33 | marker | set UIBC_DELEGATION_CHAIN_CORPUS to the corpus directory to read it |
| `tests/test_delegator_right_corpus.py` | 31 | module | set UIBC_DELEGATOR_RIGHT_CORPUS to the corpus directory to read it |
| `tests/test_delegator_right_corpus.py` | 31 | marker | set UIBC_DELEGATOR_RIGHT_CORPUS to the corpus directory to read it |
| `tests/test_every_job_declares_a_timeout.py` | 20 | test | sdist does not ship .github/workflows |
| `tests/test_every_shipped_anchor_version_is_checkable.py` | 71 | test | '%s ships no ATTESTATION.json; nothing to cross-check' % version.name |
| `tests/test_every_shipped_anchor_version_is_checkable.py` | 82 | test | '%s records no sha256 at all; the shape of this file changed' % version.name |
| `tests/test_external_crypto.py` | 30 | marker | cryptography is not installed; no third party to compare against |
| `tests/test_f6_rotation_revocation.py` | 132 | marker | needs a POSIX shell: two subprocess tests fail with FileNotFoundError [WinError 2] on Windows (declared in the README note of PR #425). F6 item (4) stays PARTIAL. |
| `tests/test_family_coverage.py` | 20 | module | tools/ is not shipped in every archive; this guard runs in a checkout |
| `tests/test_family_coverage.py` | 20 | marker | tools/ is not shipped in every archive; this guard runs in a checkout |
| `tests/test_family_coverage.py` | 36 | marker | the map is a docs-side artefact |
| `tests/test_family_coverage.py` | 43 | marker | the map is a docs-side artefact |
| `tests/test_foreign_runner.py` | 111 | marker | node is not installed here |
| `tests/test_identity_adapter.py` | 39 | test | the CA certificate fixture is not in this checkout, so nothing parses |
| `tests/test_interop_dsse_external.py` | 37 | marker | securesystemslib/cryptography not installed (the `verify` extra); a missing third party is skipped, never counted as a passing one |
| `tests/test_iverify_pubkey_pin.py` | 39 | marker | mutation benchmark packages not on disk |
| `tests/test_job_verdicts_fixtures.py` | 119 | test | this archive carries no tests/fixtures/jobs, so the pinned payloads are not here - the check runs in a git clone, not in an sdist |
| `tests/test_job_verdicts_fixtures.py` | 346 | test | an sdist has the payloads but not the history, so ancestry cannot be checked |
| `tests/test_job_verdicts_fixtures.py` | 366 | test | this archive is an sdist and carries no .github/, so the workflow cannot be read here - the staleness check runs in a git clone |
| `tests/test_job_verdicts_fixtures.py` | 403 | test | this archive is an sdist: it carries the fingerprints but not the workflow they were taken from, so the comparison cannot run here |
| `tests/test_job_verdicts_fixtures.py` | 406 | test | this archive carries no tests/fixtures/jobs/ci-workflow-digests.json, so the step bodies were never fingerprinted here - this runs in a git clone |
| `tests/test_job_verdicts_fixtures.py` | 477 | test | this archive is an sdist and carries no .github/, so the refs cannot be read here - the pin check runs in a git clone |
| `tests/test_job_verdicts_fixtures.py` | 522 | test | this archive is an sdist and carries no .github/, so there is no copy to mutate - the comment check runs in a git clone |
| `tests/test_job_verdicts_fixtures.py` | 561 | test | this archive is an sdist and carries no .github/, so the workflow cannot be read here - the asymmetry check runs in a git clone |
| `tests/test_job_verdicts_fixtures.py` | 601 | test | this archive is an sdist and carries no .github/, so the step list cannot be read here - the comparison runs in a git clone |
| `tests/test_job_verdicts_fixtures.py` | 759 | test | not a git checkout, so the attributes cannot be asked |
| `tests/test_job_verdicts_fixtures.py` | 767 | test | the index is not readable here |
| `tests/test_job_verdicts_fixtures.py` | 814 | test | this archive is an sdist and carries no docs/, so the declaration table cannot be read here - it is checked in a git clone |
| `tests/test_key_revocation_list_corpus.py` | 19 | module | set UIBC_KEY_REVOCATION_CORPUS to the corpus directory to read it |
| `tests/test_key_revocation_list_corpus.py` | 19 | marker | set UIBC_KEY_REVOCATION_CORPUS to the corpus directory to read it |
| `tests/test_lab_bundle.py` | 147 | marker | set UIBC_SLOW=1 to run the full release script |
| `tests/test_langchain_live.py` | 36 | marker | langchain-core not installed |
| `tests/test_lgd_eval_provenance.py` | 112 | marker | git is not on PATH here, and the provenance check reads history through git |
| `tests/test_lint_is_in_the_entry_point.py` | 27 | marker | make is not installed here |
| `tests/test_lint_is_in_the_entry_point.py` | 28 | marker | this tree carries no Makefile (an archive built before it shipped) |
| `tests/test_lint_is_in_the_entry_point.py` | 62 | test | an sdist carries no .github/; the workflow comparison is a checkout check |
| `tests/test_nightly_covers_the_documents.py` | 26 | module | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_nightly_covers_the_documents.py` | 26 | marker | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_nostr_anchor.py` | 91 | marker | coincurve is not installed here, so the libsecp256k1 cross-check cannot run |
| `tests/test_nostr_anchor.py` | 132 | marker | pynostr is not installed here, so the reference implementation cannot run |
| `tests/test_outsider_board.py` | 28 | test | the board has not been generated in this extraction |
| `tests/test_outsider_entry.py` | 150 | marker | no curl to exercise the reader's path |
| `tests/test_outsider_rerun.py` | 240 | test | no CRLF blob in this extraction; nothing to fold |
| `tests/test_outsider_rerun.py` | 407 | test | git is not installed here |
| `tests/test_outsider_rerun.py` | 431 | test | this receipt was sealed on an extracted tree |
| `tests/test_outsider_rerun.py` | 466 | test | git is not installed here |
| `tests/test_outsider_rerun.py` | 528 | test | git is not installed here |
| `tests/test_outsider_rerun.py` | 575 | test | this tree has no history; the fallback to the clock is the other path |
| `tests/test_outsider_rerun.py` | 599 | test | git is not available here |
| `tests/test_outsider_seal_preflight.py` | 35 | test | git is not on PATH here; the seal preflight shells out to git |
| `tests/test_own_corpus_measure.py` | 35 | test | '%s is not in this distribution' % os.path.relpath(path, ROOT) |
| `tests/test_own_corpus_measure.py` | 64 | test | the vector package is not in this distribution |
| `tests/test_own_corpus_measure.py` | 80 | test | the vector package is not in this distribution |
| `tests/test_parity_board.py` | 57 | marker | node is not installed here, so the JavaScript half of the board check cannot run |
| `tests/test_pin_gate.py` | 18 | test | this tree has no .github/workflows; the publish gate lives there |
| `tests/test_platform_matrix.py` | 45 | test | the sdist does not graft .github/, so the repository workflow is absent |
| `tests/test_platform_matrix.py` | 56 | test | the sdist does not graft .github/ |
| `tests/test_pre_push_hook.py` | 29 | module | .githooks/ ships with the repository, not with the sdist |
| `tests/test_pre_push_hook.py` | 29 | marker | .githooks/ ships with the repository, not with the sdist |
| `tests/test_proof_inventory_matches_the_tool.py` | 21 | test | not a git checkout; the inventory counts tracked files |
| `tests/test_prove_kernel_mutants.py` | 19 | marker | z3-solver is not installed; proofs cannot run here |
| `tests/test_prove_kernel_mutants.py` | 32 | marker | z3-solver is not installed; proofs cannot run here |
| `tests/test_published_anchor.py` | 29 | marker | no published anchor in this tree |
| `tests/test_published_anchor.py` | 53 | marker | node is not installed here |
| `tests/test_push_readiness.py` | 193 | marker | this tree is a source archive with no .git, so there is no branch and no heads to hold a reading about; the repository is checked in a clone |
| `tests/test_push_readiness.py` | 383 | marker | this tree is a source archive with no .git, so there is no branch and no heads to hold a reading about; the repository is checked in a clone |
| `tests/test_push_readiness.py` | 408 | marker | this tree is a source archive with no .git, so there is no branch and no heads to hold a reading about; the repository is checked in a clone |
| `tests/test_push_readiness.py` | 639 | marker | sdist does not ship .github/workflows |
| `tests/test_push_readiness.py` | 660 | marker | sdist does not ship .github/workflows |
| `tests/test_push_readiness.py` | 676 | marker | sdist does not ship .github/workflows |
| `tests/test_push_workflows.py` | 26 | test | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_reach_ladder_svg.py` | 18 | test | 'artefact not built in this checkout: %s' % os.path.basename(path) |
| `tests/test_readme_crosswalk_counts.py` | 31 | test | committed crosswalk results are not shipped inside the sdist |
| `tests/test_rebuild.py` | 116 | test | unpacked sdist, not a checkout: no .github/workflows/ci.yml |
| `tests/test_receipt_node_parity.py` | 65 | marker | node is not installed on this machine |
| `tests/test_recheck.py` | 37 | test | committed crosswalk results are not shipped inside the sdist |
| `tests/test_recheck.py` | 43 | test | committed crosswalk results are not shipped inside the sdist |
| `tests/test_records_surface.py` | 116 | marker | agent_evidence_vectors corpus not installed |
| `tests/test_refs_check.py` | 95 | test | the report this reads was never produced in this tree |
| `tests/test_refs_check.py` | 99 | test | this report records no moves, so there is no renamed citation to check |
| `tests/test_refs_check.py` | 109 | test | the report this reads was never produced in this tree |
| `tests/test_refs_check.py` | 113 | test | this report records no moves, so there is no renamed citation to check |
| `tests/test_refusal_reason_corpus.py` | 23 | module | UIBC_REFUSAL_REASON_CORPUS is not set |
| `tests/test_refusal_reason_corpus.py` | 23 | marker | UIBC_REFUSAL_REASON_CORPUS is not set |
| `tests/test_release_bytes_are_per_tag.py` | 24 | module | needs the workflow file and a published archive; an sdist has neither |
| `tests/test_release_bytes_are_per_tag.py` | 24 | marker | needs the workflow file and a published archive; an sdist has neither |
| `tests/test_release_chain_is_wired.py` | 22 | module | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_release_chain_is_wired.py` | 22 | marker | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_release_preconditions.py` | 20 | test | this tree has no .github/workflows; the publish gate lives there |
| `tests/test_report_schema.py` | 42 | module | interop/ and fixtures/ are repository material, not sdist payload; run this from a checkout |
| `tests/test_report_schema.py` | 42 | marker | interop/ and fixtures/ are repository material, not sdist payload; run this from a checkout |
| `tests/test_report_schema_families.py` | 37 | module | interop/ and tools/ are repository material, not sdist payload; run this from a checkout |
| `tests/test_report_schema_families.py` | 37 | marker | interop/ and tools/ are repository material, not sdist payload; run this from a checkout |
| `tests/test_reseal_plan_gate.py` | 74 | marker | sdist does not ship .github/workflows; repo-only guard |
| `tests/test_revocation_delta_corpus.py` | 26 | module | set UIBC_REVOCATION_DELTA_CORPUS to the shared vectors file to read it |
| `tests/test_revocation_delta_corpus.py` | 26 | marker | set UIBC_REVOCATION_DELTA_CORPUS to the shared vectors file to read it |
| `tests/test_revocation_list_corpus.py` | 19 | marker | set UIBC_REVOCATION_CORPUS to a checkout of corpora/vectors-revocation-list |
| `tests/test_robustness.py` | 31 | marker | the clean fixture is required |
| `tests/test_same_ruler_svg.py` | 33 | test | '%s is not in this distribution' % os.path.relpath(path, ROOT) |
| `tests/test_sdist_commands_agree.py` | 35 | test | this comparison needs the repository, not the archive |
| `tests/test_second_machine_suite.py` | 189 | marker | process-group kill is the POSIX path |
| `tests/test_stranger_own_check.py` | 87 | test | an sdist carries no docs/ receipts |
| `tests/test_the_gate_runs_on_the_branch_not_only_on_the_pull_request.py` | 22 | module | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_the_gate_runs_on_the_branch_not_only_on_the_pull_request.py` | 22 | marker | .github/workflows is not shipped in the sdist; this guard runs in a checkout |
| `tests/test_tree_digest_second_impl.py` | 31 | test | 'not the full source tree, missing ' + ', '.join(missing) |
| `tests/test_tree_digest_second_impl.py` | 41 | test | node is not on PATH, so the second implementation of the tree digest cannot run |
| `tests/test_trusted_oracle_patch.py` | 30 | marker | patch application needs git and a work tree (absent in the sdist) |
| `tests/test_upstream_corpus_watch.py` | 36 | test | '%s is not in this distribution' % os.path.relpath(path, ROOT) |
| `tests/test_upstream_ledger.py` | 18 | test | ledger receipt not built in this checkout |
| `tests/test_upstream_ledger.py` | 57 | test | an sdist carries no docs/ receipts |
| `tests/test_v14_ots_anchor.py` | 83 | marker | opentimestamps not installed; the verifier itself stays dependency-free, so this proof check is skipped, not failed |
| `tests/test_vendored_corpus.py` | 20 | module | docs/ is not shipped in the sdist; the vendored corpus lives there |
| `tests/test_vendored_corpus.py` | 20 | marker | docs/ is not shipped in the sdist; the vendored corpus lives there |
| `tests/test_verify_js.py` | 95 | marker | node is not installed here, so the JavaScript verifier cannot be exercised |
| `tests/test_verify_report.py` | 47 | module | fixtures directory absent |
| `tests/test_verify_report.py` | 47 | marker | fixtures directory absent |
| `tests/test_workflows_are_loadable.py` | 22 | test | no workflows in this tree: an sdist does not ship .github/ |

## 怎么读这张表

- `module` 的意思是：条件不满足时，这个文件里一条测试都不会跑。它们最容易变成「整个文件从此没人验」，因为文件仍然存在、import 仍然成功、套件仍然绿。
- 同一句理由在多处出现是正常的（例如每个仓外工具都写同一句 `sdist does not ship ...`）。重复不扣分；**没有理由**才扣。
- 这张表由 AST 数出来，不做运行。因此它数的是「代码里有多少个决定」，不是「这次跑了几个跳过」；后者由 `pytest -rs` 在跑的时候报。

## 与它配套的东西

- `tools/rebuild.py` 的 `WRITERS`：生成件清单，用来判合并冲突该不该由人手工解。
- `docs/CONTROLS.md`：控制页，说明这些门各自防的是什么。

