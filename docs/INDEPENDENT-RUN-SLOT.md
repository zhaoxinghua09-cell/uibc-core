# The open chair for an independent run

The bundle makes a stranger's run possible. This is where the receipt lands, and what happens when it does.

**Chair empty: 0 receipts accepted.** That is the honest state, not a placeholder we intend to fill ourselves.

## What a receipt has to carry to be counted

1. `schema` = `uibc-outsider-receipt/1`.
2. A runner: `runner.name` set, `runner.attestation` = `self-declared`. An `unidentified` runner or one of our own dry-run labels is refused.
3. A case we shipped (`01-allow` or `04-tampered`) and a verdict that agrees with that case's `expected.json`.
4. `bundle.manifest_sha256` equal to the manifest of this bundle version (a5d1f0b1bfc881f3). `verify.py` writes it; a receipt made against an older or edited bundle is refused.
5. `challenge.sha256` must be one that was **issued** - it has to appear in `docs/independent-run-challenges.json` (the bundle's own is `791c4c636be15045`) - and `challenge.nonce` must be the value derived for that case. A value nobody issued has nothing to match, so a receipt typed out of `TEMPLATE.json`, or one that never opened the bundle, is refused here.
6. One counted run per challenge per case. A second copy of a receipt already counted is refused, and the ledger then says which challenges were spent: 2 issued, 0 spent, 2 never spent.
7. `runner.run_at_utc` in `%Y-%m-%dT%H:%M:%SZ`, and not earlier than the date its challenge was issued. A receipt that cannot say when it ran, or that claims to have run before the value it echoes existed, is refused. When a real receipt arrives the slot also records how long after issuance it came - a run three seconds after an issue and a run a week after it read differently, and the reading keeps both numbers.

## What acceptance means, and what it does not

Means: the receipt names the bundle version it was made against, echoes a challenge that appears in the ledger (issued before the run, and not already spent on that case), says when it ran and that time is not earlier than the issuance, and agrees with the case it names.

Does not mean: that we verified who ran it, or that a command actually ran - the manifest digest and every issued challenge are public, so a receipt that reads the bundle without executing it can still pass. Copies that never read a bundle, values nobody issued, and second copies of a receipt already counted, are refused.

## The limit

A stranger who wants the chair filled has to send a file. Nothing in this repository can make that happen, and a receipt we wrote ourselves is refused by the rules above rather than counted. The challenge narrows what a copy can look like; it cannot make a person run the checker.
