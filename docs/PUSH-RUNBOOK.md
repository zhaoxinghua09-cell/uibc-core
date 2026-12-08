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
