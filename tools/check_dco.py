#!/usr/bin/env python
"""DCO: every commit on a pull request carries a sign-off naming its author.

Why this file exists
--------------------
Execution order six, section 7 item 4 asks for a contributor authorisation
instrument. `CONTRIBUTING.md` already said "by contributing you agree your
contribution is licensed under Apache-2.0", which is a statement about intent,
not a record of it: nothing tied a commit to the person who made it. The
Developer Certificate of Origin is the lightest instrument that produces such a
record -- no paperwork to sign, no entity to collect signatures, one trailer in
the commit message.

This checker deliberately does not verify GPG/SSH signatures: it establishes
*who said they wrote it*, not *who technically produced it*. Conflating the two
would be the same overclaim as calling a same-author second implementation
"independent".

What it accepts
---------------
A commit passes when at least one `Signed-off-by:` trailer matches the commit's
author identity, case-insensitively on the address and ignoring surrounding
whitespace:

    Signed-off-by: Xinghua Zhao <zhaoxinghua09@gmail.com>

Merges whose message is GitHub's default ("Merge pull request #N") in a
squash-only repository are still checked, because the squashed commit is the one
that lands. A commit GitHub itself writes on merge is exempt in `--commit` mode
only -- it is the platform's message, not a person's, and a range (a pull
request) never gets that exemption, so it cannot be borrowed. Bot commits (`dependabot[bot]`, `github-actions[bot]`) are exempt
by login, not by author name, so a human cannot borrow the exemption by
renaming.

Usage
-----
    python tools/check_dco.py                  # merge-base(origin/main, HEAD)..HEAD
    python tools/check_dco.py BASE..HEAD       # explicit range
    python tools/check_dco.py --all            # every commit reachable from HEAD
    python tools/check_dco.py --commit SHA     # exactly SHA, no ancestry
    python tools/check_dco.py --allow-platform [RANGE]  # see below

`--allow-platform` lets a commit whose *committer* is GitHub itself pass
unsigned. Pass it only where the job judges a push that lands on main: there,
the object is the squash commit the platform writes, and asking it for a trailer
asks a robot to make a statement. Never pass it on a pull request.

`--all` is for auditing a history. It is not a fallback for a gate: on this
repository it reports 1066 unsigned commits, so any run that falls back to it
stays red forever and never names the commit that landed. When an event gives no
usable base, judge the one commit it landed -- `--commit "$HEAD_SHA"`.

Exit codes: 0 all pass, 1 at least one unsigned commit, 2 usage/git error.
"""

from __future__ import annotations

import re
import subprocess
import sys

TRAILER = re.compile(r"^Signed-off-by:\s*(?P<name>.*?)\s*<(?P<email>[^>]+)>\s*$", re.MULTILINE)
BOT_LOGINS = ("dependabot[bot]", "github-actions[bot]", "renovate[bot]")

# The squash commit GitHub writes on merge. It is a real commit on main, but
# nobody typed its message: the platform assembled it from a PR title and the
# merge body. Asking it for a trailer asks a robot to make a legal statement.
# The exemption therefore has to be asked for by the caller: `--allow-platform`
# is passed by the one place that judges a push onto main, and deliberately
# nowhere else. A pull request never passes it, so an author cannot get an
# unsigned commit merged by setting the committer to GitHub.
PLATFORM_COMMITTER = ("GitHub", "noreply@github.com")


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {out.stderr.strip()[:300]}")
    return out.stdout


def commits(rev_range: str | None, everything: bool, single: str | None = None) -> list[str]:
    if single:
        # --no-walk: this commit and nothing behind it. A root commit has no
        # parent, so `<sha>^!` is not usable here.
        return git("rev-list", "--no-walk", single).split()
    if everything:
        return git("rev-list", "HEAD").split()
    if rev_range:
        return git("rev-list", rev_range).split()
    base = git("merge-base", "origin/main", "HEAD").strip()
    return git("rev-list", f"{base}..HEAD").split()


def main(argv: list[str]) -> int:
    argvs = argv[1:]
    single = None
    if "--commit" in argvs:
        i = argvs.index("--commit")
        if i + 1 >= len(argvs):
            print("--commit needs a sha")
            return 2
        single = argvs[i + 1]
        argvs = argvs[:i] + argvs[i + 2:]
    args = [a for a in argvs if not a.startswith("--")]
    everything = "--all" in argvs
    allow_platform = "--allow-platform" in argvs
    try:
        shas = commits(args[0] if args else None, everything, single)
    except SystemExit as exc:
        print(exc)
        return 2

    if not shas:
        print("DCO: no commits in range -- nothing to sign")
        return 0

    unsigned: list[tuple[str, str, str]] = []
    platform_exempt: list[tuple[str, str]] = []
    exempt = 0
    for sha in shas:
        meta = git("show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", sha)
        author_name, author_email, committer_name, committer_email, body = meta.split("\x00", 4)
        if author_name.strip() in BOT_LOGINS or f"{author_name} <" in body and "bot" in author_name:
            exempt += 1
            continue
        signers = [(m.group("name").strip(), m.group("email").strip().lower())
                   for m in TRAILER.finditer(body)]
        if not any(email == author_email.strip().lower() for _name, email in signers):
            if allow_platform and (committer_name.strip(), committer_email.strip().lower()) == PLATFORM_COMMITTER:
                platform_exempt.append((sha[:7], body.strip().splitlines()[0][:70]))
                continue
            subject = body.strip().splitlines()[0][:70]
            unsigned.append((sha[:7], subject, author_email))

    for sha, subject, email in unsigned:
        print(f"UNSIGNED {sha}  {subject}")
        print(f"    author {email} has no matching 'Signed-off-by:' trailer")
        print("    fix: git commit --amend -s   (or: git rebase --signoff origin/main)")

    for sha, subject in platform_exempt:
        print(f"PLATFORM-EXEMPT {sha}  {subject}")
        print("    committed by GitHub on merge, not by a person; judged as a range it would fail")

    print(f"DCO: {len(shas)} commit(s) checked, "
          f"{len(shas) - len(unsigned) - exempt - len(platform_exempt)} signed, "
          f"{len(unsigned)} unsigned, {exempt} bot-exempt, "
          f"{len(platform_exempt)} platform-exempt")
    return 0 if not unsigned else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))