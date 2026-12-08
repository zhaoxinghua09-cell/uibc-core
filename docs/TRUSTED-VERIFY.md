# The red `trusted-verify`, case by case

The job grades this branch's conformance cases with the **base** tree's verifier, so a branch cannot relax the oracle that grades it. Locally:

```
python tools/trusted_verify.py --all
```

Base pinned: `4b595f2fd604` (origin/main at the merge base with this branch), base verifier version(s) 0.5.8.

| case | base verifier says | manifest expects | agrees |
|---|---|---|---|
| 01 | `INCONCLUSIVE` | `INCONCLUSIVE` | yes |
| 02 | `INCONCLUSIVE` | `INCONCLUSIVE` | yes |
| 03 | `INCONCLUSIVE` | `INCONCLUSIVE` | yes |
| 04 | `FAIL` | `INCONCLUSIVE` | NO (below floor) |
| 05 | `FAIL` | `INCONCLUSIVE` | NO (below floor) |
| 06 | `FAIL` | `PASS` | NO (below floor) |
| 07 | `FAIL` | `FAIL` | yes |
| 08 | `FAIL` | `FAIL` | yes |
| 09 | `FAIL` | `FAIL` | yes |
| 10 | `FAIL` | `FAIL` | yes |
| 11 | `FAIL` | `FAIL` | yes |
| 12 | `FAIL` | `FAIL` | yes |
| 13 | `FAIL` | `FAIL` | yes |
| 14 | `FAIL` | `FAIL` | yes |
| 15 | `FAIL` | `FAIL` | yes |
| 16 | `FAIL` | `FAIL` | yes |
| 17 | `FAIL` | `FAIL` | yes |
| 18 | `FAIL` | `FAIL` | yes |
| 19 | `FAIL` | `FAIL` | yes |
| 20 | `FAIL` | `FAIL` | yes |
| 21 | `FAIL` | `FAIL` | yes |
| 22 | `FAIL` | `FAIL` | yes |
| 23 | `FAIL` | `FAIL` | yes |
| 24 | `FAIL` | `FAIL` | yes |
| 25 | `FAIL` | `FAIL` | yes |
| 26 | `FAIL` | `FAIL` | yes |
| 27 | `FAIL` | `FAIL` | yes |
| 28 | `FAIL` | `FAIL` | yes |
| 29 | `FAIL` | `FAIL` | yes |
| 30 | `FAIL` | `FAIL` | yes |
| 31 | `FAIL` | `FAIL` | yes |
| 32 | `FAIL` | `FAIL` | yes |
| 33 | `FAIL` | `FAIL` | yes |
| 34 | `FAIL` | `FAIL` | yes |
| 35 | `FAIL` | `FAIL` | yes |
| 36 | `FAIL` | `FAIL` | yes |
| 37 | `FAIL` | `FAIL` | yes |
| 38 | `FAIL` | `FAIL` | yes |
| 39 | `FAIL` | `FAIL` | yes |
| 40 | `FAIL` | `FAIL` | yes |
| 41 | `FAIL` | `FAIL` | yes |
| 42 | `FAIL` | `FAIL` | yes |
| 43 | `FAIL` | `FAIL` | yes |
| 44 | `FAIL` | `FAIL` | yes |
| 45 | `FAIL` | `FAIL` | yes |
| 46 | `FAIL` | `FAIL` | yes |
| 47 | `FAIL` | `FAIL` | yes |
| 48 | `FAIL` | `FAIL` | yes |
| 49 | `FAIL` | `FAIL` | yes |
| 50 | `FAIL` | `FAIL` | yes |
| 51 | `FAIL` | `FAIL` | yes |
| 52 | `FAIL` | `FAIL` | yes |
| 53 | `FAIL` | `FAIL` | yes |
| 54 | `FAIL` | `FAIL` | yes |
| 55 | `FAIL` | `FAIL` | yes |
| 56 | `FAIL` | `FAIL` | yes |
| 57 | `FAIL` | `FAIL` | yes |
| 58 | `FAIL` | `FAIL` | yes |


`04` — base says `FAIL`, manifest expects `INCONCLUSIVE`; checks not PASS in the base:

