# Are we the best? No - and here is where the other side is ahead

**no - on the four axes that decide whether a stranger can check us, the nearest peer is ahead; on measurement axes we hold numbers they do not publish**

Peer probed today: **agent-action-capsule (AAC), Action State Group** 0.19.0 (read 2026-12-03, 25 releases, newest upload 2026-11-22T03:43:32). The rows below name who is ahead and the file that shows it; none of them can be improved by editing prose.

| axis | ours | nearest peer | verdict |
|---|---|---|---|
| spec standing | drafts/draft-zhao-uibc-evidence-chain-00.md in this repo, not submitted | draft-mih-scitt-agent-action-capsule, linked from its PyPI metadata | **behind** |
| independent third-party runs | 0 - every receipt in docs/ is same_operator_dry_run | 8 rows carrying a public record (ietf-wg-scitt/examples PR #3 merged 2026-06-26 into the IETF SCITT working group's own examples repo; counted from the snapshot in docs/peer-snapshots) | **behind** |
| public verifier a stranger can use | none - verification requires cloning this repo | https://verify.actionstate.ai | **behind** |
| verifier languages | 3 (Python, JavaScript, Go) - the third one ran on the two shipped bundle cases only | 4 released (Go 0.26.0, Python 0.19.0, Rust 0.15.0, TypeScript 0.17.1), one vector corpus | **behind** |
| the 4-item file-name ruler (CI / corpus / entry / sums) | 4/4 | ccs-vectors 4/4, the closest neighbours 1-3/4 | **tie** |
| conformance material shipped with the artifact | 5 vendored corpora, 6/6 positives + 60 negatives on the v1.4.0 slice, manifest-pinned | 1,952 cases in 55 sets, in neither the sdist nor the wheel | **ahead** |
| second implementation as a CI gate | yes - second-implementation job, 36/36 identical FAIL sets | no | **ahead** |
| hostile input / nesting ceiling | 512 levels, both implementations, refuses with S11 | 128 levels, refuses at parse time | **ahead** |
| mutation of admitted input (false-positive direction) | 48/48 signature-neutral forms admitted, 0 false positives, one real defect found and fixed | no counterpart measured | **unmeasured** |
| external time proof | RFC 3161 token verified in both implementations, 7/7 red-team on the token verifier | SCITT transparency log via an anchor client and witness records | **not ranked** |

Counts: ahead 3, behind 4, not ranked 1, tie 1, unmeasured 1.

## Why each row is a row

- **spec standing** - a draft inside a repository is a proposal to whoever reads the repo; a datatracker draft is a proposal to a working group, and it is the one that can be cited by strangers _(evidence: `docs/competitor-readings/aac-20261203.json`)_
- **independent third-party runs** - this is the axis our own evidence rules say cannot be self-issued; the peer has nine and we have none _(evidence: `docs/competitor-readings/aac-20261203.json + docs/OUTSIDER-BOARD.html`)_
- **public verifier a stranger can use** - a URL is a smaller request than a clone; the absence is a friction we chose and never named _(evidence: `docs/COMPETITOR-FACTS.json`)_
- **verifier languages** - a second language that disagrees with the first is the cheapest proof that the spec rather than the code carries the decision; four is more coverage, not more proof _(evidence: `docs/verifier-languages.json + docs/COMPETITORS.md`)_
- **conformance material shipped with the artifact** - more cases they cannot ship is a different thing from fewer cases a stranger can rebuild; the row compares what lands on the reader's disk _(evidence: `docs/ccs-v140-receipts-crossrun.json`)_
- **second implementation as a CI gate** - a gate that fails when two implementations disagree is a claim that survives contact with a stranger's build _(evidence: `docs/COMPETITOR-GATE-PARITY.md`)_
- **mutation of admitted input (false-positive direction)** - saying 'ahead' here would be scoring an empty field; nobody in the 41-repo sweep ships this direction _(evidence: `docs/ccs-v140-mutation.json`)_
- **hostile input / nesting ceiling** - a ceiling four times lower is a parser that gives up earlier; it is not a weaker verifier, so the row is a number, not a victory _(evidence: `docs/COMPETITORS.md`)_
- **external time proof** - a timestamp and a transparency log answer different questions; ranking them would need a question neither ships _(evidence: `docs/COMPETITORS.md`)_
- **the 4-item file-name ruler (CI / corpus / entry / sums)** - this ruler was written here and measures findability, not quality; a 4/4 on it is the smallest possible kind of lead _(evidence: `docs/competitor-readings/20261203-scores.json`)_

## What changed in the peer since the frozen table

- 0.17.0 -> 0.19.0, 23 -> 25 releases, newest upload 2026-11-22 (the frozen table said 0.17.0 on 2026-11-18)
- annotates its own PyPI metadata with the IETF draft it answers to, so the draft link is not a claim on a page - it travels with `pip install`

## What was not read

- its vectors/ directory (1,952 cases in 55 sets) - GitHub API answered 403 from this host, so nothing about its current content is claimed
- its test counts, nesting ceiling and RFC 3161 behaviour - unchanged from the 2026-11-18 measurement and not re-probed today

## Ours, as numbers

- test functions: 3723
- verifier languages: python, javascript, go
- vendored corpora: agent-receipts-v0.1 (25 files), ccs-canonicalization-v1 (20 files), ccs-detached-sig-v1 (9 files), ccs-mustfail-v1 (35 files), ccs-v140-conformance (516 files)
- v1.4.0 slice: positives 6/6, negatives 60/60
- mutation direction: 48/48 admitted, 0 false positives
- counted by the formula, recomputed from the receipts and the two logs: **0** (reading claims 0, disagreements 0) - agrees_with_the_formula
- two doors, two numbers: pull request **0**, mail **0**. They are never added; the mail number is a claim that nothing outside us places in time.
- independent third-party runs: **0** (self-run receipts: 1; board says: nothing on the board; the receipt names the machine and the environment but not the operator, so a stranger cannot read 'self-run' off it - the zero is our own rule, and this gap is real; receipt slot: open, 0 self-declared)
- receipt challenges: 2 issued, 0 spent (`791c4c636be15045` open), one counted run per challenge per case - a value nobody issued, a copy typed out of the template, or a second copy of a receipt already counted, is refused

The rule this page is built on: an axis where the peer is ahead is listed first and never softened; 'unmeasured' is not a win; a ruler written here is labelled as one

