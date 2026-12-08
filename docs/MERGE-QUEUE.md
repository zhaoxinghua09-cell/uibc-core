# Merge queue: why the receipt has to stop being a race

Every pull request in this repository rewrites the same file:
`docs/outsider-rerun-receipt.json`. That file also has to describe the tree it
sits in, so any tree change expires it.

Those two rules are fine on their own and incompatible in parallel. On
2026-12-08, between 13:20 and 14:00 UTC, `main` moved three times while a single
pull request waited for its required checks:

| time | `main` | who moved it |
|---|---|---|
| start | `6125ff69` | #788 |
| +14 min | `f0059c1` | #793 |
| +22 min | `f8328cb` | #794, which resealed the receipt |
| +38 min | `a2750f88` | the pull request itself, after a second reseal |

Three cuts of the same pull request were pushed. Two died on
`Pull Request has merge conflicts` — not on their own files, but on the receipt
that the *other* merge had just rewritten. Six minutes of CI against a main that
moves every twenty is a race the tooling should not be asking people to win.

A merge queue removes the window instead of shortening it: the queue assembles a
`merge_group` commit, runs the required checks against it, and lands it atomically.
The receipt is still sealed before merge, but the base it is measured against
stops moving underneath it.

## What this changes

`.github/workflows/ci.yml` and `.github/workflows/docker-verify.yml` now also
listen for `merge_group`, so the four required checks (`test (3.13)`,
`second-implementation`, `container-check`, `sdist-self-check`) report on the
queue's commit and not only on the request's head.

## What this does not change

Nothing about the evidence. The receipt still has to match the tree byte for byte;
`--check` is not weakened, no ancestor is accepted in place of the commit itself.
If the queue lands a tree the receipt does not describe, the same four checks go
red on `main`, exactly as they do today.

Turning the queue on is a repository setting, not a file: it is done once in the
repository settings by someone with admin rights. Until that happens these two
workflow changes are inert and cost nothing.

## What is still manual

The queue serialises merges; it does not reseal receipts. When the second merge
of a batch lands, its tree still differs from the first one's, so a
`receipt: reseal …` commit is still owed — the way #789 and #794 paid it. The
queue only means that this follow-up commit is the *only* reseal needed, instead
of a reseal per attempt.
