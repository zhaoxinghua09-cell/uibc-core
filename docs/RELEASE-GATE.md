# The release gate: absence of evidence is not permission

A release pipeline fails in one direction. A version ships because nothing *said*
no: the tag and the project metadata disagree, the wheel was rebuilt after the
tag, the provenance attestation is a file that exists but was never verified,
the evidence bundle is one item short — and the job goes green, because every
check was written as "if the item is present, look at it; if not, move on".

`uibc_core/release_gate.py` writes them the other way round.

## The three values, and what blocks

Each required item is declared before the release is evaluated. A missing item
is **`UNKNOWN`**. The verdict is:

- any `FAIL` → `BLOCKED`;
- otherwise any `UNKNOWN` → `BLOCKED`, with the unknown named;
- only all-pass → `READY`.

A gate that lets an unanswered check through reports on the checks it happened
to receive, not on the release. So four things are checked concretely:

1. **version agreement** — tag, project metadata and citation must be the same
   version after stripping one leading `v`. `v0.6` normalises to `0.6`, and
   `0.6` ≠ `0.6.0`; the gate refuses to coerce a short version into a full one,
   because that coercion is exactly how a mis-tagged release looks clean.
2. **commit binding** — the tag commit and the commit named by the provenance
   must be one commit, and the evidence bundle must name that same commit.
3. **artifact integrity** — every declared artifact carries a sha256 that
   matches the recorded digest; a digest that is not a sha256 is a failure, and
   an artifact that was *recorded* but not declared is a failure rather than a
   bonus.
4. **provenance verification** — an attestation counts only if it names a
   verified subject digest and a verified builder. A file that merely exists is
   `UNKNOWN`, not permission.

## What `tools/run_release_gate.py` measures

| case | this module | habit gate |
| --- | --- | --- |
| complete release, 15 checks | ready, 15/15 pass | — |
| project version says 0.6.1, tag says 0.6.0 | blocked, versions differ | pass |
| tag `v0.6` vs `0.6.0` | blocked, not coerced | pass |
| wheel rebuilt after the tag | blocked, digest differs | pass |
| an artifact recorded but not declared | blocked | unknown |
| attestation exists, `verified: false` | blocked, never verified | pass |
| no attestation at all | blocked, two unknowns | unknown |
| one required evidence item missing | blocked, names the item | — |
| no required evidence declared | blocked | pass |
| six single-question omissions | 6/6 blocked: 5 named unknowns, 1 named fail | — |
| one fail among passes / one unknown among passes | blocked / blocked | — |

The row worth keeping is the third and the last: a habit gate that *checks
whatever it was handed* agrees with this module only on the releases that
happened to be complete.

## Where this sits against what the ecosystem already ships

- SLSA and in-toto define what a provenance statement should contain; PyPI
  trusted publishing binds the upload to an OIDC identity. Both answer "how do
  I get an attestation". This module answers a different question — "given
  everything I have, am I allowed to publish" — and its answer is *no* until
  every declared item is answered.
- Sigstore/Rekor give a public log for signatures. Nothing here replaces that;
  the gate consumes a verified subject digest and does not verify signatures
  itself.
- The pieces the ecosystem leaves to the maintainer are exactly the ones that
  fail quietly: version agreement across three files, re-tagging after a rebuild,
  an evidence set that is one short. Those are the three checks with the most
  measurements above.

## This repository, checked against itself

`uibc_core/release_identity.py` reads the repository's own citation file, and
`tests/test_release_identity.py` asserts it in the ordinary suite.

The first version of that check demanded that `pyproject.toml`,
`CITATION.cff` and `CITATION.bib` agree. CI said no, and CI was right:
`CITATION.cff` pins the **archived** version (0.5.5, DOI ...4551514), while
`pyproject.toml` declares the **package** version in development (0.5.8). Those
are two facts about the repository. Forcing them equal would either freeze
development or mis-describe the archive.

What *is* a defect is one file contradicting itself. Editing the CFF's
`version:` to 0.5.8 while its own `message:` block still said "this entry pins
the 0.5.5 archive" produces a file claiming two versions at once — a citation
that resolves to a 0.5.5 archive while presenting itself as 0.5.8. CI caught
exactly that, in three jobs, and the fix was to revert the edit rather than to
relax the test.

So the check now covers: both readers work; the CFF's message names the same
archived version as its `version:` field; and the split is declared —
`docs/ARCHIVE-GAP.md` exists, so the relation is stated rather than inferred.
It deliberately does **not** compare package and archived versions: two facts
may differ, one file may not contradict itself.

`python tools/check_release_identity.py` prints the three readings, the checks,
and `READY`/`BLOCKED` with exit code 1.

## What this does not do

- It does not publish, sign, or talk to PyPI. It only decides whether publishing
  is allowed.
- The PyPI **publisher entry** for this repository is a settings action on
  pypi.org (Owner / Repository / Workflow / Environment), not something a commit
  can do. Until the owner adds it, the OIDC exchange cannot happen, and this
  gate correctly stays `BLOCKED`.
- `verified: true` is taken as an input. Who verified the attestation, and with
  what key, is outside this module's scope — and a gate that asserted it would
  be claiming more than it checked.
- Required evidence is a list, not an operational ledger: the repository still
  has no real de-identified records and no third-party runner, so the `outsider`
  item is `UNKNOWN` in practice and blocks real releases of this kind.
