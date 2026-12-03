<!-- SPDX-License-Identifier: Apache-2.0 -->
# One command, twenty minutes, no trust in us required

**Who this is for.** Anyone willing to run a checker they can read, on a receipt
they did not write, and say what it printed.

**What we ask.** Take `docs/outsider-bundle.zip`, unpack it, run:

    python -m pip install -r requirements.txt
    python verify.py --case cases/01-allow  --out allow-receipt.json \
        --runner-name "Your Name" --runner-org "Your Org"
    python verify.py --case cases/04-tampered --out tampered-receipt.json \
        --runner-name "Your Name" --runner-org "Your Org"

You should see `valid` then `invalid`. If you see anything else, that mismatch is
worth more to us than agreement - send it either way.

**If you were sent a challenge file.** An invitation may arrive with
`CHALLENGE-<id>.json` attached instead of relying on the one inside the zip. Pass it
on both commands:

    python verify.py --case cases/01-allow --out allow-receipt.json \
        --runner-name "Your Name" --runner-org "Your Org" --challenge CHALLENGE-<id>.json

The value is public; what it fixes is that it existed before your run. Each issued
challenge buys one counted run per case, so two invitations never share a value - see
`docs/CHALLENGE-LEDGER.md` for which ones were issued and which have been spent.

**What we ask you not to do.** Do not endorse us, do not sign a statement about
compliance, do not adopt the format. One command's output and the receipt naming
you as its runner is the whole ask.

## Why the bundle can be checked without our package

`verify.py` inside the zip imports nothing from this repository. It reimplements
JCS canonicalisation, SHA-256 and Ed25519 verification from the Python standard
library plus one declared dependency (`cryptography`). What it checks is the
receipt's canonical form against the shipped signing input, the digest of those
bytes, and the signature over them. What it does not check - the declared digests
over request and response side files - needs the full corpus, and the bundle says
so in its README instead of implying coverage it does not have.

## How to send it back

Put your receipt in `docs/independent-runs/<your-name>-<case>.json` in a pull
request, or mail it. The slot validator accepts a receipt only if it carries your
runner name, declares `attestation: self-declared`, names a case we shipped, agrees
within that case's `expected.json`, names the bundle version it was made against
(`bundle.manifest_sha256`), and echoes a challenge that appears in
`docs/independent-run-challenges.json` (`challenge.sha256` with the nonce derived for
that case; one counted run per challenge per case), says when it ran
(`runner.run_at_utc`, written by `verify.py`, and not earlier than the date the
challenge was issued, and not later than the date the file was recorded as having
landed here - see `docs/ARRIVALS.md`), and agrees with the case's verdict. It refuses
receipts produced by our own dry runs, values nobody issued, copies typed out of the
template, receipts dated before their challenge existed, a receipt that claims a run
later than the day it landed, and second copies of a receipt already counted. When a
receipt is counted, the slot records two waits: how long after the issue it was run,
and how long after the run it arrived. The second one is written by whoever merges
your file, not by the file itself, so a runner cannot shorten it by editing their own
receipt.

Accepted means the shape is right and the verdict agrees. **It does not mean we
verified who you are.** Everything in that directory is published as
`accepted_self_declared`, and the standing page keeps saying
`independent_party_runs` only once a person - not a file we wrote - fills the chair.

## What you get for the twenty minutes

Nothing to buy, nothing to adopt: your name attached to a verdict about a receipt
you checked yourself, and a line in our standing page that used to read zero.
