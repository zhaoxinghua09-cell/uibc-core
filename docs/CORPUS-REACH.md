# The seven corpora, and what happened when they were mounted

The skip ledger names seven environment variables whose corpora are **not** in this
repository (`docs/SKIP-LEDGER.md`, section "环境变量那一档"). Until 2026-12-08 the
honest sentence about them was "34 tests that we do not run, in any environment". This
page records the one day somebody mounted them.

## Where the corpora are

| variable | directory in `probityai/agent-evidence-vectors` | tests |
|---|---|---|
| `UIBC_AGENT_CARD_RECEIPT_CORPUS` | `corpora/vectors-agent-card-receipt` | 4 |
| `UIBC_AUTHORITY_AT_DISPATCH_CORPUS` | `corpora/vectors-authority-at-dispatch` | 8 |
| `UIBC_DELEGATION_CHAIN_CORPUS` | `corpora/vectors-delegation-chain` | 5 |
| `UIBC_DELEGATOR_RIGHT_CORPUS` | `corpora/vectors-delegator-right` | 5 |
| `UIBC_KEY_REVOCATION_CORPUS` | `corpora/vectors-key-revocation-list` | 2 |
| `UIBC_REFUSAL_REASON_CORPUS` | `corpora/vectors-refusal-reason-priority` | 5 |
| `UIBC_REVOCATION_DELTA_CORPUS` | `vectors/shared/revocation.json` in **`probity-records`** | 5 |

Corpus commit mounted: `3d0128616ef4608e3089ed6771b1721899476c00`
(2026-12-06, `chore(release): cut v0.41.0 (#852)`).

## What ran

```
C=/tmp/corpus/corpora
UIBC_AGENT_CARD_RECEIPT_CORPUS=$C/vectors-agent-card-receipt \
UIBC_AUTHORITY_AT_DISPATCH_CORPUS=$C/vectors-authority-at-dispatch \
UIBC_DELEGATION_CHAIN_CORPUS=$C/vectors-delegation-chain \
UIBC_DELEGATOR_RIGHT_CORPUS=$C/vectors-delegator-right \
UIBC_KEY_REVOCATION_CORPUS=$C/vectors-key-revocation-list \
UIBC_REFUSAL_REASON_CORPUS=$C/vectors-refusal-reason-priority \
python3 -m pytest tests/test_agent_card_receipt_corpus.py \
  tests/test_authority_at_dispatch_corpus.py tests/test_delegation_chain_corpus.py \
  tests/test_delegator_right_corpus.py tests/test_key_revocation_list_corpus.py \
  tests/test_refusal_reason_corpus.py -q
```

**29 passed in 4.82 s.** Six of the seven corpora agree with our readers, member by
member, against the answer keys as committed on 2026-12-06.

## What did not run, and why

The seventh (`UIBC_REVOCATION_DELTA_CORPUS`, 5 tests) needs
`probity-records/vectors/shared/revocation.json`. That repository does not answer
an anonymous clone:

```
$ git ls-remote https://github.com/probityai/probity-records
fatal: could not read Username for 'https://github.com': No such device or address
```

So 5 of the 34 stay unrun, not because we declined to look but because we do not
have access to that package today. **29 / 34 is the reading from this day; 5 / 34
have never been executed here.**

## What this page proves, and what it does not

Proves: on the corpus commit above, our six readers answer the same verdict as the
peer's answer keys — 29 assertions, no failures. The corpora were mounted from a
clone outside this tree; nothing was copied into it, so the answer keys are still
theirs.

Does not prove: that these run in CI (they do not — CI mounts nothing), that the
seventh agrees (it has not been run), or that an independent party has repeated
this. The run was ours; `independent_party_runs` remains 0.

Repeating it is now one command:

```
make corpus-run                          # clones into a temp dir, runs, reports
python tools/mount_corpora.py --dir /x    # use a clone already on disk
python tools/mount_corpora.py --plan      # print the mapping, touch nothing
```

`tools/mount_corpora.py` prints one line per corpus: `ok` with the number that passed,
`FAIL` with the number that failed, or `----` for the one it cannot reach. Its mapping
is held equal to the ledger's seven variable names by `tests/test_mount_corpora.py`. `tests/test_corpus_reach.py` keeps this
page from drifting: every variable above must still be named here, and the totals
must still add up to 34.
