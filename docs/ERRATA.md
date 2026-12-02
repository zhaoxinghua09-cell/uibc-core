# Errata

Corrections to numbers this repository has already published. One entry per error, added
when the error is found, never removed. `tests/test_errata.py` checks that each entry names
the round it corrects, the wrong value, the right value, and the file the right value can be
checked against.

## E1 — round 69 named the wrong repository as the 4/4

- **found in**: round 70, while rendering `docs/AXIS-BOARD.md` from the two source files
- **wrong**: the round-69 briefing and board said `ccf(Microsoft)` scored **4/4**, and used
  it as the table's ceiling row
- **right**: `ccf(Microsoft)` scores **2/4** (2761 files, 17 CI workflows, no corpus
  directory at the four names, head `5c17f9e15618`). The only 4/4 in that reading was
  `ccs-vectors(第三方: 守规向量集)` (662 files, 2 CI, 299 corpus files, head `3b6f8032cb8a`); a
  third arrived later, see E6.
- **check against**: `docs/repro-axis-snapshot.json` rows, and the rendered `docs/AXIS-BOARD.md`
- **why it happened**: two names differing by one letter, read from a fact table instead of
  from the JSON that holds the readings. The count "four objects at 3/4 or above" was
  right; the attribution was not.
- **what it did not change**: this repository's own 3/4, and the statement that "全面超越"
  is not a conclusion. It does change the ordering: 3/4 is third equal, not second.

## E2 — round 69's comparison line omitted that the board now exists

- **found in**: round 70
- **wrong**: the round-69 briefing invited the reader to hold two documents open and compare
- **right**: `docs/AXIS-BOARD.md` is generated from both sources with `--check`; the two
  documents are still the sources of truth, the board is only a view
- **check against**: `python tools/render_axis_board.py --check`

## E4 — round 69's candidate row was left standing after its object was registered

- **found in**: round 72, when useorgx was promoted to the registry and measured in the same pass
- **wrong**: `docs/candidate-score-useorgx.json` held a 1/4 for `useorgx/orgx-mcp` taken on its
  own at 12:xx, while the snapshot would now hold a 1/4 for the same object taken at 08:08. Two
  files, one object, two moments - a reader comparing them could not tell which number stood.
- **right**: the object is on record as `useorgx` with its address, measured inside the snapshot
  at 08:08:15Z (1/4, 1255 files, 5 CI workflows, no corpus directory at the four names); the
  candidate file is kept at `docs/archive/candidate-score-useorgx-20261202.json` and no longer
  appears on the board.
- **what it did not change**: the number. 1/4 is what round 69 measured alone and what round 72
  measured in company - which is the only useful thing a promotion can show.
- **check against**: `tests/test_registry_promotion.py`,
  `python tools/axis_registry.py --check docs/repro-axis-snapshot.json docs/axis-registry.json`

## E5 — the ruler changed twice in one round, and the first re-measure was taken with the wrong one

- **found in**: round 72, immediately after the first 16-object pass
- **wrong**: the snapshot taken at 08:0x recorded a ruler digest that no longer existed by the
  time the round ended: `--tool` was added to `repro_axis.py` after the measurement, so
  `--verify-provenance` failed with "the ruler changed after the reading".
- **right**: the sixteen were re-measured with the final ruler (08:08:15Z), and the previous
  ruler is kept at `docs/rulers/repro_axis-aac8881bf120.py` so that earlier snapshots can still
  be checked - against the ruler that made them, via `--verify-provenance … --tool`.
- **what it did not change**: no score moved between the two passes; only the digest did.
- **check against**: `tests/test_ruler_archive.py`, which also asserts that the archived reading
  does *not* verify against the current ruler - proving the archive is load-bearing.

## E6 — the set was treated as the field, and it was not closed

- **found in**: round 73, searching for peers instead of for more evidence about the peers already
  on the table
- **wrong**: rounds 70-72 read as if the sixteen objects were the whole comparable field, and
  said "the only 4/4 besides us is `ccs-vectors`". That was true of the table, not of the field.
  One search returned `vaaraio/vaara`, which scores **4/4** (2435 files, 16 CI workflows, 33
  corpus files, Makefile entry, three checksum manifests, head `7f70b4880ae7`) and ships
  per-profile checkers that import no issuer code - a stronger conformance story than ours, on
  a narrower format.
