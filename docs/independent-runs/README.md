# Send back your run

One file goes here, one per run: the receipt your own `verify.py` wrote.

    cp /path/to/allow-receipt.json docs/independent-runs/<your-name>-01-allow.json

Rules the slot applies on arrival:

1. `schema` must be `uibc-outsider-receipt/1`.
2. `runner.name` must be filled in and `runner.attestation` must be `self-declared`.
   A receipt marked `unidentified`, or one of our own `same_operator_dry_run`
   labels, is refused rather than counted.
3. The case must be one we shipped (`01-allow` or `04-tampered`) and the verdict
   must agree with that case's `expected.json`.
4. `bundle.manifest_sha256` must match this bundle version's manifest. `verify.py`
   writes it for you; a receipt made against an older or edited bundle is refused.

Accepted means the shape is right, the verdict agrees, and the receipt is pinned
to this bundle version. It does **not** mean we
verified who you are. Every receipt here is self-declared, and the count is
published as `accepted_self_declared`.

Copy `TEMPLATE.json` as a starting point - it is never counted.
