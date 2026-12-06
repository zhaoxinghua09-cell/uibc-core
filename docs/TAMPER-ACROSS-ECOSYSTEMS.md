# The same six mutants, four artefacts

One tool (`tools/tamper_matrix.py`), one fixed set of six single-point edits, each artefact verified by the check its own ecosystem ships. A row is scored only if its control run passed on the untouched bytes.

| artefact | bytes | verifier | control | mutants rejected | verdict |
|---|---|---|---|---|---|
| uibc-core 0.5.9 under our own seal | 354855 | package | exit 0 | 6 / 6 | all rejected |
| sigstore 4.6.0 wheel, PyPI PEP 740 bundle verified by pypi-attestations 0.0.32 | 116700 | file | exit 0 | 6 / 6 | all rejected |
| c2pa-python 0.39.1 wheel, PyPI PEP 740 bundle verified by pypi-attestations 0.0.32 | 17100583 | file | exit 0 | 6 / 6 | all rejected |
| in-toto 3.1.0 wheel, PyPI PEP 740 (none published) | 75177 | file | exit 1 | 0 / 0 | not scored |

## How to read this

- **3 of 4** rows could be scored; 1 could not, because the untouched artefact did not pass its own check, so there was nothing for a mutant to fail.

- Every mutant was rejected for: uibc-core 0.5.9 under our own seal, sigstore 4.6.0 wheel, PyPI PEP 740 bundle verified by pypi-attestations 0.0.32, c2pa-python 0.39.1 wheel, PyPI PEP 740 bundle verified by pypi-attestations 0.0.32.

Ties are ties. This axis does not separate the leaders - it only shows who can demonstrate rejection of a changed artefact at all. What differs is the sentence each verifier prints when it refuses, and that is in each row's own page.
