# What GitHub itself said about this commit

Commit `c03643f` (`c03643f5e3f7`), from `GET /repos/zhaoxinghua09-cell/uibc-core/commits/<sha>/check-runs?per_page=100&filter=all`.

How the dump got here: checked to disk on the host that holds the token and committed as docs/ci-check-runs.json; the file holds names, conclusions, statuses and job ids, no token and no times.

To refresh it: pwsh tools/ci_fetch.ps1 -Sha <sha> on the host that holds the token, then python3 tools/ci_observed.py --write --at <sha>; the --at guard refuses a dump about any other commit.

| conclusion | runs |
|---|---|
| `cancelled` | 1 |
| `failure` | 1 |
| `skipped` | 1 |
| `success` | 32 |

| chain version | conclusion | job |
|---|---|---|
| 3.10 | `success` | 144357111874 |
| 3.11 | `success` | 144357112147 |
| 3.12 | `success` | 144357111557 |
| 3.13 | `success` | 144357112279 |

Verdict: **green on 4 of 4 versions**.

Cancelled, will never conclude: `test-macos`.

Red outside the chain: `trusted-verify`.

GitHub's own check-runs for this commit, counted; the chain versions are the job names, nothing is inferred from a passing sibling.

this is one commit on GitHub's runners, not four platforms, and not a stranger reproducing it; independent_party_runs stays 0.
