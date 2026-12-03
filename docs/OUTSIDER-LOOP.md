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

- the receipt's fields copied out by hand, nothing run -> **accepted**.
- the slot cannot tell a run from a transcription; acceptance is a shape judgement, not proof that a command executed.

## What this does and does not establish

The bundle's own output fed to the slot, run by us. It shows the two halves fit together; it is not a stranger's run and does not move independent_party_runs.

Either refusal turning into an acceptance is the failure this page exists to catch: a machine of ours could then fill the chair by editing one string, and the zero on the standing page would stop meaning anything.
