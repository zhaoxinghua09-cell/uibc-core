# Push guard

One question, answered from GitHub's own records: **was this commit ever tested?**

| field | value |
|---|---|
| commit | `0904eaa` |
| branch | `fix/p0-02-index-digest-scope` |
| pull request | 636 |
| readable at | `2026-12-04T08:48:24Z` UTC |
| mergeable state | `dirty` |
| pull_request runs | 0 |
| other runs (events dynamic, push) | 3 |
| **verdict** | **nothing ran here** |

Why: the base branch had moved and the pull request could not be merged into it, so GitHub had no merge ref and started no pull_request workflow.

## What this buys, and what it does not

`nothing ran here` is exit 3, the same code `trust_check` uses for *could not judge*. It is deliberately not a shade of green: a branch nobody tested is the failure mode this tool was built for.

What this is: whether a workflow ran for this commit and what its checks said; it does not say the code is correct, and it does not say a stranger reproduced anything.

**Would miss:** a workflow that ran before the commit existed, a push event check standing in for a pull_request run, and a second run of the same workflow.
