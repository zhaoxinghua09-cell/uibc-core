# Pushing this branch from a machine that holds the credential

The branch is pushed from a second machine, not from the one that builds it: the build
host has no credential, and the host that has the credential keeps a bare staging copy.
Between them sits a bundle, because the two machines do not share a filesystem.

This page records the exact sequence, because on 2026-12-08 the sequence was run once
with one wrong word in it and the remote branch was replaced by the wrong commit for
about ninety seconds.

## The sequence

```
# 1. on the build host: a bundle of the range, headed by the ref, not just the sha
git bundle create /tmp/out.bundle --branches --not <remote-tip>     # or: <remote-tip>..HEAD
sha256sum /tmp/out.bundle                                            # record the first 16

# 2. move it across and check the hash on the far side before trusting it
#    (the two machines are not the same computer; an unverified copy is not the same file)

# 3. on the credential host: fetch the bundle's HEAD into the *named* branch
git fetch out.bundle 'HEAD:refs/heads/<branch>' --force

# 4. read the ref back, and push the REF - never `HEAD:`
git rev-parse refs/heads/<branch>
git push --force-with-lease=refs/heads/<branch>:<the 40-character sha the remote has now> \
         origin refs/heads/<branch>:refs/heads/<branch>
```

## The two mistakes this page exists for

**`HEAD` is the checkout, not the fetch.** In step 3 the branch was fetched correctly and
`rev-parse refs/heads/<branch>` printed the right commit. Step 4 then pushed `HEAD:...`,
and `HEAD` in that staging copy was a *different* branch left behind by an earlier task -
so the push reported a forced update and moved the remote branch to a commit that had
nothing to do with this round. The lease held, because the lease was correct; only the
source of the push was wrong.

The fix is that the source of a push is a *ref*, written out in full on both sides.
`HEAD` is a name that changes meaning with whoever last checked out something.

**The lease value is the remote's sha, not ours.** A lease written from memory produced
three `stale info` replies on an earlier round. Read it first:

```
git ls-remote origin refs/heads/<branch>
```

## Step 5: the network is not a fact either

On 2026-12-08 the push failed four times with nothing wrong with the branch. The name
`github.com` pointed at an address that timed out; a pinned address worked; the working
pinned address changed twice inside twenty minutes; and `api.github.com` — used only to
read CI back — had a *different* working address again. Nothing about this is stable
enough to write into a config file.

- **Probe with the client that will push.** `git ls-remote` is the probe. `curl` answered
  200 for an address that git could not open at all, so a probe made with a different
  client is not a probe — it is a second opinion about a different question.
- **Pin per call, not per machine.** `git -c http.curloptResolve=github.com:443:<ip> ...`
  keeps the pin inside the one command that needs it. A global pin outlives the trouble
  and misleads the next round.
- **Bound the retry, and re-read before each attempt.** Rotate over a short list of
  addresses; stop at the first call that is not `fatal`; after every failure re-read the
  remote sha with `ls-remote` before writing the lease again. A failed push usually moved
  nothing — "usually" is why you read.

## What this page does not cover

Credentials. Where the token lives, how it is fetched, and how it is passed to git are
deliberately not here; this file is in the repository and the repository is public.

`tests/test_push_runbook.py` holds four things on this page: the push spells both sides
as `refs/heads/...`, the page says out loud that `HEAD` is the checkout rather than the
fetch, the lease is described as the remote's sha, and step 5 keeps the three rules the
network taught — probe with the pushing client, pin per call, bounded retry that re-reads.

## Step 0: ask which layer is stopping it, before asking anyone

Five delivery notes in a row carried the same sentence — "push failed, seventeen commits
ahead" — and each one retyped it from memory. A sentence retyped from memory is not a
reading, and it cannot be checked by anyone else. So the preflight is now a command:

```
python tools/push_readiness.py                 # text, one fact per line
python tools/push_readiness.py --json          # the same facts as a document
```

It reads four things and never writes any: the remote's url, the remote's head for the
branch (`git ls-remote`, which needs no credential), the local head, and whether a
credential exists at all — an env token, a store file, and what `git credential fill`
actually answers, kept as three separate facts because they disagree in practice. If a
credential exists it then asks `tools/pre_push_gate.py` for the account verdict, rather
than re-deriving the account from a second place.

Two rules make the answer usable:

- **`unknown` never counts as `ready`.** A machine that cannot reach the remote, or cannot
  learn whose credential it holds, is not a machine that may push. Every unknown becomes
  a named reason in `blocked_by` — `remote_url_unreadable`, `remote_unreachable`,
  `no_credential`, `account_mismatch` — so the next round quotes a name.
- **The tool never pushes.** The tests inspect every recorded command and fail if `git`
  is ever called with `push`.

