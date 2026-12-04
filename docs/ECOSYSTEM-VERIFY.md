# The ecosystem's verifier, not ours

Read at `2026-12-04T09:48:12Z` UTC. Verifier: `pypi-attestations`.

| project | file | publisher | verdict |
|---|---|---|---|
| sigstore | `sigstore-4.6.0-py3-none-any.whl` | {'environment': None, 'kind': 'GitHub', 'repository': 'sigstore/sigstore-python', 'workflow': 'release.yml'} | **verified by the ecosystem's verifier** |
| c2pa-python | `c2pa_python-0.39.1.tar.gz` | {'environment': 'pypipublish', 'kind': 'GitHub', 'repository': 'contentauth/c2pa-python', 'workflow': 'build.yml'} | **verified by the ecosystem's verifier** |
| in-toto | `in_toto-3.1.0-py3-none-any.whl` | - | **nothing to verify** |
| uibc-core | `uibc_core-0.5.8-py3-none-any.whl` | - | **nothing to verify** |

## What makes this different from the last two rounds

Round one asked whether a bundle exists. Round two compared a hash to the statement. This asks a verifier written by someone else to accept the file against the Sigstore trust root and the transparency log. Our code does not decide the outcome; it only records what another implementation said.

## What this would miss

It trusts the same Sigstore root everybody trusts, so a compromise of that root is invisible here. It checks the files listed and no others. And it says nothing about the source: a workflow can be genuine and still build something nobody wants.
