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

## What this page does not cover

Credentials. Where the token lives, how it is fetched, and how it is passed to git are
deliberately not here; this file is in the repository and the repository is public.

`tests/test_push_runbook.py` holds three things on this page: the push spells both sides
as `refs/heads/...`, the page says out loud that `HEAD` is the checkout rather than the
fetch, and the lease is described as the remote's sha.
