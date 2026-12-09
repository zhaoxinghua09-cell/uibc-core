# Nineteen checks, and a package for each one that makes it fail

**2026-11-19.** A check nobody can drive to FAIL is decoration: it costs a line
in the report and proves nothing. This page collects the opposite evidence —
for every check, at least one artefact a reader can run which makes that check
say FAIL.

Two sources, because two checks cannot be reached from inside a package:

| source | what it is | which checks it covers |
|---|---|---|
| `conformance/cases` | thirty-six packages, each broken in one declared way (`tools/export_conformance.py`) | S1–S8, S10–S15, S17, S18 |
| `tools/outsider_audit.py` | a real FreeTSA RFC 3161 token and four mutations of it; a head pinned outside the package and a rollback that only that pin can see | S16, S9 |

S9 cannot be reached from inside: a rolled-back package is internally
perfect — every hash, every checkpoint head, every seal recomputed. Only a
value observed elsewhere can tell it from the original, so the artefact for S9
is a *pair*: the pin, and the package that contradicts it. S16 likewise needs a
token signed by a key we do not hold; a self-minted "correct" one would prove
nothing, but mutating the real one is exactly reproducible.

## The matrix

Run `python3 tools/check_falsifiability.py` (after exporting the suite). Output
as measured on 2026-11-19:

| check | artefacts that force FAIL | first artefact |
|---|---|---|
| S1 | 1 | `11-add-an-undeclared-file` |
| S2 | 2 | `14-mismatch-agent-identity` + deep: an event naming another agent |
| S3 | 1 | `13-impossible-calendar-date` |
| S4 | 3 | `07-flip-one-byte-in-evidence` |
| S5 | 3 | `10-edit-the-evidence-root` |
| S6 | 2 | `17-tamper-the-seal` |
| S7 | 1 | `32-rewrite-index-metadata-content-untouched` |
| S8 | 2 | `32-rewrite-index-metadata-content-untouched` |
| S9 | 1 | outsider_audit: a rolled-back package against the old pin |
| S10 | 2 | `33-drop-engine-build-from-the-closure` |
| S11 | 2 | `12-duplicate-a-json-member-name` + deep: a byte-order mark |
| S12 | 2 | `13-impossible-calendar-date` |
| S13 | 4 | `18-replace-merkle-root` |
| S14 | 2 | `24-strip-base64-padding` |
| S15 | 4 | `26-corrupt-an-anchor-inclusion-proof` |
| S16 | 4 | outsider_audit: claim the token dates another file |
| S17 | 2 | `22-edit-a-receipt-body` |
| S18 | 2 | `30-edit-a-policy-artefact` |

**Nineteen of nineteen. Zero holes.** The tool exits non-zero if that ever
stops being true, and CI runs it inside the second-implementation job, where
the suite is already exported.

## What the uneven column says

One check still rests on a **single** artefact: S7. Where the five
single-sample checks used to be, four now have a second, differently shaped
mutation, and writing those second shapes found a real defect rather than a
second confirmation: an event naming another `agent_id` passed both S2 and S3
(F-007, fixed here, regression test `tests/test_identity_in_lifecycle.py`).

S7's second shape did not produce a fail, and that is not a hole in the check:
S7 only runs when the package carries an index metadata digest to compare
against, and the clean fixture does not, so the mutation has nothing to
contradict. A package that makes no claim cannot be caught lying about it. The
single S7 sample is the case where the claim exists and the bytes disagree.

This is the honest reading of the table: it certifies that every check *can*
fail, not that every check fails for *every* shape of attack. The next
strengthening is not a new check; it is a second and third mutation for those
five single-sample checks.

## Reproduce

```
$ python3 tools/export_conformance.py      # 36 cases, ~2-3 min
$ python3 tools/check_falsifiability.py    # prints the table, exits 0 with no holes
```

S16's four mutations run locally against `tests/fixtures/anchor/freetsa.tsr`
(a real TSA signature over `anchored_head.json`, taken 2026-11-17T08:11:35Z);
no network is touched.

## Why this is worth publishing

Most verifier projects can list their checks. Fewer can hand a stranger a
package that breaks each one. The difference between those two claims is the
difference between "we check this" and "you can check that we check this".

## Correction, 2026-12-10: the table was missing a row

The page above was written 2026-11-19 and its table lists the conformance source
as covering `S1–S8, S10–S15, S17, S18` and the outsider stage as covering `S16,
S9`. S19 appears in neither column. That was not a wording problem: the tool
behind the table enumerated `range(1, 19)`, i.e. S1..S18, so **S19 was never
asked** — and the closing line "checks with no falsifying artefact: none" was
answering a question about eighteen checks while the heading said nineteen.

The artefact for S19 did exist and was being run every time: `run_pinned()`
runs two attacks, a rollback against an outside pin (S9) and an older package
against a head the verifier remembered (S19). Both were collected by one flat
list and filed under S9, so the entry that proves S19 falsifiable sat in the
wrong column and S19 was reported as having nothing.

What changed on 2026-12-10, all mechanical:

- the check list is now `sorted(BASIS)` minus `S0`, not a literal;
- `S0` is excluded by name with its reason printed in the run — robustness asks
  whether the program crashes on garbage, and no package can be built that
  violates it, so there is nothing for a reader to run;
- each pinned attack is filed under the ids in its own `failed_checks`.

Run today:

```
$ python3 tools/check_falsifiability.py
...
asked about 19 of 20 checks; excluded: S0 (robustness is a property of the program, not of a package)
checks with no falsifying artefact: none
| S9  | 1 | outsider_audit: a rolled-back package against the old pin |
| S19 | 1 | outsider_audit: an older package against a remembered head |
```

`tests/test_falsifiability_denominator.py` holds both halves: the denominator
equals the verifier's own list minus the named exclusion, and the two pinned
attacks land on the two different checks they fail. The retrospective claim in
`PAPER-EVIDENCE.md` ("all nineteen checks produce a non-zero result") was true
of the artefacts; it was not true of the enumeration that collected them.
