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
