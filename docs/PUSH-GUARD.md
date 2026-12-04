# Push guard

One question, answered from GitHub's own records: **was this commit ever tested?**

| field | value |
|---|---|
| commit | `7472d70` |
| branch | `fix/p0-02-index-digest-scope` |
| pull request | 636 |
| mergeable state | `dirty` |
| pull_request runs | 11 |
| other runs (events dynamic, push) | 3 |
| **verdict** | **tested and green, but the base has moved (that green does not describe today's merge)** |

Why: the pull_request workflows that ran here were green, but the base branch has moved since and this head no longer merges into it cleanly; the tree that would ship has not been tested.

Red on purpose (below the 0.5.9 floor): `trusted-verify`, `Trusted verify (base-owned oracle)`.

## What this buys, and what it does not

`nothing ran here` is exit 3, the same code `trust_check` uses for *could not judge*. It is deliberately not a shade of green: a branch nobody tested is the failure mode this tool was built for.

What this is: whether a workflow ran for this commit and what its checks said; it does not say the code is correct, and it does not say a stranger reproduced anything.

**Would miss:** a workflow that ran before the commit existed, a push event check standing in for a pull_request run, and a second run of the same workflow.
