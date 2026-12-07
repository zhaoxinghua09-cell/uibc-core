# 100 proof files, five kinds of thing, and the number that was wrong

Round 32 measured one axis across six other projects: *of the proof-format files this
repository ships outside `tests/`, how many does a test name?* This repository scored
8 of 100. That number was reported as the uncomfortable truth about us, and it was
uncomfortable for the wrong reason - 100 files of five different kinds are not 100 of one
thing, and one denominator over five kinds produces a percentage nobody can act on.

`tools/proof_inventory.py` splits the denominator. It classifies by directory (written
down, not inferred), so a file landing somewhere new shows as `UNCLASSIFIED` instead of
being absorbed into a class that happens to be large.

## The reading, 2026-12-07

- files shipped outside `tests/`: **100**
- a test names the file's **basename** somewhere: **16**
- a test names the file's **full path**: **0**

| Class | Files | Basename | Path | Who verifies it |
| --- | --- | --- | --- | --- |
| `foreign-vector` | 76 | 0 | 0 | `tools/ccs_canonicalization_crossrun.py` and the negative-signature test, which require a refusal |
| `release-anchor` | 12 | 12 | 0 | `tools/check_release_anchors.py`, and an outside party running `docs/OUTSIDER-RERUN.md` |
| `fetched-key` | 3 | 2 | 0 | fetched at run time by `tools/anchor_rekor.py` / `tools/anchor_tsa.py`; never trusted from the tree alone |
| `superseded-anchor` | 2 | 0 | 0 | `tests/test_anchor_history.py`, which re-parses each `.ots` offline and checks the block height |
| `old-root-anchor` | 2 | 0 | 0 | `docs/anchors/README.md` records when each was taken; nothing re-verifies them, and none is cited as current |
| `bundle-case` | 2 | 0 | 0 | `tools/outsider_bundle.py`, which must accept the allow case and refuse the tampered one |
| `oracle-ca` | 1 | 1 | 0 | used as trust material by the conformance runner; a test asserts the token verifies against it |
| `own-receipt-proof` | 1 | 1 | 0 | `tools/anchor_ots.py --verify`, run by whoever re-runs the receipt |
| `generated-status-proof` | 1 | 0 | 0 | produced by `tools/release_status.py`; it proves a status file that is regenerated, so it is gitignored output, not evidence |

## What the split changes

**The 8/100 was arithmetic done on a bad denominator, and the 16/100 above is still the
weak bar.** `release-anchor`'s 12 files all share two basenames across four versions
(`CORPUS-DIGESTS.txt.ots`, `.sig`), so "12 named" only means *some version's proof is
mentioned* - it does not mean each version's bytes were read by anything. The `Path`
column is the honest one, and it is **0**: no test in this repository has ever named a
specific version's proof file by path.

**That 0 is now the wrong number too, and for a good reason.** This round added
`tests/test_every_shipped_anchor_version_is_checkable.py`, which is parametrised over the
directories themselves rather than over a literal list: for every `anchors/attestations/v*/`
it re-parses the `.ots` offline and requires the digest it commits to be the sha256 of the
`CORPUS-DIGESTS.txt` sitting beside it. Before this, only the *newest* version was checked
(`test_newest_release_is_the_one_checked.py`); the older three were cited in `docs/` and
re-read by nothing. A literal path in a test would have raised the `Path` column; iterating
the directory covers versions that do not exist yet. The column measures literals, so it
stays 0 while the coverage went from 1 version to 4.

That is the lesson worth keeping: **a metric with a denominator we chose can improve
without the underlying property improving, and a property can improve without the metric
moving.** Both directions were true in the same week.

## The classes nobody is checking, stated as such

- `old-root-anchor` (2 files) and `generated-status-proof` (1 file): **nothing re-verifies
  them.** Both are historical or regenerated output; neither is cited as current evidence.
  They are left in the tree because deleting them would make "this never existed"
  indistinguishable from "this existed and was withdrawn". That is a decision, and this is
  where it is written.
- `foreign-vector` (76 files) is the largest class and has **no basename named by a test**
  while its bytes are the ones our reader is tested against. The honest statement is that a
  test invokes them through `tools/ccs_canonicalization_crossrun.py` rather than naming
  them; if that tool stops reading a vector, nothing here would notice. This is the largest
  unmeasured surface in the inventory and it is named as unmeasured rather than counted as
  covered.

## The rule for this page

`tests/test_proof_inventory_matches_the_tool.py` re-runs the tool and requires every number
above to be the number the tool prints. A page of counts that is not re-derived is a page
that goes stale in the direction that flatters it.
