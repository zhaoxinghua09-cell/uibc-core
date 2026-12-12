# ATTRIBUTION · ATTESTATION

**Project**: uibc-core 0.5.9  ·  **Licence**: Apache-2.0  ·  **Author**: Steven Zhao (Xinghua Zhao)
**Canonical repository**: https://github.com/UIBC/uibc-core
**Branch / commit**: `feat/verifiable-by-a-stranger-r2` / `76b2c19ea570ad3ed49ee06e9d672b5eb71646a1`
**Generated (UTC)**: 2026-12-12T19:59:07Z

---

## What this file is

This is the **attribution five-piece set** for this repository as published:

| Piece | Where it is |
|---|---|
| 1. Inner anchor (author + repo + version, inside the artifact) | this paragraph, and `manifest.json → anchors.internal` |
| 2. Outer anchor (an identifier outside this repo) | commit `76b2c19ea570ad3ed49ee06e9d672b5eb71646a1` on `feat/verifiable-by-a-stranger-r2`; Zenodo concept DOI `10.5281/zenodo.22456647` covers the LGD doctrine, **not this package** — a DOI for the 0.5.9 deposit is **not yet assigned**, so it must not be cited as this package's DOI |
| 3. Hash | `manifest.json → files[*].sha256` for 4020 tracked files; manifest digest `sha256:3a783db1679ca43649ce93e011fa30a7e0f29051e9675186872eb43dcff28052` |
| 4. Timestamp | `2026-12-12T19:59:07Z` (UTC), recorded both here and in `manifest.json` |
| 5. Licence + notice | Apache-2.0; disclaimer below |

## How to check it yourself, offline

```bash
git clone https://github.com/UIBC/uibc-core
cd uibc-core
python tools/attest.py            # regenerates manifest.json from the tracked files
git diff --stat manifest.json     # digests for unchanged files must match
```

The only fields that may legitimately differ on regeneration are `generated_at` and
`source.branch` / `source.commit` if you are on a different revision. If a **file digest**
differs, the published bytes are not the bytes this attestation describes.

## Disclaimer

This attestation records provenance only. It is not a certification, not a regulatory clearance, not an audit opinion, and not a claim that the software is fit for any particular use. A uibc PASS means: within the observed evidence boundary, no violation was detected. It does not claim the agent was correct, safe, or wise; that the recorded inputs were true or complete; or that any real-world outcome followed.

Not affiliated with, endorsed by, or representing any organisation. Views are the
author's own, in an individual expert capacity.
