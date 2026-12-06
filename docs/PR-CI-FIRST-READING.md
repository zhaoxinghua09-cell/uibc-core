# The first time CI ever looked at this branch

For eighteen rounds the honest sentence about this work was: *the branch has never
been through the repository's own CI, so "the tests pass" meant "they pass on my
machine".* That sentence is now out of date, and this page is the reading that
replaced it.

## What changed

A second pull request (`#734`) was opened from a branch created at the same commit,
`feat/verifiable-by-a-stranger-r2`. It came up `mergeable=false / state=dirty` for
the same reason `#636` does — `main` had moved one commit (`e893dad7`, #732) and
that commit regenerated two documents this branch also regenerates. Merging `main`
locally (`56a968d2`) resolved seven conflicts, all generated files, by taking ours
and rebuilding them with the tools that own them. After the push:

| reading | `#636` (head `0039d4ed`) | `#734` (head `56a968d2`) |
|---|---|---|
| `mergeable` | false | **true** |
| `mergeable_state` | dirty | **blocked** |
| `merge_commit_sha` | empty | `dc7e6a705b36d3a69c0425125e9bdb079cc6b8c5` |
| check runs on the head | 0 | **35** |
| GitHub Actions runs with `event=pull_request` | 0 | **11** |

`blocked` is the honest state: the pull request is mergeable as a diff and refused
by failing checks. `dirty` was never that — it meant GitHub could not build a merge
tree at all, and while it could not, it also never dispatched the `pull_request`
workflows. Two readings move together here: after the merge, the merge commit exists
*and* the eleven `pull_request` runs appear.

That is a correlation, not a mechanism. It fits — no merge commit, no merge ref, no
`pull_request` job — and it is the first explanation in eighteen rounds that fits the
old zero without contradicting anything. It is not proven, because the other
candidate (a change in repository Actions settings) was not ruled out. What is
settled is the belief it replaces: *"the `pull_request` event never fires for this
branch"* is false as of `56a968d2`.

## The reading

35 check runs. 27 success, 1 `readiness` skipped by design, 1 still running when this
was written, and six failures:

| check | what it runs | verdict at `56a968d2` |
|---|---|---|
| `lint` | `ruff check .` (E9+F) | **failure**: 8 unused imports |
| `trust-chain (3.10…3.13)` ×4 | `tools/trust_check.py --all` | **failure**: `TRUST FAIL (red: standing)` |
| `trusted-verify` | the base tree's `verify()` over this PR's conformance cases | **failure**: 3 of 58 cases |
| `test (3.10…3.13)`, `test-macos`, `test-with-extras`, `sdist-self-check`, `codeql` | — | still running |

`main` at `e893dad7` is green apart from `readiness`, so none of the six is
pre-existing: all six were introduced by the 312 commits on this branch.

## Failure one: `lint` — mine, and only mine

All eight are `F401` in files added across rounds 13–17:

```
tests/test_canonicalise.py    json       tools/canonicalise.py    hashlib
tests/test_offline_probe.py   json       tools/provenance_binds.py tempfile
tests/test_repro_build.py     json       tools/repro_gate.py       os
tests/test_repro_gate.py      pytest
tests/test_tamper_matrix.py   json
```

Nineteen tools were added over five rounds and `ruff check .` was never run over any
of them. The job exists, is pinned to `ruff==0.17.6`, and has been green on `main`
since before these files existed — which is exactly how a green job stops meaning
anything. Removed in the commit that carries this page.

## Failure two: `trust-chain` — mine, a stale document

`tools/trust_check.py --all` runs eight tools in dependency order. Seven agree; the
eighth is `our_standing.py --check`, which compares the committed standing page
against what the files now compute:

```
CHG /ours/test_functions 3675 -> 3682
```

Seven test functions arrived with `#732`; the standing page was rebuilt before that
merge and not after. Rebuilt; `TRUST OK (all steps agree)`; `trust_negative --all`
still catches its planted failure.

That one is worth naming plainly, because it is the third time in three rounds that a
generated document was rebuilt in the wrong order relative to a merge. The regeneration
order is written down and was still not followed. The fix applied here is the missing
`our_standing --write`; the fix that would prevent the class is a single command that
owns the order, not a longer checklist.

## Failure three: `trusted-verify` — not mine to fix, and that is the finding

This gate exists so a pull request cannot grade itself: it checks out the **base**
tree, installs the base `uibc_core.verify`, and runs it over the pull request's
conformance cases. It fails on 3 of 58:

```
01…03, 07…58 agree
04  base FAIL  manifest INCONCLUSIVE
05  base FAIL  manifest INCONCLUSIVE
06  base FAIL  manifest PASS
```

All three fail on the same two checks, and both are the ones this branch changed:

```
S7  evidence/index.json metadata does not match the sealed evidence_index_digest
    (expected sha256:e193054ce2dbf…, actual sha256:d5bf0178993c5…)
S8  state does not match the sealed checkpoint_head
    (manifest sha256:e27bcfd021c91…, disk sha256:2935c3f497b00…)
```

The base formula disagrees with seals the branch's formula accepts. That is the
definition of the bug this branch set out to fix, seen from the other side.

The oracle cannot tell that apart from the attack it was built to stop — a pull
request that loosens the verifier it is graded by. Both look identical from the base
tree: *the new code accepts what the old code rejected.* Two of the three cases also
declare `min_verifier_version: 0.5.9` while the base is `0.5.8`, so the oracle is
grading cases that declare themselves out of its range; it does not read that field.

**This is not repaired here.** A pull request editing the oracle that grades it is
the one thing the oracle exists to prevent, and doing it inside `#734` would be the
attack wearing the fix's clothes. The finding is recorded, and the shape of a
defensible repair is written down for the owner rather than applied:

- the oracle should read `min_verifier_version` and *refuse to judge* cases above the
  base version, printing them as `not judged here` and counting them;
- that count must be pinned, so it cannot grow silently — a case that dodges the
  oracle by raising its floor should fail on the pin, not pass by default;
- a case with no floor stays graded by the base, exactly as today.

Until that exists, `trusted-verify` is a gate that any verifier-fix pull request
fails, and the correct reading of its red is "this PR changes what the verifier
accepts", not "this PR is wrong".

## What is still not true

- The branch is **not green**: one failure remains after these fixes, and it is the
  one described above.
- Nothing was published, merged or released. `0.5.9` does not exist on PyPI.
- Every receipt, rerun and rebuild behind these numbers was produced by the same
  operator. `independent_party_runs` is still 0.
