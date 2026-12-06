# Is the identity field load-bearing?

**yes** - the verifier accepts the publisher that built it and refuses a different repository or workflow.

| claim about the artefact | expected | exit | what the verifier said |
|---|---|---|---|
| publisher as built (sigstore/sigstore-python, release.yml) | pass | 0 | `PASS: 1 attestation(s)` |
| a different repository (sigstore/wrong-repo) | fail | 1 | `FAIL: VerificationError: Verification failed: Certificate's OIDCSourceRepositoryURI does not match (got https:` |
| a different workflow (other.yml) | fail | 1 | `FAIL: VerificationError: Verification failed: Certificate's Build Config URI (<Extension(oid=<ObjectIdentifier` |

## Why this matters for us

Their identity is inside a certificate signed by a CA, and the verifier compares it with what the reader asked for. Ours is a string in `identity.json` that nobody countersigns (`docs/IDENTITY-CLAIM.md`). That is the gap this page measures - theirs can be wrong and be caught, ours cannot be wrong because it never claims anything checkable.
