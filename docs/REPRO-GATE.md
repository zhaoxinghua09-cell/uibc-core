# Repro build gate

Two rounds proved that canonicalised builds land on the same bytes. A proof run by
hand is a claim; this is the check.

`.github/workflows/repro-build.yml` runs on every push to `main`, every pull
request, and on demand. It builds the tree twice from `git archive HEAD`, runs
`tools/canonicalise.py` on both, and fails if the two disagree. Nothing else.

## Why it does not pin a sha256

Every commit that adds a file changes the sdist. A pinned number would be wrong on
the next unrelated commit, would go red for reasons that have nothing to do with
reproducibility, and would train people to ignore the gate. So the default check is
self-contained: **two builds of the same tree, compared**.

`docs/release-sha256.json` records what one **commit** built to, and later rebuilds
that commit to see whether it still gives the same bytes:

```
python3 tools/repro_gate.py --rev <sha> --record                 # pin a commit
python3 tools/repro_gate.py --rev <sha> --expect docs/release-sha256.json
```

The pin names the commit it was taken from (`source: git archive HEAD <sha>`), so it
stays meaningful after the tree moves on. It is a record of a build, not a rule
about the current tree: `--rev` is what makes the difference real.

## The gate has been seen failing

`--self-test` builds once, copies the result, flips one byte in the middle of the
first artefact, and requires the comparison to notice. The first version of this
self-test compared a directory **with itself** and passed on a broken file — the
same shape of mistake as the round-16 filter that called the rewriter inside a
comprehension. Broken file, green check, is the failure mode both rounds were about.

```
$ python3 tools/repro_gate.py --self-test
self-test: one flipped byte made uibc_core-0.5.9-py3-none-any.whl differ, as it should
```

## It ran, on GitHub's runner

Run `47662722154`, 14:45:18Z → 14:45:55Z (37 s), on `ccd5e1b1`:

```
2. actions/checkout           success
3. actions/setup-python       success
4. Toolchain                  success
5. Two builds, one pair of sha256   success
6. The gate can fail               success
```

Both steps ran; neither was skipped. The self-test in CI broke a byte in a wheel
built by the runner and the comparison noticed, which is the only part of that job
that proves the green means anything.

That commit builds to wheel `4d4ffd272e4aa3ec…` and sdist `4dde3f77447b3890…` here;
the wheel hash is the same one this project produced before the workflow existed,
which is expected — the container normalisation is not supposed to depend on which
tree it is handed. The sdist moves on every commit that adds a file, which is why the
pin names its commit.

## Why the trigger is `push: branches: ["**"]`

`refs/pull/636/merge` exists (`4a4feef8`) and has **zero** check runs. So has every
`pull_request` workflow for that branch, across 306 commits. A `pull_request`-only
gate here would have been a file nobody runs.

The cause is not exotic: `#636` is `dirty`. GitHub cannot build a merge commit it
will not merge, so the `pull_request` event is never dispatched, and everything in
this repository that listens only to pull requests has been silent on this branch
the whole time. The `trusted-verify` successes visible near our commits belong to
PR #725 (`d718ee18`, "docs: README said `main` is 0.5.6…") — not to ours.

This also corrects fifteen rounds of readings. They asked
`/commits/<branch sha>/check-runs`, which returns only push-triggered checks, and
concluded "nothing ran here". The measurement was pointed at the wrong sha: for
`pull_request` runs the API reports the **merge commit**, not the branch head.

## What this does not fix

- The toolchain is pinned inside the job (`build 1.6.1`, `setuptools 84.2.1`,
  `wheel 0.46.3`) so the two builds share one environment. A different setuptools
  still moves the bytes; this gate compares a build with itself, across time, in
  one environment — not across environments.
- Cross-machine equality was shown by hand in rounds 15 and 16, on Linux and
  Windows, and is not in CI: a hosted runner cannot be the second machine.
- The gate does not stop anyone from running `twine upload` locally on a
  hand-built dist. It only makes the repository's own claim checkable on every
  push.
