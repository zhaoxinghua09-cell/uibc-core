# Coverage and name survival of the Chinese pages

Each row is measured, not declared: the gate counts the `##` and `###`
headings on both sides, checks the number the page itself states, and looks
up every name the English page marks as code.
**Coverage measures structure, not meaning.** A summary that keeps every
heading and drops every sentence reads 100% there. That is why the nature
column stays next to the number, and why a page declared `translation` is
held to 80% of its source's headings while a `summary` is not. The name
column is the second, narrower measurement: it is the only one here that
can catch a field renamed in Chinese.

| page | nature | source | sections en | sections zh | coverage | stated | names en | names kept | unreached sections |
|---|---|---|---|---|---|---|---|---|---|
| `docs/zh-guide.md` | summary | `QUICKSTART.md` | 12 | 11 | 92% | 92% | 11 | 2 | 1 |
| `docs/ARCHITECTURE.zh-CN.md` | summary | `ARCHITECTURE.md` | 14 | 5 | 36% | 36% | 22 | 1 | 9 |
| `docs/api-scope.zh-CN.md` | summary | `docs/api-scope.md` | 4 | 4 | 100% | 100% | 3 | 0 | 0 |
| `docs/MIGRATION-VECTORS.zh-CN.md` | summary | `docs/MIGRATION-VECTORS.md` | 5 | 4 | 80% | 80% | 16 | 0 | 1 |
| `docs/SECOND-IMPLEMENTATION.zh-CN.md` | summary | `docs/SECOND-IMPLEMENTATION.md` | 6 | 5 | 83% | 83% | 9 | 2 | 1 |
| `docs/SECURITY.zh-CN.md` | summary | `SECURITY.md` | 6 | 6 | 100% | 100% | 7 | 2 | 0 |
| `docs/CONTRIBUTING.zh-CN.md` | summary | `CONTRIBUTING.md` | 7 | 6 | 86% | 86% | 8 | 1 | 1 |
| `docs/FAQ.zh-CN.md` | summary | `docs/FAQ.md` | 7 | 7 | 100% | 100% | 9 | 8 | 0 |
| `docs/GLOSSARY.zh-CN.md` | translation | `docs/GLOSSARY.md` | 1 | 1 | 100% | 100% | 6 | 6 | 0 |
| `docs/TRANSLATION-POLICY.zh-CN.md` | translation | `docs/TRANSLATION-POLICY.md` | 6 | 6 | 100% | 100% | 7 | 7 | 0 |
| `docs/CONTRIBUTOR-LADDER.zh-CN.md` | translation | `docs/CONTRIBUTOR-LADDER.md` | 2 | 2 | 100% | 100% | 9 | 9 | 0 |
| `docs/ACCESSIBILITY.zh-CN.md` | summary | `docs/ACCESSIBILITY.md` | 6 | 7 | 100% | 100% | 17 | 4 | 0 |
| `docs/ECOSYSTEM.zh-CN.md` | translation | `docs/ECOSYSTEM.md` | 9 | 10 | 100% | 100% | 35 | 35 | 0 |

## Names that did not survive

The second number is the one a heading count cannot see. Every backticked
span in the English page that reads as a name — a field, a command, a path,
an error code, a criterion id — is looked up in the Chinese page. A name
that is not there in the same spelling is listed below, because a reader who
types what they read gets a field that does not exist. A page declared a
`translation` is required to lose none; a `summary` is allowed to, and the
losses are published rather than forgiven.

- `docs/zh-guide.md` (summary): 9 of 11 — `.pub`, `tampered/`, `forged/`, `demo/`, `<demo-package-dir>/forged`, `docs/verdict-and-seal-semantics.md`, `docs/adr/ADR-001-three-valued-verdict.md`, `fixtures/EXPECTED.md`, `SELF-ASSESSED`
- `docs/ARCHITECTURE.zh-CN.md` (summary): 21 of 22 — `runtime/`, `docs/verdict-and-seal-semantics.md`, `evidence_root`, `docs/adr/ADR-001-three-valued-verdict.md`, `canonical.py`, `lifecycle.py`, `gate.py`, `verify.py`, `signing.py`, `ed25519.py`, `key_id`, `certificate.py` …(+9)
- `docs/api-scope.zh-CN.md` (summary): 3 of 3 — `cert-issue`, `cert-verify`, `register/evidence`
- `docs/MIGRATION-VECTORS.zh-CN.md` (summary): 16 of 16 — `VERSIONING.md`, `PASS`, `INCONCLUSIVE`, `conformance/manifest.json`, `F-008`, `MIGRATION-RESULTS.md`, `FAIL`, `--pubkey`, `revocation.json`, `target_root`, `evidence_root`, `GOVERNANCE.md` …(+4)
- `docs/SECOND-IMPLEMENTATION.zh-CN.md` (summary): 7 of 9 — `--expect-head`, `tools/assert_second_impl.py`, `uibc_core/verify.py`, `second-implementation`, `manifest.evidence_count`, `tools/redteam_robustness.py`, `NaN`
- `docs/SECURITY.zh-CN.md` (summary): 5 of 7 — `CHANGELOG.md`, `failure_corpus/`, `tests/`, `independent_verifier/`, `README.md`
- `docs/CONTRIBUTING.zh-CN.md` (summary): 7 of 8 — `CHANGELOG.md`, `requires-python`, `pyproject.toml`, `independent_verifier`, `fixtures/`, `LICENSE`, `tools/check_dco.py`
- `docs/FAQ.zh-CN.md` (summary): 1 of 9 — `docs/CONTRIBUTOR-LADDER.md`
- `docs/ACCESSIBILITY.zh-CN.md` (summary): 13 of 17 — `MULTILINGUAL_SPEC`, `GLOSSARY_UNIFIED`, `TRANSLATION_DRIFT_VISIBLE`, `DOCS_EIGHT_ROLES`, `ZERO_INSTALL_OFFLINE`, `PACKAGE_INSTALL_OFFLINE`, `DOCKER_TESTED`, `EXAMPLE_DATASET`, `ONE_CLICK_REPORT`, `RESOURCE_FLOOR`, `CONTRIBUTOR_LADDER`, `uibc_core/` …(+1)

## What it does not tell you

- A page can score 100% and be complete in meaning, or score low and still answer the reader's question. The number bounds one thing only: how much of the source's **shape** the reader is being handed.
- Nothing here compares a Chinese sentence with an English one. A mistranslated sentence scores exactly like a correct one. A preserved name says the reader will not type the wrong field; it says nothing about whether the sentence around it means what the English means.
- `unreached` is positional: a section that moved is not a section that went missing, so the count is a floor on the omissions, not a list of them.
- A name counts as kept if it appears verbatim, or — for a path that has a Chinese companion — if the page points at that companion instead. A file that was renamed is not a name that drifted.

Pages stating no number: 0. Pages stating a number that does not match the recomputation: 0. Translation pages losing at least one name: 0.
