# The open chair for an independent run

The bundle makes a stranger's run possible. This is where the receipt lands, and what happens when it does.

**Chair empty: 0 receipts accepted.** That is the honest state, not a placeholder we intend to fill ourselves.

## What a receipt has to carry to be counted

1. `schema` = `uibc-outsider-receipt/1`.
2. A runner: `runner.name` set, `runner.attestation` = `self-declared`. An `unidentified` runner or one of our own dry-run labels is refused.
3. A case we shipped (`01-allow` or `04-tampered`) and a verdict that agrees with that case's `expected.json`.
4. `bundle.manifest_sha256` equal to the manifest of this bundle version (7af8e6ea52efea4f). `verify.py` writes it; a receipt made against an older or edited bundle is refused.

## What acceptance means, and what it does not

Means: the receipt has the shape we asked for, agrees with the case it names, and names the bundle version it was made against.

Does not mean: that we verified who ran it, or that a command actually ran - the manifest digest is public, so a receipt that copies our selfcheck output would also pass.

## The limit

A stranger who wants the chair filled has to send a file. Nothing in this repository can make that happen, and a receipt we wrote ourselves is refused by the rules above rather than counted.
