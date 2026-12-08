# The chain on every interpreter this host has

A green chain on one Python is a statement about one Python. This runs `tools/trust_check.py --all` under each version below.

| step | Python 3.10 | Python 3.11 | Python 3.12 | Python 3.13 |
|---|---|---|---|---|
| bundle | ok | ok | ok | ok |
| arrivals | ok | ok | ok | ok |
| third_clock | ok | ok | ok | ok |
| slot | ok | ok | ok | ok |
| loop | ok | ok | ok | ok |
| formula | ok | ok | ok | ok |
| channels | ok | ok | ok | ok |
| standing | ok | ok | ok | ok |

Verdict: **green on 4 of 4 versions here**.

the chain run on each interpreter found on this host, one column per version; a missing interpreter is printed as not run, never as green.

In CI (`.github/workflows/ci.yml`, job `trust-chain`) the same command runs on 3.10, 3.11, 3.12 and 3.13, and GitHub reports it green on 3.10, 3.11, 3.12, 3.13 for commit `4b8b536` (docs/ci-observed.json, derived by tools/ci_observed.py from GitHub check-runs for the pushed commit). That is one reading of one commit, not a platform claim.

this is not four platforms. It is one host, four interpreters. No stranger has run it, and independent_party_runs stays 0.
