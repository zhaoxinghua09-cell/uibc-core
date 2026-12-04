# Provenance — ccs-conformance-vectors, `vectors/mustfail-v1`

- Upstream: `https://github.com/DSHCorrectover/ccs-conformance-vectors`, head `3b6f8032cb8a6736f1e052e629eae22341a945f0`.
- Slice taken: `vectors/mustfail-v1/` only (15 vectors: 14 MUST-FAIL, 1 MUST-PASS control), plus the repository's root `LICENSE` (CC0-1.0) as `LICENSE-CC0-1.0`.
- Every file is pinned by their own `manifest.json` (SHA-256 over 32 files). `tools/ccs_mustfail_coverage.py` re-checks all 32 on every run and fails on a mismatch; this file and the copied licence are the only two files not in their pin set.
- Their `README.md` is theirs and is left unmodified. Nothing in this tree was edited to make our reading come out differently.
- The vectors are synthetic: their own `synthetic_notice` says hosts are RFC 2606 reserved names and credential-shaped strings are published documentation examples.