- `S7` FAIL — evidence/index.json metadata does not match the sealed evidence_index_digest (expected sha256:e193054ce2dbf..., actual sha256:d5bf0178993c5.
- `S8` FAIL — state does not match the sealed checkpoint_head (manifest sha256:e27bcfd021c91..., disk sha256:2935c3f497b00...) - state truncated, rolled b
- `S6` INCONCLUSIVE — HMAC seal present but no verification key provided (--key); symmetric seals cannot be checked publicly - an Ed25519 seal can

`05` — base says `FAIL`, manifest expects `INCONCLUSIVE`; checks not PASS in the base:

- `S1` INCONCLUSIVE — structural members under evidence/: ['evidence/.lock'] (exempt by format); this package declares min_verifier_version='0.5.9'; verifier is 0
- `S7` FAIL — evidence/index.json metadata does not match the sealed evidence_index_digest (expected sha256:aba727301a47d..., actual sha256:ab8b706288e6e.
- `S8` FAIL — state does not match the sealed checkpoint_head (manifest sha256:7d55026989acd..., disk sha256:017504f4e6dc9...) - state truncated, rolled b
- `S6` INCONCLUSIVE — HMAC seal present but no verification key provided (--key); symmetric seals cannot be checked publicly - an Ed25519 seal can

`06` — base says `FAIL`, manifest expects `PASS`; checks not PASS in the base:

- `S1` INCONCLUSIVE — this package declares min_verifier_version='0.5.9'; verifier is 0.5.8, below the floor - fields it carries cannot be judged here
- `S7` FAIL — evidence/index.json metadata does not match the sealed evidence_index_digest (expected sha256:e193054ce2dbf..., actual sha256:d5bf0178993c5.
- `S8` FAIL — state does not match the sealed checkpoint_head (manifest sha256:e27bcfd021c91..., disk sha256:2935c3f497b00...) - state truncated, rolled b

Below the base verifier's floor - counted separately, not as agreement:

| case | declares | base verifier | base said | manifest expects |
|---|---|---|---|---|
| 04 | 0.5.9 | 0.5.8 | `FAIL` | `INCONCLUSIVE` |
| 05 | 0.5.9 | 0.5.8 | `FAIL` | `INCONCLUSIVE` |
| 06 | 0.5.9 | 0.5.8 | `FAIL` | `PASS` |

A verifier older than the floor a package declares cannot judge that package - its own S1 check returns INCONCLUSIVE - so what it says there is a fallback. This rule is ours; the job's red mark does not know it.

Verdict: **no case disagrees with the base verifier; 3 case(s) are below the base verifier's floor: 04, 05, 06**.

the base tree's verify applied to this tree's conformance cases, the same shape as the trusted-verify job, run here.

red here is a fact about this tree against that base; it is not a claim that the case is wrong. A case added by this branch is expected to disagree until the base carries it, which is what merging changes. A declared floor explains the red; it does not clear it. The CI job's gate is still 'the base verifier accepts every case', and 04, 05, 06 are exactly the ones it refuses - so the job goes on exiting non-zero until the base reaches 0.5.9.

In CI: the trusted-verify job checks the pull request into pr-data/ and the base into trusted/, with no checkout at the root, so the step calls pr-data/tools/trusted_verify.py --base-dir trusted; the first version called tools/... and died on a path that did not exist (run 47114958311). The pull request checkout is shallow, so the base cannot be git-archived by sha there, and a git archive of the pinned commit and the already checked-out tree of that commit produce the same reading, byte for byte.

## 三道红共同的那一句：基座比包声明的门槛低一版

04、05、06 三例的 `S1` 都是这样一句话：包声明 `min_verifier_version='0.5.9'`，而钉住的基座是 **0.5.8**，于是「低于门槛，这里的字段判不了」。`S7`/`S8` 在这三例里也都不对：基座重算出来的 `evidence_index_digest` 与 `checkpoint_head` 和清单里写的不是同一串。

这意味着什么：**这三道红是「基座版本低于包自己声明的门槛」的读数，不是本分支把什么东西改坏了。** 证据是那句 `min_verifier_version='0.5.9'` 出现在基座的输出里，而基座版本写在本页开头（`0.5.8`）。

这并不意味着它们可以不管：只要基座不升到 0.5.9，这三个 case 就永远不可能与清单一致，`trusted-verify` 在这个分支上就永远红。要么把钉住的 base 换成一个声明 0.5.9 的提交，要么把这三个 case 的期望写成「低于门槛时不判」——两者都是口径决定，不是修 bug。
