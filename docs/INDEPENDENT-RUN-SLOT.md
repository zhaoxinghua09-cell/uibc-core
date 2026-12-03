# The open chair for an independent run

The bundle makes a stranger's run possible. This is where the receipt lands, and what happens when it does.

**Chair empty: 0 receipts accepted.** That is the honest state, not a placeholder we intend to fill ourselves.

## What a receipt has to carry to be counted

1. `schema` = `uibc-outsider-receipt/1`.
2. A runner: `runner.name` set, `runner.attestation` = `self-declared`. An `unidentified` runner or one of our own dry-run labels is refused.
3. A case we shipped (`01-allow` or `04-tampered`) and a verdict that agrees with that case's `expected.json`.
4. `bundle.manifest_sha256` equal to the manifest of this bundle version (63b7d15317c0584e). `verify.py` writes it; a receipt made against an older or edited bundle is refused.
5. `challenge.sha256` equal to the open challenge (791c4c636be15045), and `challenge.nonce` equal to the one issued for that case. The challenge existed before the run, so a receipt copied out of `TEMPLATE.json` - or one that never opened the bundle - has no value to put here.
6. One receipt per challenge per case. A second copy of a receipt already counted is refused; stacking copies does not add runs.

## What acceptance means, and what it does not

Means: the receipt names the bundle version it was made against, echoes the challenge that was issued before the run, and agrees with the case it names.

Does not mean: that we verified who ran it, or that a command actually ran - the manifest digest and the challenge are both public, so a receipt that reads the bundle without executing it can still pass. Copies that never read the bundle, and second copies of a receipt already counted, are refused.

## The limit

A stranger who wants the chair filled has to send a file. Nothing in this repository can make that happen, and a receipt we wrote ourselves is refused by the rules above rather than counted. The challenge narrows what a copy can look like; it cannot make a person run the checker.
