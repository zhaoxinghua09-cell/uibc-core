# Structural coverage of the Chinese pages

Each row is measured, not declared: the gate counts the `##` and `###`
headings on both sides and checks the number the page itself states.
**What this measures is structure, not meaning.** A summary that keeps every
heading and drops every sentence reads 100% here. That is why the nature
column stays next to the number, and why a page declared `translation` is
held to 80% of its source's headings while a `summary` is not.

| page | nature | source | sections en | sections zh | coverage | stated | unreached sections |
|---|---|---|---|---|---|---|---|
| `docs/zh-guide.md` | summary | `QUICKSTART.md` | 12 | 11 | 92% | 92% | 1 |
| `docs/ARCHITECTURE.zh-CN.md` | summary | `ARCHITECTURE.md` | 14 | 5 | 36% | 36% | 9 |
| `docs/api-scope.zh-CN.md` | summary | `docs/api-scope.md` | 4 | 4 | 100% | 100% | 0 |
| `docs/MIGRATION-VECTORS.zh-CN.md` | summary | `docs/MIGRATION-VECTORS.md` | 5 | 4 | 80% | 80% | 1 |
| `docs/SECOND-IMPLEMENTATION.zh-CN.md` | summary | `docs/SECOND-IMPLEMENTATION.md` | 6 | 5 | 83% | 83% | 1 |
| `docs/SECURITY.zh-CN.md` | summary | `SECURITY.md` | 6 | 6 | 100% | 100% | 0 |
| `docs/CONTRIBUTING.zh-CN.md` | summary | `CONTRIBUTING.md` | 7 | 6 | 86% | 86% | 1 |
| `docs/FAQ.zh-CN.md` | summary | `docs/FAQ.md` | 7 | 7 | 100% | 100% | 0 |
| `docs/GLOSSARY.zh-CN.md` | translation | `docs/GLOSSARY.md` | 1 | 1 | 100% | 100% | 0 |
| `docs/TRANSLATION-POLICY.zh-CN.md` | translation | `docs/TRANSLATION-POLICY.md` | 6 | 6 | 100% | 100% | 0 |
| `docs/CONTRIBUTOR-LADDER.zh-CN.md` | translation | `docs/CONTRIBUTOR-LADDER.md` | 2 | 2 | 100% | 100% | 0 |
| `docs/ACCESSIBILITY.zh-CN.md` | summary | `docs/ACCESSIBILITY.md` | 6 | 7 | 100% | 100% | 0 |
| `docs/ECOSYSTEM.zh-CN.md` | translation | `docs/ECOSYSTEM.md` | 8 | 9 | 100% | 100% | 0 |

## What it does not tell you

- A page can score 100% and be complete in meaning, or score low and still answer the reader's question. The number bounds one thing only: how much of the source's **shape** the reader is being handed.
- Nothing here compares a Chinese sentence with an English one. A mistranslated sentence scores exactly like a correct one.
- `unreached` is positional: a section that moved is not a section that went missing, so the count is a floor on the omissions, not a list of them.

Pages stating no number: 0. Pages stating a number that does not match the recomputation: 0.
