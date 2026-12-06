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
