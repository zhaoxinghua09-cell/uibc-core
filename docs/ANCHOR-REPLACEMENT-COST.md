# What replacing the OTS anchor costs

This page records a cost, not a recommendation. No action is proposed here and none
should be read into it.

## The situation

`main` carries `docs/outsider-rerun-receipt.json.ots` anchored at Bitcoin block
979087 (landed as #744). This branch carries its own receipt, and therefore its own
`.ots`, anchored separately. The two proofs are for different files, so they cannot
both be "the" proof of one receipt.

When #734 merges, the file `docs/outsider-rerun-receipt.json` changes (new content
digest), which means:

- the `.ots` file on `main` no longer describes the receipt on `main`;
- the proof anchored at block 979087 is superseded, not merely stale: it remains a
  valid proof of an older byte sequence, and an invalid answer to "what is the
  current receipt?";
- a new stamp has to be produced for the merged receipt, and it needs a calendar
  upgrade before it is comparable in strength to a block.

## The costs, in the order they are paid

1. **A merge that looks destructive in one file.** The binary conflict on
   `docs/outsider-rerun-receipt.json.ots` is resolved by taking one side. Whichever
   side is taken, one anchor is dropped from the tip. This is why merge commit
   `b8947f68` says so in its message.
2. **A re-anchor window.** `ots stamp` produces a `pending_calendar` proof; it becomes
   block-attested after the next Bitcoin block that includes the calendar commitment,
   which is the order of an hour to a day, not minutes. During that window the receipt
   is weaker than what `main` had.
3. **A reading that must be re-taken.** Every document that quotes a block height or
   says "anchored at 979087" has to be regenerated, or it will describe an anchor that
   is no longer at the tip. `rebuild.py --stable` is what catches this; it cannot
   prevent it.
4. **A reviewer's question with no cheap answer.** "Which proof is authoritative?" has
   a different answer before and after the merge. The honest answer is a sentence
   about scope, not a green check.

## What this page deliberately leaves open

Whether to pay these costs is not decided here. The alternatives that exist —
merge and re-anchor, keep `main`'s anchor and re-stamp this branch's receipt to it, or
leave #734 unmerged — are not ranked on this page, because ranking them would be a
recommendation wearing a table's clothes.

## One command now prints the price, and still refuses to pay it

Round 31 paid cost 1 for real: merging `main` (`5f3c8734`) took `--ours` on
`docs/outsider-rerun-receipt.json.ots`, so `main`'s anchor is no longer at the tip of
this branch. The merge message says so. Nothing has been re-anchored.

```
make anchor-replan        # == tools/anchor_ots.py --plan
```

It reads the receipt and its proof offline and prints: the digest being anchored, the
attestations the proof actually carries, the status that follows from them
(`pending_calendar` or `bitcoin_attested`), the three waits, and the three commands a
person would type. **It submits nothing to any calendar and writes no file** - a command
that re-anchored on its own would replace "we have a proof of this moment" with "we have
a proof of some other moment" and say nothing about it.

The one thing it cannot do is make the wait shorter. Cost 2 is a block, not a check.

## The replaced proof is filed, not deleted

Round 32 hit the same choice again: `main` moved to `f12d43c3`, whose only change was
PR #747 - `docs/outsider-rerun-receipt.json.ots` upgraded to a bitcoin attestation at
block **979115**. Merging takes `--ours` on this branch's receipt, so that proof cannot
describe the receipt here.

Instead of dropping it, it is filed in `docs/anchor-history/` beside a record naming the
block, the sha256 of the proof file, the sha256 of the receipt bytes it commits to, and
the reason it is not the current proof. `tests/test_anchor_history.py` re-parses the
proof offline and checks all three against the record, so the archive cannot drift into
decoration.

The reason that matters: a proof commits to one receipt file's exact bytes. This branch's
receipt describes 3,802 files; the mainline one described 2,912. Carrying the proof across
would make `--verify` fail, and describing it as covering the newer receipt would be a
claim about a stamp nobody took. Deleting it would be worse - a block cannot be re-mined,
and a missing file cannot be told apart from a file that never existed.
