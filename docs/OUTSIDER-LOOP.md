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
  - refused because: the receipt does not echo the open challenge (challenge.sha256=None, open challenge='791c4c636be15045').
- a copy that never opened the bundle has no challenge to echo, so it is refused; acceptance is still a shape judgement, not proof that a command executed.

- the same hand-typed receipt, this time reading CHALLENGE.json out of the unpacked bundle and echoing the nonce it derives -> **accepted**. the challenge is public, so a fabricator who reads the bundle can still satisfy it. This is the boundary that remains, measured rather than argued away.

- the same accepted receipt written into the slot twice -> **1 counted**, the second copy refused.

## What this does and does not establish

The bundle's own output fed to the slot, run by us. It shows the two halves fit together; it is not a stranger's run and does not move independent_party_runs.

Either refusal turning into an acceptance is the failure this page exists to catch: a machine of ours could then fill the chair by editing one string, and the zero on the standing page would stop meaning anything.
