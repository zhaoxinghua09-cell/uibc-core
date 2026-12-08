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
