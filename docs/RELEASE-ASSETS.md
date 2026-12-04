# Release assets

**v0.5.8** - not installable from the release page.

| field | value |
|---|---|
| assets on the release | 9 |
| wheels | 0 |
| sdists | 0 |
| attestations | 0 |
| missing for an install | wheel, sdist |

Shipped, but not installable:

- `ANCHORS.json`
- `CORPUS-DIGESTS.txt`
- `CORPUS-DIGESTS.txt.ots`
- `CORPUS-DIGESTS.txt.sig`
- `anchor_freetsa.tsr`
- `anchor_freetsa_ca.pem`
- `receipt.json`
- `uibc-conformance-0.5.8.zip`
- `uibc-lab-bundle-0.5.8.json`

## What this is, and is not

whether the release page alone carries something pip can install; it says nothing about whether that install works, which needs a second machine and a stranger.

**Would miss:** a wheel that imports but misbehaves, a release page whose assets are stale relative to PyPI, and provenance that lives on PyPI rather than on the release.

An attestation count of 0 does not mean the release is unattested: PEP 740 attestations are published to PyPI, not to the release page. It means the release page carries none.