One exception, stated instead of hidden: how many commits we are ahead is **advisory**. The
lease needs the remote's sha, and `ls-remote` supplies that sha without any objects; a
clone that cannot count is still a clone that can push. `ahead` says `unknown` and why.

The reading this round wrote down, on a build host with no credential
(`docs/push-readiness-20261211.json`, exit code 3). One thing the file cannot say about
itself: **a reading cannot quote the commit that carries it.** `local_head` and `ahead`
move with every commit after the file is written - on this round alone `ahead` read 17 at
`ece393b`, then 20 after the first reseal, then 22. So the two numbers here are what they
were when the file was taken, and the file undercounts by however many commits follow it.
What travels intact is the shape and the reasons - `verdict`, `blocked_by`, `credential`,
`gates` - and that is why they, not the counters, are what the next round should quote:

```
schema=uibc-push-readiness/1  branch=feat/verifiable-by-a-stranger-r2
local_head:  ece393bca3b3a5fb2d7baa502063c760c9bbe8ed
remote_head: 127433cf5ca6bc110e476f36facc615a6975d2be (present)
ahead:       17
credential:  absent  env_token=-  store_file=False  fill=False  helper=-
account:     absent
gates:       gate_tool=present  hook=absent
VERDICT: blocked  blocked_by=no_credential
```

Two things in that block are worth saying out loud. The remote head was readable without
any credential — so "we cannot push" and "we cannot see the remote" are different facts,
and this machine only has the first. And **`hook=absent`**: a fresh clone has no
`.git/hooks/pre-push`, because git does not copy hooks. On this host the account gate
therefore exists only on the `push_safe.py` path; a bare `git push` is not gated at all
here, which is the situation `push_safe.py` was written for in the first place.

## Reading the reading back

A dated report is worth as much as what a stranger can do with it. One command does the
only thing a stranger can do without a credential:

```
python tools/push_readiness.py --check docs/push-readiness-20261211.json
```

It answers two questions and refuses to answer a third. **Is this document consistent with
itself?** A `ready` verdict that also names a blocked reason, or a `no_credential` that
carries a credential in the same file, is refused rather than read - the same rule as
"pending is never written as verified", applied to a file instead of an anchor. A key that
is missing or extra is also a refusal, because the next round cannot look up a field that
is not there. **What moved?** Every field that differs is put in one of two boxes:
`drift_by_design` for the local head and the ahead count (the two the file cannot record
about itself), `liable_to_change` for verdict, credential, gates and the remote head -
facts that are allowed to differ tomorrow. Only a difference in the branch or an
inconsistency is a refusal; a state that moved is not a lie.

The run below is from the `/1` era, on an earlier pass of the round. The two counters in
it are what they were at that moment - `ahead` read 20 in the file and 24 in the tree, then
27, then 29 after later reseals. Quoting them as "now" would repeat the mistake this file
was written to end:

```
schema       uibc-push-readiness/1 -> uibc-push-readiness/1   [same]
branch       feat/verifiable-by-a-stranger-r2 -> ...          [same]
verdict      blocked -> blocked                               [same]
blocked_by   no_credential -> no_credential                   [same]
local_head   sha=10b12e2c... -> sha=b4e39937...               [drift_by_design]
remote_head  sha=127433cf... -> sha=127433cf...               [same]
ahead        commits=20 -> commits=24                         [drift_by_design]
credential   state=absent -> state=absent                     [same]
account      state=absent -> state=absent                     [same]
gates        gate_tool=present hook=absent -> same            [same]
READING HOLDS: 8 field(s) agree, 2 moved (local_head, ahead), 2 drift by design
```

## The one reason that had nothing beside it

Round 85 ended with an admission: `remote_url_unreadable` was in the vocabulary, but the
report recorded the remote's *head*, not its *url*, so that reason could never be tested
against the document that named it - a rule that was true because nothing could make it
false. Schema `/2` records `remote_url` for exactly that reason, and the rule is now one a
file can fail:

- a `/2` file whose `blocked_by` says `remote_url_unreadable` while `remote_url.state` is
  `present` is **refused**;
- a `/2` file with no `remote_url` key at all is refused as missing;
- a `/1` file - written when the field did not exist - is still **read as history**, and the
  missing field is shown as `None` with a note, not as a lie. But a `/1` file that *names*
  `remote_url_unreadable` is refused, because it is asking to be believed about a field it
  could not have recorded.

That is the difference between forgiving an old file and accepting an unfalsifiable claim.

