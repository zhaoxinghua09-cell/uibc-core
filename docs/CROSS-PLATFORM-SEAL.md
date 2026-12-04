# Two machines, one seal

**AGREE** - linux vs windows (3.12.11 vs 3.13.18).

| field | linux | windows | same |
|---|---|---|---|
| `clean.exit` | 0 | 0 | yes |
| `clean.result` | PASS | PASS | yes |
| `clean.root_detail` | computed=ba291461888b59ce4681b338d988c9dc78950... | computed=ba291461888b59ce4681b338d988c9dc78950... | yes |
| `clean.sha` | ff4e975a8e6f33dcd76151763e3eff8c6ef7c76127f10c... | ff4e975a8e6f33dcd76151763e3eff8c6ef7c76127f10c... | yes |
| `tampered.exit` | 1 | 1 | yes |
| `tampered.result` | FAIL | FAIL | yes |
| `tampered.sha` | 99e20e06803c5962b7f64d8180a602ef10601d85a74148... | 99e20e06803c5962b7f64d8180a602ef10601d85a74148... | yes |
| `tampered.failing` | S4, S8, S5 | S4, S8, S5 | yes |

## Reading it

Same evidence digest, same sealed root, same three checks failing on the flipped copy. The seal is not an artefact of one machine's filesystem, locale or Python minor version.

## What this still is

Both machines are ours and both runs are ours. This is reproducibility across two machines, not third-party verification: `independent party runs` stays at zero.
