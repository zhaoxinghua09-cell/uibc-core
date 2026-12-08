# How fast `main` moves, per repository

A branch that merges `main` is stale as soon as main takes another commit. That rate decides
whether "merge, then run nine minutes of tests, then push" can ever land on a mergeable
pull request — so it is measured here rather than felt.

## How this was taken

Thirty commits of each repository's **default branch**, read from the **API** on 2026-12-08
(`GET /repos/{owner}/{repo}/commits?per_page=30`), counting commits whose `parents` list has
two or more entries as merges, and dividing 30 by the wall-clock span between the oldest and
newest of those thirty. Not `git log` on a clone: the earlier attempt used depth-1 copies and
reported one commit for every repository, which measured the clone.

| repository | 30 commits span | merges among them | commits per day |
|---|---|---|---|
| UIBC/uibc-core (this one) | 32.9 h | 0 | **21.9** |
| action-state-group/agent-action-capsule | 121.9 h | 0 | 5.9 |
| sigstore/cosign | 406.7 h | 0 | 1.8 |
| aquasecurity/trivy | 406.3 h | 0 | 1.8 |
| sigstore/rekor | 435.4 h | 0 | 1.7 |
| in-toto/in-toto | 5279.3 h | 15 | 0.1 |
| slsa-framework/slsa-verifier | 17264.2 h | 0 | 0.0 |

One commit every 66 minutes here, against one every 4 hours in the next repository on the list.

## What it costs, measured

On 2026-12-08 a round merged main at `24300a09`, and by the time the suite finished (about
nine minutes) main had already moved twice (`16e7cd1e`, `f1ab9d07`). The pull request was
`dirty` again, and GitHub created no `pull_request` run at all — the reason `.github/workflows/ci.yml`
already carries in its own header. Four pushes that day produced three green `push` legs and
**zero** `pull_request` legs.

That is not a defect in the branch. It is the cadence: a check that takes nine minutes cannot
outrun a main that moves every sixty-six.

## What this number is not

It is a sample of thirty commits on one day, from the API's squash-visible history. `merges`
counts commits with two or more parents, so a repository that squashes everything reads 0
even when it merges constantly — this repository does exactly that. `slsa-verifier`'s 0.0 is
a rounding of one commit in seven hundred days, not an idle project. **No row here is a
ranking of quality, and none of it says anything about how many of those commits were
reviewed.**

## The two answers this leaves

1. Merge and accept that the pull request goes `dirty` again within the hour; the readings
   that matter are the `push` legs, and the `pull_request` leg is a bonus that arrives only
   when a merge lands inside the window.
2. Land the branch — which needs a decision from the person who owns the repository, not a
   faster test suite.