The file in the tree was re-issued as `/2` on the same date, so a check of it now agrees
field for field until the next commit moves the two counters again - which is the whole
reason not to print that reading here as if it were a property of the page. The `/1` bytes
remain in the history at `55c620fa` (added) and `e2c85642` (checked); a reader who wants the
older shape and the note this page describes should look there, and gets the same verdict.

## The same rule in two environments

The preflight is now run twice per push: once by a person on a build host, once by the
`verdict` job in `ci.yml`, which appends its block to `$GITHUB_STEP_SUMMARY` and keeps the
JSON as an artifact named `push-readiness`. Asking the question a second time was not
ceremony - it found a defect in the first answer, on the first day.

**The defect.** `tools/pre_push_gate.py` reads `git credential fill`, i.e. a credential
*stored* in git. A runner does not store one; it hands the job a token in the environment.
So on a runner the gate reports "no credential stored for github.com" while a credential
plainly exists - and the preflight, which only listened to the gate, called that a
`mismatch`. Nothing was wrong with the account. The gate simply has a narrower view than
the report.

The name is now `account_unresolved`, with the reason attached to it, and the vocabulary
has three separate answers instead of two:

| environment | credential | account | verdict | observed? |
|---|---|---|---|---|
| build host with no token (this round) | absent | absent | `blocked` / `no_credential` | **measured** |
| a runner with `GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}` | present (env) | unresolved | `blocked` / `account_unresolved` | **not yet** - no push has happened since round 78, so no run exists to read |
| a machine holding a stored credential | present (store) | match | `ready` | **not yet** by this tool |

The second row is what the code says it will answer, and it is labelled as that rather than
as a reading. The step is written so that a `blocked` verdict cannot fail the job - the
block is a reading, and the exit code belongs to the report - and the token's *name* is
printed, never its value, because a summary page is public.

One more thing the second environment forces: the two answers will **disagree**, and that
disagreement is the point. A rule that only ever runs where it passes is a rule nobody has
tested.

## The block is executed, not just parsed

`tools/ci_step_body.py` reads a step's `run:` block out of `ci.yml` verbatim and runs it with
the shell GitHub would use (`bash -e`), with `GITHUB_STEP_SUMMARY` pointing at a file we own.
It prints, before anything else, that this is a laptop and not a runner - because the tempting
mistake is to file the output as a CI observation, and it is not one.

Three things it found the day it was written, none of which a YAML lint could have found:

- the push-readiness block depends on being run from the repository root (`python
  tools/push_readiness.py` is a relative path) - true on a runner, and now written down;
- a token in the environment produces `blocked / account_unresolved`, and the token's value
  never appears in the summary: only its name does. There is a test that feeds a sentinel
  token and fails if the sentinel shows up, in stdout or in stderr, because a summary page is
  public and a leak there is permanent;
- step names are not unique inside a job. `generated-in-sync` has four steps called "And that
  check can fail". The first version of the reader keyed by name and quietly lost three of
  them, while reporting a smaller - and therefore safer-looking - pipeline. It now labels the
  repeats `#2`, `#3`, `#4`, and a test compares the number of blocks it can see against a
  plain count of `run:` in the file.

What it still does not do: answer whether a runner will behave the same way. That needs a run,
and this repository has not had one since round 78.

## Trying every block, and the two buckets

`tools/ci_step_audit.py` walks all 88 `run:` blocks, runs each in a `--shared` clone, and sorts
the outcome into `green`, `red_local` (this machine lacks something: a command, a module, a
route, a file only CI lays out), `red_real` (non-zero with no such excuse) and `timeout`
(neither green nor red). Jobs pinned to `windows-latest` or `macos-latest` are recorded as
`not_attempted`, with the reason, because this machine is linux.

Reading on 2026-12-11 (`docs/ci-step-audit-20261211.json`): **65 green, 15 not attempted, 3
red_local, 2 red_real, 3 timeout**. Two of the three timeouts are the suite and `rebuild
--stable`, which are simply longer than the 40 s budget; the third is `docs-claims`.

The two `red_real` rows are both real, and both are things this repository already knew:

- `pin-recompute` prints `1 of 10 pinned archive(s) rebuild from the commit that publishes
  them` - the open pin debt, now also a CI failure that a push would surface;
- `chase-nightly` is **not stable here**: the recorded run says `red_real`, and a re-run twenty
  minutes later says `green`, with the same command, the same clone and the same PATH. The
  failing step in the first run was one the chase harness drives through an interpreter that
  did not have `pytest`; the re-run got past it. So the row is evidence of something real -
  this block does not answer the same way twice on this machine - and it is not evidence that
  the block is broken. `--from` exists because of this: rendering a table must not re-measure
  it, or a count becomes a coincidence dressed as a result.

