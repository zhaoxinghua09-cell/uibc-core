# Does the bundle's receipt actually reach the chair?

Unpack the shipped zip, run `verify.py` as the invite says, take the file that comes out, hand it to the slot validator. That is the whole experiment, and it is run here as a subprocess rather than argued.

| case | exit code | verdict | agrees | slot |
|---|---|---|---|---|
| `01-allow` | 0 | `valid` | yes | accepted_self_declared |
| `04-tampered` | 0 | `invalid` | yes | accepted_self_declared |

## The two refusals that keep the chair honest

- The same valid receipt relabelled `same_operator_dry_run`: **refused** - the receipt does not name who ran it (name='Loop Check (us)', attestation='same_operator_dry_run')
- The same receipt with nobody's name on it: **refused** - the receipt does not name who ran it (name='unidentified', attestation='unidentified')

## The hole we measured instead of asserting

- the receipt's fields copied out by hand, nothing run -> **refused**.
  - refused because: the receipt echoes a challenge that was never issued (challenge.sha256=None) - the ledger at docs/independent-run-challenges.json has no such digest.
- a copy that never opened the bundle has no challenge to echo, so it is refused; acceptance is still a shape judgement, not proof that a command executed.

- the same hand-typed receipt, this time reading CHALLENGE.json out of the unpacked bundle, echoing the nonce it derives, and claiming a time one second after the issue -> **accepted**. the challenge and its date are public, so a fabricator who reads the bundle can satisfy both. This is the boundary that remains, measured rather than argued away: the time rule stops a receipt dated before the issue, not one dated right after it.

- the bundle's own accepted receipt, with its run time moved to before the issue -> **refused**.
  - refused because: the receipt says it ran at <utc>, before challenge 'bundle' was issued at <utc> - a run cannot precede the value it echoes.
  - a run cannot precede the value it echoes; a receipt that says it ran before the challenge existed is refused, which is the one thing a timestamp can settle by itself.

- the same accepted receipt written into the slot twice -> **1 counted**, the second copy refused.

- the same hand-typed receipt carrying a well-formed challenge whose digest was never issued -> **refused**. the value has to appear in the ledger of issued challenges; a shape that looks right is not enough.

- the same accepted receipt, its arrival recorded once inside the pull request window and once with no pull request at all -> bracketed **True**, counted as independent **True**; without a window **False**. a run counts when something outside this repository places it in time; a receipt with no window is accepted as a claim and recorded as unbracketed rather than added to the count.

- a correct receipt, recorded as having landed before the run it claims -> **refused**.
  - refused because: the receipt says it ran at <utc>, after it landed here at <utc> - a run cannot happen after the file about it arrived.
  - the merge is the second clock: a receipt cannot claim a run later than the date it was recorded as arriving, which is the one lie a runner cannot fix by editing their own file.

- the same case, once with the challenge inside the bundle and once with CHALLENGE-invite-1.json passed by --challenge -> invitation **accepted** (`CHALLENGE-invite-1.json`), both side by side **2 counted**. two people can be invited at once without sharing a value: each challenge buys its own counted run, and the ledger says which ones were spent.
- the invitation's run written into the slot twice -> **1 counted**.

## What this does and does not establish

The bundle's own output fed to the slot, run by us. It shows the two halves fit together; it is not a stranger's run and does not move independent_party_runs.

Either refusal turning into an acceptance is the failure this page exists to catch: a machine of ours could then fill the chair by editing one string, and the zero on the standing page would stop meaning anything.
