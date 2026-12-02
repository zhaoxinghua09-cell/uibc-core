# Provenance: ccs `detached-sig-v1`

Upstream: `https://github.com/DSHCorrectover/ccs-conformance-vectors`, commit
`3b6f8032cb8a6736f1e052e629eae22341a945f0`, directory `vectors/detached-sig-v1/`.

Vendored on 2026-12-03 with `cp` from a clean checkout; the eight files next to
this note (`detached-*.json`, `detached-*.json.sig`, `manifest.json`) are their
bytes unmodified. Their own `manifest.json` pins seven of them with sha256 and
byte counts; `tools/ccs_detached_sig_crossrun.py` re-checks that before it
judges anything, so "we read what they published" is a hash claim.

Their `manifest.json` cannot pin itself - a file cannot contain its own hash -
so it is listed separately in the tool as `self_unpinned` and is not counted as
a failure. This note (`PROVENANCE.md`) is ours, is not pinned by them, and is
not part of the corpus.

Licence: repository root is CC0-1.0; `checkers/` is MIT. This slice lives under
the root licence. Nothing here was edited: the tampered cases are their
tampered cases, which is the entire point of the slice.

Run it:

```
python tools/ccs_detached_sig_crossrun.py --out docs/ccs-detached-sig-crossrun.json
```

Expected: `cases 4/4 | manifest 7/7 | cross-case ok`, exit 0.
