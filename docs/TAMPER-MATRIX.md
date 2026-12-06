# Breaking the artefact on purpose

**holds** - every one of 6 mutants was rejected by the same verifier that passed the control.

| | |
|---|---|
| artefact | `uibc_core-0.5.9-py3-none-any.whl` (354855 B, `d3b28b6a1b81faf8…`) |
| mode | package |
| verifier | `/tmp/f10/bin/uibc verify {pkg} --pubkey /tmp/selfseal/seal.key.pub` |
| fail marker | `FAIL` |
| read at | 2026-12-06T12:58:59Z |

| mutant | verifier exit | said the marker | verifier said |
|---|---|---|---|
| `flip_first_byte` | 1 | yes | `      "detail": "1 entries checked; hash mismatch on 'files/uibc_core-` |
| `flip_middle_byte` | 1 | yes | `      "detail": "1 entries checked; hash mismatch on 'files/uibc_core-` |
| `flip_last_byte` | 1 | yes | `      "detail": "1 entries checked; hash mismatch on 'files/uibc_core-` |
| `truncate_one_byte` | 1 | yes | `      "detail": "1 entries checked; hash mismatch on 'files/uibc_core-` |
| `append_one_byte` | 1 | yes | `      "detail": "1 entries checked; hash mismatch on 'files/uibc_core-` |
| `swap_first_two_bytes` | 1 | yes | `      "detail": "1 entries checked; hash mismatch on 'files/uibc_core-` |

## Verdict

- killed: **6** / 6
- survived: **0**
- rejected without the expected words: **0**

## What this establishes, and what it does not

It establishes that the verifier rejects this artefact when any one of six single-point changes is made to it, while the same verifier passes the untouched bytes. Those six are the mutants tested; a different edit elsewhere in the file is not covered by this table.

It does not establish that the verifier is correct, only that it is not constant: a check that rejects everything would fail the control run, and a check that accepts everything would show six survivors.
