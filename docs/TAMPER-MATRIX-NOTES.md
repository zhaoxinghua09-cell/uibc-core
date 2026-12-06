# Notes on the tamper matrix

The matrix is only worth reading if the harness is not the thing being tested.
Two harness faults were found by running it, and both made earlier numbers wrong.
They are recorded here because the fixed readings in `TAMPER-MATRIX.md` and
`TAMPER-ACROSS-ECOSYSTEMS.md` would otherwise look like the first attempt.

## Fault 1 - the mutant had a different file name

The first version wrote each mutant to `m07-flip_middle-sigstore-4.6.0-py3-none-any.whl`.
`Distribution.from_file` parses the file name; the prefixed name is not a valid
wheel name, so the verifier rejected every mutant before it looked at a byte.
Six rows of "rejected" that measured the name, not the contents.

Fixed by keeping the original file name and putting each mutant in its own
directory. After the fix the same verifier rejects the same six mutants with
`Verification failed: subject does not match digest` instead of `Invalid wheel
filename` - same verdict, entirely different reason.

## Fault 2 - the quoted reason was a closing brace

The table's "verifier said" column first took the last three lines of output.
For a pretty-printed JSON report that is `}`. The column looked filled and said
nothing.

Fixed by picking the line that carries the reason (`hash mismatch`,
`does not match`, `digest`) and falling back to the last non-brace line only
when none is found.

## What is deliberately not scored

A row whose control run fails is reported as `CANNOT_JUDGE` and excluded from
the count. `in-toto` 3.1.0 is that row here: no PEP 740 attestation is published
for its files, so its untouched artefact fails its own check. That is not a
"failed mutant test" - there is no test to fail - and calling it one would be the
same error this repository keeps finding, in the other direction.

## Held constant

Same six mutations, same order, same artefact bytes per row, same machine, same
Python (3.12.11), all within 2026-12-06T12:56Z-13:00Z. Each verifier is the one
its ecosystem ships: our own CLI in package mode, and `pypi-attestations 0.0.32`
for the two PEP 740 rows. The PyPI rows use the publisher identity published in
each project's attestation (`sigstore/sigstore-python` via `release.yml`,
`contentauth/c2pa-python` via `build.yml`).
