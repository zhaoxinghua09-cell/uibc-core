#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Before a push: say which layer is stopping it, in names a test can check.

Five rounds in a row the same sentence went into the delivery note - "push failed,
seventeen commits ahead" - and each round retyped it from memory. A sentence retyped
from memory is not a reading. This tool runs the preflight once and prints the answer:

    python tools/push_readiness.py                       # current branch
    python tools/push_readiness.py --branch other-branch --json

It never pushes. It only reads: the remote's url, the remote's head for that branch,
the local head, whether the credential exists at all, and whether the account gate
(`tools/pre_push_gate.py`) would pass. Each answer is one of three words -
`present`, `absent`, `unknown` - and the verdict is `ready` or `blocked`.

The rule this tool exists to enforce: **`unknown` never counts as `ready`.** A machine
that cannot reach the remote, or cannot find out whose credential it holds, is not a
machine that may push. Every `unknown` becomes a named reason in `blocked_by`, so the
next round can quote a name instead of a mood.

The one exception, stated rather than hidden: how many commits the local branch is ahead
is **advisory**, not a blocker. The runbook's lease needs the remote's sha, and the sha
comes from `ls-remote` without any objects at all; a clone that cannot count is still a
clone that can push. `ahead` says `unknown` and why, and the verdict ignores it.

Exit codes: 0 = ready, 3 = blocked (with reasons), 2 = usage.
"""
import json
import os
import subprocess
import sys

SCHEMA = "uibc-push-readiness/1"
TOKEN_ENV = ("GITHUB_TOKEN", "GH_TOKEN")
PRESENT, ABSENT, UNKNOWN = "present", "absent", "unknown"


def _run(argv, cwd, env=None, stdin=None):
    """One place where a subprocess happens, so a test can replace all of them."""
    p = subprocess.run(argv, cwd=cwd, text=True, capture_output=True,
                       input=stdin, env=env)
    return p.returncode, p.stdout or "", p.stderr or ""


def _quiet_env():
    env = dict(os.environ)
    # a preflight must never sit waiting for a password prompt
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    return env


def remote_url(cwd, run=_run):
    rc, out, err = run(["git", "remote", "get-url", "origin"], cwd)
    if rc != 0 or not out.strip():
        return {"state": UNKNOWN, "url": None,
                "why": (err.strip() or "git exit %d" % rc)}
    return {"state": PRESENT, "url": out.strip(), "why": None}


def remote_head(cwd, branch, run=_run):
    """`git ls-remote` works without a credential; a failure here is a network fact."""
    rc, out, err = run(["git", "ls-remote", "origin", "refs/heads/%s" % branch], cwd)
    if rc != 0:
        return {"state": UNKNOWN, "sha": None,
                "why": (err.strip() or "git ls-remote exit %d" % rc)}
    line = out.strip().splitlines()[0] if out.strip() else ""
    if not line:
        # the branch does not exist on the remote: the first push of a new branch
        return {"state": ABSENT, "sha": None, "why": "no such ref on the remote"}
    return {"state": PRESENT, "sha": line.split()[0], "why": None}


def local_head(cwd, run=_run):
    rc, out, err = run(["git", "rev-parse", "HEAD"], cwd)
    if rc != 0:
        return {"state": UNKNOWN, "sha": None, "why": err.strip()}
    return {"state": PRESENT, "sha": out.strip(), "why": None}


def ahead_of(cwd, remote_sha, run=_run):
    """Counting needs the remote's objects, not just its sha. Say so when they are absent."""
    if not remote_sha:
        return {"state": UNKNOWN, "commits": None,
                "why": "the remote head is not known, so there is nothing to count from"}
    rc, _, _ = run(["git", "cat-file", "-e", remote_sha + "^{commit}"], cwd)
    if rc != 0:
        return {"state": UNKNOWN, "commits": None,
                "why": "the remote's sha was read but its objects are not in this clone "
                       "(a fetch is needed to count)"}
    rc, out, err = run(["git", "rev-list", "--count", "%s..HEAD" % remote_sha], cwd)
    if rc != 0:
        return {"state": UNKNOWN, "commits": None, "why": err.strip()}
    return {"state": PRESENT, "commits": int(out.strip()), "why": None}


def credential(cwd, env=None, run=_run, home=None):
    """Three independent facts: an env token, a store file, and what git itself answers."""
    env = dict(os.environ if env is None else env)
    env_token = next((name for name in TOKEN_ENV
                      if (env.get(name) or "").strip()), None)
    home = home or env.get("HOME") or os.path.expanduser("~")
    store_path = os.path.join(home, ".git-credentials")
    stored_file = os.path.exists(store_path)

    rc, out, _ = run(["git", "config", "credential.helper"], cwd, env)
    helper = out.strip() if rc == 0 and out.strip() else None

    rc, out, _ = run(["git", "credential", "fill"], cwd, env,
                     "protocol=https\nhost=github.com\n\n")
    filled = any(line.startswith("password=")
                 for line in out.splitlines()) if rc == 0 else False
    return {"env_token": env_token, "store_file": stored_file,
            "helper": helper, "git_credential_fill": filled,
            "state": PRESENT if (env_token or filled) else ABSENT}


