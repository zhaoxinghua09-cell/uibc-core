# Check one of our receipts yourself

This bundle has no dependency on uibc-core. It ships two cases - one that should
pass, one that should fail - plus the checker, and you can read every line of it.

    python -m pip install -r requirements.txt
    python verify.py --case cases/01-allow --out allow-receipt.json \
        --runner-name "Your Name" --runner-org "Your Org"
    python verify.py --case cases/04-tampered --out tampered-receipt.json \
        --runner-name "Your Name" --runner-org "Your Org"

Expected: `01-allow` prints `valid`, `04-tampered` prints `invalid`, and each
receipt records who ran it and which bundle version it was made against
(`bundle.manifest_sha256`). If your verdicts differ from the two `expected.json`
files beside each case, that is a finding - send the receipt back.

Every receipt also echoes the challenge that ships as `CHALLENGE.json` beside the
checker (`challenge.sha256`, plus `challenge.nonce` derived per case). If you were
sent a `CHALLENGE-<id>.json` with your invitation, pass it instead:

    python verify.py --case cases/01-allow --out allow-receipt.json --challenge CHALLENGE-<id>.json ...

It is public - see it as a serial number issued before your run, not as proof of
execution: it tells the place your receipt lands that the value existed before the
run and was not typed out of a template.

What is checked: JCS canonicalisation of the receipt, the SHA-256 of the signing
input, and the Ed25519 signature over it. What is **not** checked: the receipt's
own declared digests over its request/response side files, which this bundle does
not ship. That is deliberate - a bundle that claims to check everything would need
the whole corpus.
