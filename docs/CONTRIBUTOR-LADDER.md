# Contributor ladder — eight rungs, in the order they are climbable

> Language of this page: **en** (authoritative). 中文版：`docs/CONTRIBUTOR-LADDER.zh-CN.md`。
>
> The point of a ladder is that the first rung does not require understanding the
> protocol. If rung 1 needed a mentor, the ladder would just be a longer entrance exam.

| # | rung | what you do | what you need | credit |
|---|---|---|---|---|
| 1 | Translation | Fix a sentence; file an ambiguity | One language | `TRANSLATORS.md` row + the PR |
| 2 | Test cases | Add a case to the example dataset or the tamper corpus | No protocol knowledge beyond "this should be rejected" | Named case in `examples/dataset/` or the corpus |
| 3 | Bug reports | Report a wrong verdict with the input | A reproducer | Issue is the credit |
| 4 | Compatibility testing | Run the vectors with your own implementation | Your implementation | Row in `INTEROP-REGISTRY.md` |
| 5 | Independent implementation | Implement the spec without our code | The spec alone | Listed in `docs/SECOND-IMPLEMENTATION.md` |
| 6 | Security research | Break it responsibly | `SECURITY.md` | Advisory credit, or anonymity if you prefer |
| 7 | Specification proposals | Change the protocol | A draft with a rejected alternative | `proposals/` entry with your name |
| 8 | Working group | Maintain a part of it | A track record on rungs 1–7 | `ROLES.md` entry |

## What each rung actually gives you

Rungs 1–3 give a recorded contribution with your name on it, in the repository history,
which is the only credit that survives a change of maintainer. Rungs 4–5 give
interoperability evidence — yours, not ours; you can point at it in your own work.
Rungs 6–8 give standing, and standing is revocable: see `GOVERNANCE.md`.

Nobody has climbed rungs 4–8 from outside. Rung 1–3 have no external climbers either.
The ladder exists so the first step is small enough to take, not because anyone has
taken it.

## The rule that keeps the ladder honest

A rung is not awarded for effort. Rung 4 requires a registry row that a reader can
check; rung 5 requires an implementation that replays the vectors without our code;
rung 6 requires an advisory that names a real defect. If we cannot point at the
artefact, the rung has not been climbed, and the count above stays at zero.