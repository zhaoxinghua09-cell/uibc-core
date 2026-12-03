# One command, the whole chain

Each rule lives in its own tool, and each can be green alone while the chain is wrong. This runs them in order and prints one verdict. Run it yourself:

```
python tools/trust_check.py --all
```

| step | what it guards | verdict |
|---|---|---|
| bundle | the shipped zip still unpacks and its own verify.py still answers both cases | **ok** |
| arrivals | every receipt on disk has an arrival, and every arrival has a receipt | **ok** |
| third_clock | arrivals recorded through a pull request sit inside its window | **ok** |
| slot | shape, challenge, times and window rule, all in one place | **ok** |
| loop | the bundle's own output fed to the slot, as a subprocess | **ok** |
| formula | counted = accepted ∧ bracketed ∧ not ours, recomputed from the files | **ok** |
| channels | pull-request runs and mail runs are two numbers, never summed | **ok** |
| standing | the standing page prints a count the formula supports | **ok** |

Verdict: **all steps agree** (Python 3.12).

the chain run in dependency order on one machine: bundle, arrivals, the provider window, the slot, the loop, the formula, the two channels, the standing page.

green here means the steps agree with each other on this interpreter; it does not mean a stranger ran anything, and independent_party_runs stays 0.
