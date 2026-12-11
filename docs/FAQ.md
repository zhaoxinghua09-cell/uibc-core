# FAQ and troubleshooting

> Language of this page: **en** (authoritative). 中文版：`docs/FAQ.zh-CN.md`。
>
> Every answer here came from a real run on a real machine. Where the honest answer
> is "we have not tested that", it says so.

## First run

**Do I need an account, a key, a network or Docker?**
No. `python -m uibc_core.cli demo` runs with CPython only — no site-packages, no
sockets. The gate proves this by running it with `-S` and with `connect()` refusing.

**What is the shortest path to a verdict?**
The demo prints one. To make your own:
`init` → `register` → `evidence` → `keygen` → `submit` → `verify`. Six commands,
one machine, nothing installed.

**Which Python?**
3.10 or newer. The core imports only the standard library; the `verify` extra adds
`cryptography`, `asn1crypto`, `securesystemslib` for the paths that need them.

## Verdicts

**The package verifies `INCONCLUSIVE`. Is that a bug?**
Usually not. `INCONCLUSIVE` means a check could not complete — a missing evidence
file, an unusable key, an unmet precondition. It is not a soft `PASS`. If your
package is complete and it still says `INCONCLUSIVE`, that is a bug: open an issue
with the package.

**I edited an evidence file and the verdict is still `PASS`.**
Then the file you edited is not the one the manifest covers, or you are verifying a
different directory. Compare `verify` output for both paths before reporting.

**Why three values instead of true/false?**
Because "we did not check" and "we checked and it failed" are different facts, and
merging them into one is how an unverified claim becomes a green checkmark.

## Installation

**`pip install .` fails offline with "Cannot import setuptools.build_meta".**
Expected on an air-gapped host: building from source needs a build backend, which
may not be installed. Two ways out: use a pre-built wheel from a local directory
(`pip install --no-index ./uibc_core-*.whl`), or skip installing — the CLI runs
from the source tree with `python -m uibc_core.cli`. We record this as a real gap:
install-from-source offline is not proven here.

**Does the toolkit phone home?**
No. There is no telemetry, no update check, and no network call on the core path.
The only outbound code lives in tools that fetch references and are not part of
verification.

## Docker

**Can I use the Dockerfile?**
There is one at `docker/Dockerfile`, with a digest-pinned base and a non-root user.
**It has never been built by us on a machine with a docker daemon** — see the
accessibility report. Treat it as unverified until you build it and tell us.

## Translations

**The Chinese page is shorter than the English one. Is it wrong?**
It is declared a *summary*, not a translation, in `governance/i18n/pages.json`.
Summaries are allowed to be incomplete; they are not allowed to be presented as
complete. If a summary states something the English page contradicts, that is a
defect — file a translation ambiguity.

**I found a sentence that could mean two things.**
Use the *Translation ambiguity* template. Ambiguity is a protocol issue, not a
style issue: two readers will build two things.

## Contributing

**What can I do without understanding the protocol?**
Rung 1 and 2 of `docs/CONTRIBUTOR-LADDER.md`: fix a sentence, or add a dataset case
that must be rejected. Both need no cryptography.

**Will my name stay on it?**
Yes, in the repository history, and in the file the rung names. That is the only
credit that survives a maintainer change.

## When something is actually broken

Never a silent fix. A wrong verdict is a security-adjacent defect: see `SECURITY.md`
for the private channel, and `docs/ABSENCE.md` for what we do *not* claim to detect.