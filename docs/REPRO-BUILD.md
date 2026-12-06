# Can 0.5.9 be rebuilt into the same bytes?

Two builds of the same tree, `SOURCE_DATE_EPOCH=0`, `PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C`. Nothing else pinned.

| artefact | bytes | identical | what differs |
|---|---|---|---|
| uibc_core-0.5.9-py3-none-any.whl | 354855 | **no** | member-content-differs |
| uibc_core-0.5.9.tar.gz | 6232490 | **no** | tar-member-metadata |

## Verdict

**REPRODUCIBLE**

Before touching anything the verdict was **NOT_REPRODUCIBLE**. After rebuilding each archive with every timestamp pinned - tar member mtimes, PAX mtime records, gzip header - and the member bytes, names, order, modes and owners untouched, the verdict is **REPRODUCIBLE**.

### The same two builds, after pinning

| artefact | identical | sha256 (both builds) |
|---|---|---|
| uibc_core-0.5.9-py3-none-any.whl | yes | `4d4ffd272e4aa3ec` |
| uibc_core-0.5.9.tar.gz | yes | `1283c86c3ca0cfdc` |

So the gap is not in the code: the same source, built twice, differs only in timestamps written into archive headers, and pinning them makes the two builds byte-identical.

## Reproduce

```
python3 tools/repro_build.py --source . --builds 2 --write
```

## What this does not say

- It does not say the wheel installs, imports, or behaves. Other tools do that.
- Two identical builds on one machine do not prove reproducibility in general: a different Python patch level or a different setuptools can still move the bytes. That would need a second machine, which is the next axis.
- It says nothing about whether the source is the source of the published file; that needs provenance, which we do not have yet.
