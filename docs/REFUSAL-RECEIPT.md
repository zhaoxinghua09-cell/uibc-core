# Refusal receipt

**holds** - one refusal, five facts, each recomputable from bytes.

| fact | value |
|---|---|
| check | `S4` |
| file | `files/uibc_core-0.5.9-py3-none-any.whl` |
| expected sha256 | `d3b28b6a1b81faf806f179bf5817eacb6d6d061c5455f0e29673969b83cfb05c` |
| actual sha256 | `addc28fd7a99bd8f6937c19400ed0b7c42b138bf6ba9c19af489784c99fe69f2` |
| first differing byte | 177427 of 354855 |
| differing bytes | 1 |
| the CLI said | `1 entries checked; hash mismatch on 'files/uibc_core-0.5.9-py3-none-any.whl'` |

## What a stranger can do with this

Hash the published artefact, hash the file they were given, note the first byte that differs, and compare all four numbers with this table. No CLI, no package, no network.
