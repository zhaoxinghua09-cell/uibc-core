# Three checkers, two cases

The Go checker reads the same four files as the Python one and makes its own verdict.

| case | Go verdict | Python verdict | expected |
|---|---|---|---|
| `01-allow` | `valid` | `valid` | `valid` |
| `04-tampered` | `invalid` | `invalid` | `invalid` |

Agreement with Python: **yes**. Agreement with `expected.json`: **yes**.

## The limit, stated in the checker too

the Go checker handles integers only; anything else it refuses rather than guesses. The two shipped receipts write integral values as floats (`1750089600.0`); the Go checker renders those as integers, the same rule the Python one applies, and refuses a non-integral number instead of rounding it.

## What three languages do not buy

three checkers that agree on two cases are one measurement repeated in three languages, not three independent confirmations of the format's behaviour on the whole corpus.
