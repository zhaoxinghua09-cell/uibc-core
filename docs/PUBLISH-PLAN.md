# Publish plan: v0.5.9

**ready** - the dist directory carries what the release needs

## Files it would publish

- `uibc_core-0.5.9-py3-none-any.whl`
- `uibc_core-0.5.9.tar.gz`

## Order

1. build: python -m build --outdir <dist>  (both files must appear above)
1b. canonicalise: python3 tools/canonicalise.py --dist <dist> --write  (pins CRs, zip create_system/permissions, member timestamps, gzip header; running it twice changes nothing - see docs/CANONICALISE.md)
2. judge locally: python3 tools/release_assets.py --dist <dist>  -> must say installable
3. sign: generate a PEP 740 attestation for each uploaded file (needs the signing identity). Measured 2026-12-04: sigstore and c2pa-python attest every file on PyPI; we and in-toto attest none - see docs/PYPI-PROVENANCE.md
4. publish to PyPI: twine upload <dist>/*  (this is the step that makes pip honest)
5. create the GitHub release for the tag and attach the same wheel, sdist and attestations
6. re-fetch the release: python3 tools/release_assets.ps1 -Tag <tag> -Out <payload>, then python3 tools/release_assets.py --from <payload> --check  -> must say installable
7. install from the release asset URL, not the path, into a fresh venv, then run: uibc demo  (8 steps, last one FAIL as designed, exit 0)
8. record the reading and the install transcript next to this plan

## Why a person has to say yes

steps 4 and 5 are irreversible and public; they are not run by any tool in this repository and need a person to say yes.

**Would miss:** whether the wheel misbehaves on macOS or Windows, whether the attestation is accepted by anyone else, and whether a stranger can reproduce the install.
