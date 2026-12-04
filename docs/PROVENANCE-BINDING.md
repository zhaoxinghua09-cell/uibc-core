# Does the attestation cover the bytes

Read at `2026-12-04T09:40:15Z` UTC.

| project | file | downloaded | index agrees | attestation | verdict |
|---|---|---|---|---|---|
| sigstore | `sigstore-4.6.0-py3-none-any.whl` | 116700 B | yes | present | **binds** |
| c2pa-python | `c2pa_python-0.39.1.tar.gz` | 143673 B | yes | present | **binds** |
| in-toto | `in_toto-3.1.0-py3-none-any.whl` | 75177 B | yes | absent | **no subject to compare** |
| uibc-core | `uibc_core-0.5.8-py3-none-any.whl` | 226567 B | yes | absent | **no subject to compare** |

## Why this is a different question from last round

Presence of a bundle is a claim that someone attested something. This compares the sha256 of the file as served to the sha256 named inside the signed statement. A bundle that names another file, another version, or nothing at all would pass the presence check and fail this one.

## What this would miss

It does not verify the signature chain: it reads the statement, not whether the certificate was valid at signing time. It also checks whatever file the caller asked for, so it says nothing about files nobody checked.