- **right**: three objects now stand at 4/4 (uibc-core, ccs-vectors, vaara). Our own row is not
  ahead on the ruler, and no claim of being ahead of the field survives this. The board and the
  snapshot carried 18 rows; the record carried 22 objects with 4 still unresolved (round 79 changed both: 20 rows, 25 objects, 5 unresolved — see E10).
- **what it did not change**: the ruler. `vaara` earns its 4 points under the same four filename
  patterns as everyone else; nothing was relaxed to let a competitor in or to keep us on top.
- **also honest**: `arc-protocol` (PyPI, 58 tests, Ed25519 receipts over an RFC 6962 log) is a
  peer that is *not* on record, because its repository address did not resolve. No address, no
  row - it is named here rather than scored on a guess.
- **check against**: `docs/repro-axis-snapshot.json`, `docs/SNAPSHOT-DELTA.md`,
  `tests/test_snapshot_delta.py::test_the_two_new_rows_carry_the_numbers_measured_in_round_73`

## E7 — "the independent implementation agrees" covered eight fixtures, not the corpus

- **found in**: round 74, the first run of `tools/independent_grading.py`
- **wrong**: nothing on the page was numerically false, but the standing sentence
  ("agreement between two implementations is the spec-determinism signal") was demonstrated
  on eight fixtures. Read against a 58-case published corpus, that is a weaker claim than it
  looks: it says nothing about the other fifty.
- **right**: the same independent implementation, run in a process where `uibc_core` cannot be
  imported, agrees on **28 of 28 cases whose expectations rest on a check it has**
  (S1-S8 territory), and **cannot attempt 27** whose expectations rest on S0/S9-S19, which
  `CHECK-MAP.md` records as missing. The vector file is reproduced **29/29** in the same kind
  of process. Those numbers are in `docs/INDEPENDENT-GRADE.md`, one row per case.
- **found while doing it**: the independent verifier **raised `JSONDecodeError`** on case 17
  (a tampered seal) instead of answering FAIL. Fixed in `check_seal`, with a test that writes
  a broken `seal.json` and requires `FAIL` rather than an exception. A crash on hostile input
  is the reference's own S0, and the second implementation did not have it.
- **what it did not change**: the reference verifier, the corpus, or the 4/4 axis reading.
- **check against**: `tests/test_independent_grading.py`,
  `python tools/independent_grading.py --gate`

## E8 — case 44's own reason names the wrong check

- **found in**: round 75, while grading case 44 with the extended independent implementation
- **wrong**: `conformance/manifest.json` case 44 ("count one file fewer than declared") carries
  the reason text *"S2 compares counts across files"*. S2 does not compare counts: measured on
  this case, the reference verifier's S2 passes on the agent_id comparison and the **S12** check
  is the one that fails with "evidence_count says 1, index holds 2".
- **right**: nothing in the machine expectation was wrong - `expected_checks: ["S12"]` is what
  the reference actually does. The prose is what is wrong, and it is left in place rather than
  rewritten, because the corpus is published: the correction lives here.
- **what it changed in the numbers**: nothing. It did make the last in-scope failure of round 75
  disappear once the count rule was filed under S12 (where the reference files it) instead of
  under S2 (where the sentence pointed).
- **check against**: `docs/independent-grade.json` case 44, and
  `python -c "from uibc_core.verify import verify; ..."` on that case

## E3 — round 70's 4/4 was provisional; as of round 71 it is inside the snapshot

- **found in**: round 71, when the snapshot was re-measured over all fifteen objects
- **wrong**: round 70 said our 4/4 "is not a registry change" and must not be compared with a 3
  taken the day before. True at the time, but it left the reader with two numbers of different
  standing and no date on which they could meet.
- **right**: the snapshot taken at 07:43:22Z on the same day records uibc-core at 4/4, head
  `88b9952407ae`, entry `[repro.sh, reproduce.py]`, and every other row at the same head it had
  at 02:53:28Z. The 3 is now archived at `docs/repro-axis-snapshot-20261202T0253Z.json`, not
  overwritten.
- **what changed in the ordering**: nothing among the competitors; our own row moved from third
  equal (3/4) to tied first (4/4) with `ccs-vectors`. Two objects on 4/4 is still not a contest.
- **check against**: `docs/SNAPSHOT-DELTA.md`, `docs/snapshot-delta-20261202.json`

## E9 — round 75 kept declaring a blindness it had just cured

- **found in**: round 75, in CI (`test (3.12)` red on "declines to judge 9"), then reproduced
  locally with `python tools/oracle_check.py`
