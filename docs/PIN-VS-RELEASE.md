# The pin and the release page are two different files

Measured 2026-12-08, on the public internet, no credentials.

## The finding

`uibc-conformance-0.5.4` is the only conformance archive anyone can download without an
account. It does not match the file this repository pins under the same version.

| | bytes | sha256 (16) |
|---|---|---|
| `releases/download/uibc-conformance-0.5.4/uibc-conformance-0.5.4.zip` | 359,714 | `285919ffbe2bd073` |
| `anchors/pins/uibc-conformance-0.5.4.sha256` | 359,697 | `f0cb92932f1e1039` |

Same 461 members, same 456 case files, one member different:

```
uibc_core.pyz    rebuilt 166,293   released 166,309
```

So the eight-byte difference is not compression, not a timestamp: the kit's `uibc_core.pyz`
is a different build. Two public files are both called 0.5.4, and the identifier no longer
picks out one set of bytes.

Rebuilding 0.5.4 from the tree the pin was made for reproduces the pin exactly - 359,697
bytes, `f0cb9293…`. The pin is the consistent side. The upload is the odd one out.

## Why it took until now to see it

`anchors/pins/*.sha256` records a digest and a byte count and says "archive built from this
repository". It does not record **which commit**. A stranger holding the pin therefore has
no tree to build, which is why the earlier measurement was `0 of 10`: not "the pins are
wrong", but "the pins do not say what they are a digest of". Without a commit the only thing
pin comparison can tell you is whether the local copy changed - `docs/PIN-REPRO.md` says this
plainly - and it says nothing about what the release page serves.

The published page and the repository were never compared by anything. This tool is that
comparison:

```
python tools/compare_release.py 0.5.4 0.5.9 0.7.0
```

It needs the network, so it stays out of CI. It exits 1 on DIFFERS or on a release with no
pin, and says nothing at all when there is no asset - a 404 is not evidence.

## What this does and does not change

- It does not fix 0.5.4. Re-uploading an asset would change what a stranger downloads,
  which is a publication decision.
- It does not turn the ten pins into reproducible artefacts. It narrows the claim: one pin
  (0.5.4) can be reproduced from a tree, and that tree is findable; nine still cannot,
  because nothing in them names a commit.
- It makes the rule concrete: **a release upload is not called a pinned file until this
  comparison says AGREES.** Today, for the only release anyone can download, it says
  DIFFERS.

## The honest reading of the competitor axis

Measured the same day (`grep` over `.github/workflows/`, six repositories plus this one):

| | workflows triggered by a tag | workflows that build release bytes in CI | mentions of reproducibility |
|---|---|---|---|
| uibc-core | 5 | 4 | 5 |
| agent-action-capsule | 1 | 2 | 6 |
| trivy | 2 | 4 | 0 |
| in-toto | 1 | 0 | 0 |
| cosign | 0 | 1 | 0 |
| rekor | 1 | 2 | 0 |
| slsa-verifier | 1 | 1 | 0 |

We have the most tag-triggered release workflows of the seven, and are tied for the most
CI-built release bytes. The machinery was there the whole time, and the published 0.5.4
still came out different from the pinned 0.5.4. That is worse than "nobody does this": it
means we built the gate and walked around it. The gap is not capability, it is the absence
of a comparison step - which is what this tool adds and what this page records.

## The contradiction was already in the repository

`anchors/pins/uibc-release-uibc-conformance-0.5.4.json` was written 2026-12-03 from the
GitHub API, and it records the published asset at **359,714 bytes, `285919ff…`**. Its own
`why` field says it "does not attest first-publication bytes". The conformance pin beside it
holds **359,697, `f0cb9293…`**.

So the disagreement is not something I discovered by looking at a web page. It sat in one
directory, in two files, one week apart, and nothing compared them. `check_release_pins.py`
counts unpinned releases; it does not compare a release pin to a conformance pin.

`tests/test_pins_do_not_disagree.py` now does, for every version that has both. `0.5.4` is
accepted as a named exception - and only while this page carries both digests. Repair it,
and the test goes red until the exception is removed, because the exception must not outlive
the fact.

## The gate, and where it goes

Two checks are needed and there was one:

| check | question | existed before today |
|---|---|---|
| page versus run | does the upload match what CI just built? | yes, `Refuse to rewrite a published release unless asked` |
| run versus pin | is what CI builds what the repository pins? | **no** |

The second one cannot be "is the page equal to the file" - if CI builds a different
`uibc_core.pyz` than the one pinned, the run agrees with itself and the pin quietly describes
something else. That is exactly what 0.5.4 shows.

`tools/pin_gate.py --version V --archive PATH` runs **before** `gh release upload`, so a
mismatch stops the publish instead of being found later. An unpinned version is refused unless
`--accept-new` is passed, which means the order is now forced:

```
python tools/build_conformance_bundle.py 0.5.10 --from-commit <tag sha>   # writes the pin + BUILT-FROM
git commit anchors/pins/                                                 # the pin exists first
push the tag                                                             # the workflow's gate then passes
```

## Competitor axis, same day, `.github/workflows/` grep

| | workflow files using `sha256sum` | workflows comparing a digest before publish | committed `*.sha256` files |
|---|---|---|---|
| uibc-core | 7 | 1 | **17** |
| agent-action-capsule | 5 | 0 | 0 |
| trivy | 2 | 0 | 0 |
| rekor | 1 | 1 | 0 |
| in-toto | 0 | 0 | 0 |
| cosign | 0 | 0 | 0 |
| slsa-verifier | 0 | 0 | 0 |

We are the only repository of the seven that keeps per-artefact digests in the tree - 17 of
them, against zero everywhere else - and we still published bytes that are not the ones we
pinned. That is not a capability gap and I will not dress it as superiority: the digests were
kept, and one comparison was missing. Today's gate is that comparison, and its first
application is a page that still says DIFFERS.

## The only way a pin may be born

`tools/promote_candidate.py --version V` turns a candidate into a pin, and refuses unless the
claim has just been re-derived on this machine from the commit it names:

```
python tools/promote_candidate.py --version 0.5.10 --dry-run
candidate 0.5.10 re-derived: 591612 bytes, 456 cases, b134bed5...
dry run: uibc-conformance-0.5.10.sha256 and uibc-conformance-0.5.10.BUILT-FROM would be written, naming aa993f469d22
PROMOTE: OK
python tools/promote_candidate.py --version 0.5.9 --dry-run
no candidate for 0.5.9: a pin may only come from a claim that was measured
PROMOTE: REFUSED
```

Three things can no longer happen: a digest typed from memory, a pin copied out of a working
directory, and a candidate that stopped reproducing. Promoting over an existing pin with a
different digest is refused as a *repair*, not silently accepted. The dry run is the whole
statement for now - writing the pin is a release decision, and this tool is not allowed to
make one.
