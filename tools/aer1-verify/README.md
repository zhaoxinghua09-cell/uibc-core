# AER-1 verification kit (self-run, not a conformance claim)

Seven offline scripts that judge the published AER-1 v1.6.1 corpus with the Python
standard library only. No network access, no third-party packages, no vendored code.

## What it does

| script | layer |
|---|---|
| `aer1_verify.py` | v1, canonical bytes + commitment only (kept for comparison) |
| `aer1_verify_v2.py` | receipt layer, nine field rules |
| `aer1_chain.py` | hash chain, §7.1/7.2, both constructions |
| `aer1_merkle.py` | Merkle root `receipt-id-v0` and workflow `seq-output-v1` |
| `aer1_misc.py` | Unicode commitments (§4) and chain commitment (§7.3) |
| `aer1_idanchor.py` | id binding (§3/§5) and anchoring (§9) |
| `aer1_extra7.py` | `anchored/` receipts and `invalid-profile/` |

## How to run

```
python aer1_verify_v2.py <corpus-dir>
python aer1_chain.py     <corpus-dir>
python aer1_merkle.py    <corpus-dir>
python aer1_misc.py      <corpus-dir>
python aer1_idanchor.py  <corpus-dir>
python aer1_extra7.py    <corpus-dir>
```

`<corpus-dir>` is the unpacked v1.6.1 kit. Fetch it from
`https://zambo.dev/aer1/corpus.json` and verify every file's sha256 against the
index before trusting a single result — the scripts assume you did.

## Current result

143 of 143 vectors entered: 142 agree with the published expectation, 1 is recorded
as GAP.

| group | result |
|---|---|
| receipts, valid | 21 / 21 |
| receipts, invalid | 36 / 36 |
| chain, both constructions | 35 / 35 |
| Merkle `receipt-id-v0` | 9 / 9 |
| workflow Merkle `seq-output-v1` | 8 / 8 |
| Unicode commitments | 5 / 5 |
| chain commitment | 8 / 8 |
| id binding | 6 / 6 |
| anchoring | 8 / 8 |
| `anchored/` receipts | 6 / 6 |
| `invalid-profile/` | 0 / 1 — GAP |

The GAP is `invalid-profile/missing-inputs.json`: a receipt declaring
`tool.name = live_price` with no `inputs` member is expected to be invalid, and we
could not locate the clause this rests on in the draft body. We do not encode a rule
we cannot cite.

## What this is not

- Not a conformance claim. Passing here means the code agrees with the vectors shipped
  with it.
- Not independent verification. Same operator wrote the scripts and ran them; the
  corpus is the author's. A third party running these scripts would produce the first
  genuinely independent result, and we would rather that number come from someone
  else.
- Not a security review. No fuzzing, no adversarial corpus beyond what was published.

## Known limits

- Anchoring is judged structurally. Two vectors that require fetching `evidence_url`
  and recomputing the evidence digest are not fetched; the kit does not make network
  calls by design.
- `invalid-profile/` is judged with the receipt-layer rules only, which is why the
  GAP shows up as a pass rather than a fail. That asymmetry is reported, not hidden.
- Timestamps are checked for shape and calendar validity, not against a trusted clock.

## Licence

Apache-2.0, matching `uibc-core`. Each file carries an SPDX header.