def gates(cwd, run=_run):
    here = os.path.dirname(os.path.abspath(__file__))
    tool = os.path.join(here, "pre_push_gate.py")
    hook = os.path.join(cwd, ".git", "hooks", "pre-push")
    return {"gate_tool": PRESENT if os.path.exists(tool) else ABSENT,
            "hook": PRESENT if os.path.exists(hook) else ABSENT}


def account(cwd, cred, run=_run):
    """Ask the gate itself rather than re-deriving the account from a second place."""
    if cred["state"] != PRESENT:
        return {"state": ABSENT, "line": None,
                "why": "no credential to identify"}
    here = os.path.dirname(os.path.abspath(__file__))
    rc, out, err = run([sys.executable, os.path.join(here, "pre_push_gate.py")], cwd)
    line = (out.strip().splitlines() or [""])[0]
    if rc == 0:
        return {"state": "match", "line": line, "why": None}
    return {"state": "mismatch", "line": line or err.strip(),
            "why": line or err.strip() or "gate exit %d" % rc}


def assess(cwd=None, branch=None, env=None, run=None, home=None):
    # resolved here, at call time, so a test that replaces the module's runner is obeyed
    run = _run if run is None else run
    cwd = cwd or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if branch is None:
        rc, out, _ = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd)
        branch = out.strip() if rc == 0 and out.strip() else "HEAD"

    url = remote_url(cwd, run)
    rhead = remote_head(cwd, branch, run)
    lhead = local_head(cwd, run)
    ahead = ahead_of(cwd, rhead["sha"], run)
    cred = credential(cwd, env, run, home)
    rs = gates(cwd, run)
    acct = account(cwd, cred, run)

    blocked_by = []
    if url["state"] != PRESENT:
        blocked_by.append("remote_url_unreadable")
    if rhead["state"] == UNKNOWN:
        blocked_by.append("remote_unreachable")
    if cred["state"] != PRESENT:
        blocked_by.append("no_credential")
    elif acct["state"] != "match":
        blocked_by.append("account_mismatch")

    verdict = "ready" if not blocked_by else "blocked"
    return {
        "schema": SCHEMA,
        "branch": branch,
        "verdict": verdict,
        "blocked_by": blocked_by,
        "local_head": lhead,
        "remote_head": rhead,
        "ahead": ahead,
        "credential": cred,
        "account": acct,
        "gates": rs,
    }


def render(report):
    lines = ["schema=%s  branch=%s" % (report["schema"], report["branch"]),
             "local_head:  %s" % (report["local_head"]["sha"] or report["local_head"]["why"]),
             "remote_head: %s (%s)" % (report["remote_head"]["sha"] or "-",
                                       report["remote_head"]["state"]),
             "ahead:       %s" % (report["ahead"]["commits"]
                                  if report["ahead"]["state"] == PRESENT
                                  else "unknown - %s" % report["ahead"]["why"]),
             "credential:  %s  env_token=%s  store_file=%s  fill=%s  helper=%s"
             % (report["credential"]["state"], report["credential"]["env_token"] or "-",
                report["credential"]["store_file"], report["credential"]["git_credential_fill"],
                report["credential"]["helper"] or "-"),
             "account:     %s" % (report["account"]["line"] or report["account"]["state"]),
             "gates:       gate_tool=%s  hook=%s" % (report["gates"]["gate_tool"],
                                                     report["gates"]["hook"]),
             "VERDICT: %s%s" % (report["verdict"],
                                "" if not report["blocked_by"]
                                else "  blocked_by=" + ",".join(report["blocked_by"]))]
    return "\n".join(lines)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    branch, as_json = None, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            as_json = True
        elif a == "--branch":
            if i + 1 >= len(argv):
                print("usage: push_readiness.py [--branch NAME] [--json]")
                return 2
            branch = argv[i + 1]
            i += 1
        elif a in ("-h", "--help"):
            print("usage: push_readiness.py [--branch NAME] [--json]")
            return 0
        else:
            print("usage: push_readiness.py [--branch NAME] [--json]")
            return 2
        i += 1

    report = assess(branch=branch)
    print(json.dumps(report, ensure_ascii=False, indent=1) if as_json else render(report))
    return 0 if report["verdict"] == "ready" else 3


if __name__ == "__main__":
    sys.exit(main())
