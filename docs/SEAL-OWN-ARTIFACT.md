# Sealing our own artefact

**holds** - passes clean, fails on one flipped byte.

| run | exit | reported result |
|---|---|---|
| untouched `uibc_core-0.5.9-py3-none-any.whl` (354855 B) | 0 | PASS |
| same artefact, one byte flipped | 1 | FAIL |

## What caught it

- S4 evidence integrity: 1 entries checked; hash mismatch on 'files/uibc_core-0.5.9-py3-none-any.whl'
- S8 package checkpoint head: state does not match the sealed checkpoint_head (manifest sha256:431b7a3a53c2b..., disk sha256:714781dcfe747...) - state
- S5 evidence root: skipped: evidence missing or S4 failed

## What this establishes, and what it does not

It establishes that the seal covers the bytes of a real wheel, not just a fixture: the same package passes untouched and fails after a single byte changes, with the failing check named.

It does not establish that a stranger can verify it: this ran on our machine with our own key, and the seed stayed local. It also does not establish that the wheel is the one on PyPI - no attestation binds the release to the index yet.
