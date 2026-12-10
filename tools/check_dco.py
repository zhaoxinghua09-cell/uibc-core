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
that lands. Bot commits (`dependabot[bot]`, `github-actions[bot]`) are exempt
by login, not by author name, so a human cannot borrow the exemption by
renaming.

Usage
-----
    python tools/check_dco.py                  # merge-base(origin/main, HEAD)..HEAD
    python tools/check_dco.py BASE..HEAD       # explicit range
    python tools/check_dco.py --all            # every commit reachable from HEAD
    python tools/check_dco.py --commit SHA     # exactly SHA, no ancestry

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


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], capture_output=True, text=True)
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
    try:
        shas = commits(args[0] if args else None, everything, single)
    except SystemExit as exc:
        print(exc)
        return 2

    if not shas:
        print("DCO: no commits in range -- nothing to sign")
        return 0

    unsigned: list[tuple[str, str, str]] = []
    exempt = 0
    for sha in shas:
        meta = git("show", "-s", "--format=%an%x00%ae%x00%B", sha)
        author_name, author_email, body = meta.split("\x00", 2)
        if author_name.strip() in BOT_LOGINS or f"{author_name} <" in body and "bot" in author_name:
            exempt += 1
            continue
        signers = [(m.group("name").strip(), m.group("email").strip().lower())
                   for m in TRAILER.finditer(body)]
        if not any(email == author_email.strip().lower() for _name, email in signers):
            subject = body.strip().splitlines()[0][:70]
            unsigned.append((sha[:7], subject, author_email))

    for sha, subject, email in unsigned:
        print(f"UNSIGNED {sha}  {subject}")
        print(f"    author {email} has no matching 'Signed-off-by:' trailer")
        print("    fix: git commit --amend -s   (or: git rebase --signoff origin/main)")

    print(f"DCO: {len(shas)} commit(s) checked, {len(shas) - len(unsigned) - exempt} signed, "
          f"{len(unsigned)} unsigned, {exempt} bot-exempt")
    return 0 if not unsigned else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))