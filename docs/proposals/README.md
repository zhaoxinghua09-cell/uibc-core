# Proposals: patches against the base, written but not applied

A proposal in prose is a claim that cannot fail. Everything in this directory is a
patch against a file this branch does not own the right to change, plus the runbook
for turning it into a real pull request on `main`. Nothing here is applied on this
branch — `tests/test_trusted_oracle_patch.py` asserts that the target file is
byte-identical to `HEAD`, because a branch that applies its own proposal ends up
grading itself with a ruler it wrote.

## The one proposal that exists

`trusted-oracle-min-verifier.patch` — makes `min_verifier_version` load-bearing in
`.github/workflows/trusted-verify.yml`, so a case that declares it needs 0.5.9 is
reported `CANNOT JUDGE (needs X, base has Y)` instead of `FAIL`, and the job stays
red on exit 3. It does not relax `verify()` and it does not make anything green.

## How to turn it into a real base-side pull request

1. **Branch.** Cut from `main`, not from this branch: `fix/trusted-oracle-min-verifier`.
   A branch that already contains the cases it will judge cannot be reviewed as a
   change to the judge.
2. **Apply and read.** `git apply docs/proposals/trusted-oracle-min-verifier.patch`,
   then read the diff as a reviewer would: the only behavioural change is that a
   below-floor case leaves the `MISMATCH` bucket and enters `CANNOT JUDGE`.
3. **What must be in the PR body.** The measured before/after on the same head: how
   many cases were `MISMATCH`, how many became `CANNOT JUDGE`, and the base version
   each case asked for. Without those three numbers the reviewer cannot tell a
   diagnosis from a relaxation.
4. **Review points to ask for explicitly.** (a) `CANNOT JUDGE` must never exit 0;
   (b) the declared version must exist as a published artefact with a recorded
   digest; (c) the change must not alter which cases pass.
5. **If it is rejected.** Withdraw the patch; do not rewrite it into the PR that
   benefits from it. Leave `trusted-verify` red, and record the rejection here with its
   reason. A refused proposal that stays visible is worth more than a quiet retry.
6. **After it lands.** Re-anchor nothing; re-read `docs/OUTSIDER-RERUN.md` and the
   round notes, because the "3 of 58 MISMATCH" reading belongs to the old oracle and
   is no longer comparable.

## What this directory does not contain

- No patch that changes `verify()`.
- No patch that edits the cases to fit the oracle.
- No patch that turns a refusal into a pass.
- No claim that any of this has been reviewed by anyone.
