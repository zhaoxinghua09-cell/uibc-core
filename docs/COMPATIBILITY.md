# Compatibility requirements

What has to be true for a second implementation to be accepted as compatible, and
what we promise a reader who arrives with data produced elsewhere.

This page exists because execution order 22 section 3 asks every core component to
declare its compatibility requirements before it can claim substitutability. It is
read by `tools/portability_gate.py`, which fails if the file is missing.

## 1. Two directions, two different bars

| Direction | Requirement | Where it is tested |
|---|---|---|
| Reading our artifacts | a verifier must accept an artifact we produce, or refuse it with a named reason | `conformance/`, `tests/fixtures/` |
| Writing artifacts we accept | our verifier must accept an artifact produced by someone else, or say which field it could not read | `tests/test_interop_*.py`, `interop/` |

Refusing is allowed. Refusing **silently** is not: every refusal carries a machine
readable code from `docs/EXIT-CODES.md` and a three-valued verdict (`PASS` / `FAIL` /
`UNKNOWN`). A second implementation that returns `UNKNOWN` where we return `PASS` is
not compatible; one that returns `UNKNOWN` with a reason we can read is.

## 2. Wire format

- JSON, serialized per RFC 8785 (JCS). Hashes and Ed25519 seals re-derive with any
  standard JCS tool, not only ours — see `uibc_core/canonical.py`.
- Text artifacts are UTF-8. Line endings are **not** part of the format; a digest
  over bytes therefore folds CRLF to LF before hashing whenever the artifact is
  declared text (`tools/outsider_rerun.py`, `folded_manifest`).
- Numbers follow ECMAScript `Number::toString`. Integers stay integers. A
  fractional number written as `1.0` and `1` are the same value and different bytes;
  the canonical form is whichever RFC 8785 produces.

## 3. Version negotiation

Every artifact names the rule version it was produced under, and the verifier
version that judged it. A verifier reading a newer rule version must return
`UNKNOWN`, never `PASS`:

```
rule_version: read from the artifact, compared with the verifier's own
  artifact <= verifier  -> judge normally
  artifact >  verifier  -> UNKNOWN, reason "rule version ahead of this verifier"
```

The list of published rule versions is `governance/protocol-versions.json`. The
release tags are `governance/releases.json`; a tag is not proof of contents, which is
why `tools/check_release_readiness.py` runs first on every `v*` tag.

## 4. What a second implementation must run

1. `conformance/` — the decision corpus. A verifier that answers PASS to everything
   scores 6/58; the corpus is built so that refusing nothing does not pass.
2. `vectors/` — the authority-age, authority-quorum, bid-resolution and
   tlog-inclusion vectors, with expected outputs.
3. `tests/test_cal_date.py` — date arithmetic, including the two calendar edges the
   probe list names.

Passing 1 and 2 and failing 3 is a compatibility failure, not a partial success.

## 5. Known incompatibilities, stated rather than discovered later

- **`provenance` is a record, not a string.** `{"status": "ABSENT"}` is not the
  string `"ABSENT"`. A reader that string-matches will read the record as present
  and report a green where there is none. This was our own bug (`observability` A4)
  and it is written here so a second implementation does not inherit it.
- **POSIX file modes are not available on Windows.** `self_test` S6 reports the
  permission-separation check as unavailable there rather than passed.
- **Tarball and checkout bytes differ for some blobs.** The repository stores a few
  files with CRLF while `.gitattributes` declares `text=auto eol=lf`. A delivery
  comparison must fold, or it will call a line-ending difference an edit.

## 6. Where this page is wrong

If a compatibility claim here cannot be reproduced by the commands in section 4, the
claim is wrong and the page changes. There is no reading of this file that makes it
authoritative over a failing test.