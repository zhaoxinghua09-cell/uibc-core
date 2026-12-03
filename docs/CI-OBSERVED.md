# What GitHub itself said about this commit

Commit `4cc113a` (`4cc113ab0fb4`), from `GET /repos/zhaoxinghua09-cell/uibc-core/commits/<sha>/check-runs?per_page=100&filter=all`.

How the dump got here: checked to disk on the host that holds the token and committed as docs/ci-check-runs-4cc113a.json; the file holds names, conclusions, statuses and job ids, no token and no times.

To refresh it: pwsh tools/ci_fetch.ps1 -Sha <sha> on the host that holds the token, then python3 tools/ci_observed.py --write --at <sha>; the --at guard refuses a dump about any other commit.

| conclusion | runs |
|---|---|
| `failure` | 1 |
| `pending` | 1 |
| `skipped` | 1 |
| `success` | 32 |

| chain version | conclusion | job |
|---|---|---|
| 3.10 | `success` | 144323277891 |
| 3.11 | `success` | 144323277922 |
| 3.12 | `success` | 144323277633 |
| 3.13 | `success` | 144323278016 |

Verdict: **green on 4 of 4 versions**.

Red outside the chain: `trusted-verify`.

GitHub's own check-runs for this commit, counted; the chain versions are the job names, nothing is inferred from a passing sibling.

this is one commit on GitHub's runners, not four platforms, and not a stranger reproducing it; independent_party_runs stays 0.
