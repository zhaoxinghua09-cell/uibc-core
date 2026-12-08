# Can a pin be rebuilt?

A pin says "this file has these bytes". It does not say "this file can be made again". Both
sentences are useful; only the first one is what `anchors/pins/*.sha256` has ever carried.
This page measures the second, for every conformance archive the repository pins.

## The question, precisely

Take the pin. Find the newest commit in this history whose copy of that archive hashes to
the pin — that is the commit which publishes it. Materialise that tree (`git archive`), delete
the archive that came with it, run `tools/build_conformance_bundle.py <version>` there, and
hash what the builder wrote. If it equals the pin, anyone holding that commit can reproduce
the published bytes without trusting this repository. If it does not, the pin names bytes
that its own tree cannot produce.

```
python tools/pin_recompute.py 0.5.9          # one archive, with today's tree for comparison
python tools/pin_recompute.py --all          # every pinned conformance archive
```

## Measured 2026-12-08, Python 3.12.11, Linux

| archive | published | source commit | rebuild there | verdict |
|---|---|---|---|---|
| 0.4.1 | 228,000 | `a9674441` | 589,967 | DIFFERS |
| 0.5.0 | 231,243 | `a9674441` | 589,967 | DIFFERS |
| 0.5.3 | 312,642 | `a9674441` | 589,967 | DIFFERS |
| 0.5.4 | 359,697 | `a9674441` | 589,967 | DIFFERS |
| 0.5.5 | 359,696 | `a9674441` | 589,967 | DIFFERS |
| 0.5.6 | 388,388 | `a9674441` | 589,967 | DIFFERS |
| 0.5.7 | 389,197 | `a9674441` | 589,967 | DIFFERS |
| 0.5.8 | 389,203 | `a9674441` | 589,967 | DIFFERS |
| 0.5.9 | 469,868 | `a9674441` | 589,967 | DIFFERS |
| 0.7.0 | 1,087,869 | `a9674441` | 589,967 | DIFFERS |

**Zero of ten pins rebuild from the commit that publishes them.** HEAD's tree gives
591,612 — so the recipe is stable across trees on this host, and it is the *archives* that
were never made from a tree: each was packed on one machine, from a working directory
that was never committed, then carried forward by later commits.

The difference is content, not compression. Member-by-member on 0.5.9: 462 members on
both sides, every case file identical in CRC and size, and three kit files different —
`uibc_core.pyz` 275,698 bytes published against 401,842 rebuilt, `run.py` 19,672 against
22,303, `manifest.json` 26,198 against 26,237. The published archive carries a verifier from
an older package.

## Why this is not a bug report against the builder

The builder is deterministic: same tree, same bytes, twice, on two different trees
(`b134bed5…` at HEAD and `b134bed5…` from an unpacked `git archive` of HEAD). What it never
had was a rule that the archive must be built *from a commit and by that commit*. So each
release packed what was on the machine, and the pin recorded the outcome.

## What would make a pin recomputable

1. Build the archive inside a materialised commit, not in a working directory.
2. Publish the commit alongside the pin — the pin file's header already says "built from
   this repository"; it should say which commit.
3. Refuse to publish a pin whose rebuild does not match, which is what
   `tools/pin_recompute.py` answers today as a measurement rather than as a gate.

Until (1) and (2) are in place, a reader should treat these pins as "the file did not change
since we recorded it", not as "you can make this file".

## What this page is not

It says nothing about whether the archives are *correct* — `tools/verify_corpus.py` checks
their contents against the tree manifest, and 0.5.5 fails that for 12 of 456 cases because
the corpus moved after it was packed. This page is only about bytes being reproducible.

## The other half: a channel that makes the next pin rebuildable

A measurement that ends in "zero of ten" leaves the next archive with the same hole. So the
builder grew a path that removes the working directory from the question:

```
git archive <commit> | tar -x -C DIR
SOURCE_DATE_EPOCH=0 python tools/build_conformance_bundle.py 0.5.10 --from-commit <commit>
```

`--from-commit <sha>` materialises that commit, builds inside it, adopts the archive, and
writes `anchors/pins/uibc-conformance-<v>.BUILT-FROM` next to the pin: the resolved commit,
the archive digest, and the two commands above. A pin alone still says "these bytes"; a pin
plus a `BUILT-FROM` says "these bytes, from this tree, by this command" — which is the
sentence an outsider can act on.

It refuses two things on purpose: `--from-commit` together with `--replace` (they answer
different questions), and a version that is already pinned with different bytes (a pin is a
publication decision, not a build flag).

**Proved 2026-12-08 on a scratch version, never published.** `9.9.9` was built with
`--from-commit HEAD` on a throwaway branch, pinned to its own digest, and then measured:

```
pin b134bed5604b9617
source commit 99e11c53
rebuild rc=0  cases: 456  size: 591612  sha256: b134bed5604b96…
RECOMPUTED: rebuilding in this commit produces the pin, byte for byte.
```

That is the first archive in this repository's history that a stranger holding one commit
can rebuild to the byte — and it is a scratch branch, deleted afterwards, so nothing was
published by proving the mechanism. The ten real pins are still 0/10; the difference is that
now the next one does not have to be.

## Where this runs

`make pin-recompute` by hand. In CI it is a `workflow_dispatch` job (`pin-recompute`), not a
push trigger: it materialises ten commits and rebuilds an archive in each, about ten minutes,
and it judges published artefacts rather than this tree. It exits non-zero while any pin is
unreproducible — a red run there is the measurement speaking, not a broken build.

## The 0 is claimed debt, not a bug

Ten archives that cannot be rebuilt are a fact about history, and a fact written only here
would invite the next person to "fix" the number by loosening the check. `docs/PIN-DEBT.md`
is where each of the ten is claimed with a written reason, and where the rule that stops the
debt from growing lives: from 0.5.10 on, a pin ships a `BUILT-FROM` or it ships a reason.
`tests/test_pin_debt.py` fails on a pin that has neither, so re-creating the problem fails
in the same commit that creates it.

## The same 0, split three ways

`python tools/pin_recompute.py --debt` (or `make pin-debt`) prints the reading next to its
ownership: pins with a `BUILT-FROM`, pins claimed in `docs/PIN-DEBT.md`, pins unclaimed. Today
that reads **10 pins: 0 carry BUILT-FROM, 10 claimed, 0 unclaimed** — the 0 is unchanged, and
now it also says whose it is.

While writing it, the sweep turned out to have been printing `-` in the rebuild column for
every row, from a line that read `os.path.getsize(...) if False else None`: the size was
measured after the temporary tree had already been deleted, so it was never measured at all.
The column now carries the real 589,967 and the sha `27cb8826…` for all ten.

## A rebuildable record that needed no release decision

Cutting a new version to exercise the from-commit channel is a publication, and a
publication is somebody's decision. `anchors/candidates/` is the way out: one small file per
version that claims *this commit rebuilds to this digest, by this command* and says in its own
`label` that it is not a release. No archive lands in `conformance/`, no pin is written.

```
python tools/build_candidate.py 0.5.10 --from-commit <commit>   # writes the claim
python tools/pin_recompute.py --candidates                      # re-derives it, one build
```

Measured 2026-12-08: `0.5.10` claimed from `aa993f46` -> 591,612 bytes, 456 cases,
`b134bed5…`; `--candidates` reads **1 of 1 candidate(s) rebuild from the commit they name.**
That is the first rebuildable record in this repository, and the first time the answer did not
depend on anyone agreeing to ship something. The ten pins above are still 0/10.
