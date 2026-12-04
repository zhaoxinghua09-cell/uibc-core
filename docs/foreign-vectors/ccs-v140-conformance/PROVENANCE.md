# Provenance — ccs-conformance-vectors, `vectors/v1.4.0-conformance`

- Upstream: `https://github.com/DSHCorrectover/ccs-conformance-vectors`, head `3b6f8032cb8a6736f1e052e629eae22341a945f0`.
- Slice taken: `vectors/v1.4.0-conformance/` in full (66 cases = 6 `valid` + 60 `invalid`), plus the repository's root `LICENSE` (CC0-1.0) as `LICENSE-CC0-1.0`. Total 515 files on disk; their own `manifest.json` pins 513 (this file and the licence are the two extras).
- Their own manifest pins SHA-256 over every file; `tools/ccs_v140_receipts_crossrun.py` re-checks all 513 and fails on any mismatch.
- Nothing was edited. Their `README.md` files are theirs. The corpus is synthetic: `*.example` hosts and published example credentials.
- Reading: `docs/CCS-V140-RECEIPTS.md`. Scale: 6/6 `valid` verified by our three checks; 4/60 `invalid` caught; 56 attributed to named groups we do not implement.
