# PyPI provenance

Read at `2026-12-04T09:32:11Z` UTC. Source: `https://pypi.org/integrity/<project>/<version>/<file>/provenance`.

| project | version | files | attested | names the repo | verdict |
|---|---|---|---|---|---|
| sigstore | 4.6.0 | 2 | 2 | 2 | **attested** |
| c2pa-python | 0.39.1 | 8 | 8 | 8 | **attested** |
| in-toto | 3.1.0 | 2 | 0 | 0 | **not attested** |
| uibc-core | 0.5.8 | 2 | 0 | 0 | **not attested** |

## What a reader can do with this

A file that is attested can be traced to a workflow and a repository before it is installed, without trusting this page. A file that is not attested can still be installed, and that is the whole point of the column: absence of an attestation is not evidence of tampering, it is evidence that nobody can check the origin from the index alone.

## What this would miss

An attestation that exists but lies is not caught here: this reads the publisher and the workflow a bundle names, not whether the workflow did what it claims. It also says nothing about the sdist building into the same wheel, or about a file uploaded by someone whose key was stolen.