- **wrong**: two sentences, in code and in a document, both saying the second implementation
  cannot judge `duplicate evidence_id`. `independent_verifier/iverify.py` still carried it in
  `NOT_CHECKED_ALWAYS`, and `docs/ORACLE.md` still listed it among the artefacts the scope
  guard declines on. V11 judges it now. A false limitation is the same defect as an overclaim:
  a report that understates its own reach cannot be trusted about its gaps either.
- **right**: the standing non-goal is gone; the guard reason list already had it removed.
  Three stale labels went with it: `NOT_CHECKED_ALWAYS`, `tools/oracle_check.py`'s rule list
  (said nine, printed "9 (V1..V9)" while V10/V11 answered), and the embedded verifier's
  `check_vocabulary` (a literal "V1-V9" shipped into packages). The vocabulary is now derived
  from the ids that answered; the rule list lists eleven and S12 gets its pair, 7 of 19.
  Measured afterwards: the second implementation declines on **8** of the 18 hostile packages
  (was 9), declares **10** things it did not check (was 11), of which **6** are absent from
  the reference's list (was 7).
- **what it changed in the numbers**: nothing in the grading (37/58 unchanged). The
  published pair count moved 6 -> 7 because S12 finally had a rule to pair with, not because
  two implementations were found to say the same thing twice.
- **check against**: `python tools/oracle_check.py` output, `tests/test_oracle.py`,
  `docs/ORACLE.md`

## E10 — a test whose example was promoted out from under it

- **found in**: round 79, locally: `tests/test_axis_registry.py` went red while the registry
  itself passed its own gate (`registry: 25 on record, 5 unresolved, 20 measured -> PASS`)
- **wrong**: that test proved "an unresolved row may be absent but may not be scored" by
  injecting a row named `scvd`, and `scvd` had just stopped being unresolved: round 79 found
  its address and measured it. The same injection then read as a legal row, so the test failed
  for a reason that was the repository doing exactly what it should. `tests/test_snapshot_delta.py`
  had the same shape - it pinned `scvd` out of the snapshot as "objects round 73 found" - and
  failed the moment `scvd` entered it.
- **right**: the rule is about the state, not about the name. The unresolved example moved to
  `duvera` (still on record as unresolved, with round-79 evidence for why). The snapshot test now
  says "the two objects round 79 found" and asserts the round-73 rows under their own name, so
  each assertion carries the round it belongs to. Nothing was relaxed to make either test pass:
  the numbers they pin moved 22/18/4 -> 25/20/5 because two objects were measured and two
  address-less peers were put on record.
- **what it changed in the numbers**: the axis snapshot 18 -> 20 rows (scvd 3, ATTEST 2);
  registry 22 -> 25 objects, unresolved 4 -> 5.
- **check against**: `tests/test_axis_registry.py`, `tests/test_snapshot_delta.py`,
  `python tools/axis_registry.py --check docs/repro-axis-snapshot.json docs/axis-registry.json`

## E11 — the competitor search had only ever read one index

- **found in**: round 81, by widening the search instead of re-reading it: five npm registry
  queries returned 27 packages; 13 of them (across 12 repositories) were kept as in the same
  space, and not one of those 12 addresses had ever been returned by the GitHub repository
  search used in rounds 69-80.
- **wrong**: the phrase "we compared against the field" rested on `GET /search/repositories`
  alone. A package whose repository is unstarred, private or hosted off GitHub is invisible
  to that index - `aer-1` (`https://gitlab.com/rambozambodotdev/aer1`) publishes one
  checkable receipt per tool call, verifiable offline, and cites an IETF Internet-Draft;
  it was in the same space for months without appearing. Nothing in the repo recorded which
  indexes had been read, so the gap could not be seen from the output.
- **right**: the search surface is now written down (`query_surface` in
  `docs/candidate-scan-20261202.json`, including the shelves still unread: PyPI is behind a
  client challenge, and crates.io / Maven / NuGet / RubyGems / GitLab / Codeberg were not
  queried at all). Every hit carries a disposition, and every kept object enters
  `docs/candidate-queue.json` with the date it was found. A PyPI query answering 200 with a
  challenge page is recorded as unreadable, not as "no package matches".
- **what it changed in the numbers**: nothing inside the snapshot. 20 measured rows stay 20;
  the queue starts at 12 objects found in space and not measured, all pending, and
  `docs/AXIS-BOARD.md` now states that line so the 20 rows cannot be quoted as the field.
- **check against**: `tests/test_candidate_scan.py`,
  `python tools/candidate_scan.py --check docs/candidate-scan-20261202.json --check-queue docs/candidate-queue.json`