**The self-catch matters more than the counts.** The first classifier treated `make: ***
[target] Error 1` as an excuse, because GNU make prints it for every failing recipe. It read
"1 of 10 pinned archives rebuild" - a real defect - as an environment gap. A pattern that
fires on every failure is not a classifier, it is a rubber stamp, and it would have turned
this audit into a machine for producing green. It is now gone, and a test pins the case.

## Slow is not the same as stuck, and a flip is a finding

Round 89 counted three `timeout` rows and could not say what they were. A block that needs
fifty seconds and a block that would need an hour landed in the same bucket, and the bucket
said only "did not finish". Round 90 gives every block a clock and gives the overruns one
more try:

- every row that ran carries `seconds` and the `budget_s` it was actually given;
- a block that overran is retried **once**, on a **fresh copy**, at four times the room
  (`--retry-timeouts`, `RETRY_FACTOR = 4`), because the first attempt may have been cut
  mid-write and re-running in its leftovers would measure a state no runner ever had;
- if the retry finishes, the row keeps the colour its exit code earned and sets
  `over_budget: true` plus a `why` that says which budget it needed. A retried green is not
  a plain green: dropping the note would turn "too slow for the budget" into a pass;
- if the retry also overruns, the row is still `timeout`, now with a number attached and the
  budget named. That is not red and not green; it is "this block needs more than 180s".

The reading (`docs/ci-step-audit-20261212.json`, schema `/2`, 88 rows, 45s budget, retry at
180s): green 66, not_attempted 15, red_local 4, red_real 1, **timeout 2**. Round 89 was green
65 / 15 / 3 / 2 / 3. So one of the three timeouts was never a timeout: `docs-claims` /
`Documentation claims` finishes in **72.9s**, and `test-with-extras` / `Install the suite`
finishes in **68.8s**. Both were "too slow for a 45s budget", which is a fact about the
budget, not about the block. The two that remain (`test` / "The CI test leg, as the Makefile
defines it" and `test-with-extras` / "Run the whole suite") are still running at 180s: they
are the full suite, and on this machine the full suite takes about ten minutes by design.

**The flip is reported, not overwritten.** `--compare EARLIER` names every row whose bucket
changed between two readings and says whether a wider budget accounts for it. Between the two
saved readings there are exactly two:

| job | step | was | now | explained by the budget? |
|---|---|---|---|---|
| `docs-claims` | Documentation claims | `timeout` | `green` | yes: needed 72.9s of 180s |
| `chase-nightly` | The whole pipeline again, and name what moved | `red_real` | `red_local` | **no** |

The second one is the honest one. Same command, same `--shared` clone, no budget change, a
different colour. Round 89 already saw this row give `red_real` and then `green`. Three
readings, three answers: that row is not measuring the block, it is measuring something
unstable in the environment, and taking "the latest" would launder three answers into one.
A test reads the two saved files and pins both flips, so this claim is checkable against the
evidence rather than against memory.

Nothing here adds a job timeout, and nothing here fixes the two hard-coded `continue-on-error`
in `security-baseline.yml` and `trusted-verify.yml`: those are decisions, not measurements,
and tightening them turns CI red on the next push.

## What three real runs taught the reading tests

The first three runs this branch ever had (`127433cf`, `5713dda5`, `0dde7a6a`) turned the
tests that compare a dated reading against the tree from prose into evidence, because each
run disagreed with them for a different reason:

| run | job | what the test said, and why it was wrong |
|---|---|---|
| 48926117303 | `test (3.10..3.13)` | `ModuleNotFoundError: yaml` - the test imported PyYAML, the runner did not install it, a laptop had it. The test was measuring the laptop. |
| 48929054464 | `test (3.13)` | `the post-push reading must not move at all` - every commit moves the heads, so this could never pass. It now allows the three counters and asks `git merge-base --is-ancestor` whether the moved head is ours. |
| 48937859705 | `sdist-self-check` | 14 failed in an unpacked archive: every one opened `.github/workflows/ci.yml`, which `MANIFEST.in` deliberately does not ship, or asked a tree with no `.git` what branch it is on. Both answers described the archive correctly and were reported as failures of the repository. |
| 48937859705 | `test-macos` | `these moved: ['credential', 'local_head', 'remote_head']` - the runner's own credential state is not the repository's. `credential`, `account` and `gates` are now declared runner-local: they may differ, and the live reading must still be self-consistent (a machine holding a credential may not call itself blocked for no credential). |

The pattern is the same in all four: an assertion was written against the machine the test
was first run on, and the machine was assumed to be the repository. Each one is now either
scoped to a checkout, skipped with a named reason in an archive, or allowed the fields that
belong to the runner. None of them was weakened into "green": the three counters and the
ancestry check remain assertions, and the archive run now reports 16 skips that say what
they cannot answer for.
