# `trusted-verify`: what is wrong with it, and what it would take to fix it honestly

Status: **proposal only**. No gate was changed in the round that wrote this. A gate
that scores its own repository, edited by the repository's author in the same pull
request that needs it to pass, is not evidence — it is a signature on a blank page.

## What the job does today

`trusted-verify` runs on the **base branch** (the merge target), with the base
branch's own `verify()` implementation, over the consistency cases this pull request
adds. Today that produces three failures on 58 cases, in `04/05/06`, at S7
`evidence_index_digest` and S8 `checkpoint_head`.

## Why that is not simply "a bug in the PR"

The honest framing, written down because it is uncomfortable:

- From the base side, "this PR fixes a defect in the digest scope" and "this PR
  loosens the verifier until its own output passes" produce **the same observation**:
  the base verifier rejects the new cases either way.
- Two of the failing cases already declare `min_verifier_version: 0.5.9`, and the
  base is `0.5.8`. The job does not read that field, so a case that says "judge me
  with at least this version" is judged by an older one and failed for it.
- Therefore the red is **structural**, not incidental: it is the base oracle
  correctly refusing to certify bytes it cannot explain, and it will stay red until
  either the base moves forward or the cases stop being judged by a version they
  declare they need.

## What a real fix looks like

1. **The case declares the verifier it needs, and the job honours it.** `min_verifier_version`
   becomes load-bearing: the job reads it, and if the base verifier is older it
   reports `CANNOT JUDGE (needs X, base has Y)` instead of `FAIL`.
   A "cannot judge" that cannot be mistaken for a pass is worth more than a green.
2. **That change lands on the base side, in its own PR, with its own review** — not
   inside the PR that benefits from it. Otherwise the same author supplies both the
   measurement and the ruler.
3. **The declaration is checked against the registry.** `min_verifier_version: 0.5.9`
   must name a version that exists as an artifact with a recorded digest; the job
   refuses a version that cannot be installed. Otherwise "requires 0.5.9" is a way to
   make any failure into "cannot judge".
4. **A third party runs it.** Until someone unrelated executes the job on a machine
   we do not control, the strongest true sentence is "the base oracle refuses, and we
   have written down why".

## What this proposal deliberately does not do

- It does not relax `verify()`.
- It does not change the failing cases to match the base verifier's current
  behaviour.
- It does not claim the three failures are somebody else's bug.

Until (2) and (4) exist, the correct state of `trusted-verify` on this branch is
**red**, and it is reported as red in every reading that mentions it.
