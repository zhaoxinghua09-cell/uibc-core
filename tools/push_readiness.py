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

**Reading a reading back.** `--check docs/push-readiness-20261211.json` re-reads a dated
report and answers two questions a stranger would ask: is it self-consistent (a `ready`
that names a reason, or a `no_credential` that carries a credential, is refused, not
read), and what has moved since. Each field that moved is put in one of two boxes -
`drift_by_design` (the local head and the ahead count, which the file cannot record about
itself) and `liable_to_change` (verdict, credential, gates: facts that are allowed to
differ tomorrow). Exit codes: 0 holds, 3 refused.

Every reason in `blocked_by` now has a field beside it to check against: schema `/2`
records `remote_url` for exactly that purpose, and a `/1` file that names
`remote_url_unreadable` without one is refused rather than passed.

Exit codes: 0 = ready, 3 = blocked (with reasons), 2 = usage.
"""
import json
import os
import subprocess
import sys

SCHEMA = "uibc-push-readiness/2"
# /1 recorded the remote's head but not the remote's url, so `remote_url_unreadable` had no
# field to be tested against. /2 adds that field. Files written before it are still read -
# refusing history is not the same as refusing a lie - but a field they could not have is
# treated as absent by schema, not missing.
LEGACY_SCHEMAS = ("uibc-push-readiness/1",)
USAGE = "usage: push_readiness.py [--branch NAME] [--json] [--check FILE] [--step-summary]"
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
    """Ask the gate itself rather than re-deriving the account from a second place.

    Measured 2026-12-11: the gate reads *git's stored credential* only. A token handed in
    through the environment is invisible to it, so on a runner that maps
    `GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}` the gate answers "no credential stored"
    while a credential plainly exists. That is not a mismatch and it is not an absence -
    it is the gate having a narrower view than this report. Saying `mismatch` would be the
    wrong name for a real answer, so it gets its own: `unresolved`.
    """
    if cred["state"] != PRESENT:
        return {"state": ABSENT, "line": None,
                "why": "no credential to identify"}
    if cred.get("env_token") and not cred.get("git_credential_fill"):
        return {"state": "unresolved", "line": None,
                "why": "the credential is the token in %s; tools/pre_push_gate.py reads "
                       "only git's stored credential, so it cannot see one" % cred["env_token"]}
    here = os.path.dirname(os.path.abspath(__file__))
    rc, out, err = run([sys.executable, os.path.join(here, "pre_push_gate.py")], cwd)
    line = (out.strip().splitlines() or [""])[0]
    if rc == 0:
        return {"state": "match", "line": line, "why": None}
    if "no credential stored" in (out + err):
        return {"state": "unresolved", "line": line or err.strip(),
                "why": "the gate found no stored credential; there is a token in the "
                       "environment it does not read"}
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
    elif acct["state"] == "unresolved":
        blocked_by.append("account_unresolved")
    elif acct["state"] != "match":
        blocked_by.append("account_mismatch")

    verdict = "ready" if not blocked_by else "blocked"
    return {
        "schema": SCHEMA,
        "branch": branch,
        "verdict": verdict,
        "blocked_by": blocked_by,
        "remote_url": url,
        "local_head": lhead,
        "remote_head": rhead,
        "ahead": ahead,
        "credential": cred,
        "account": acct,
        "gates": rs,
    }


KEYS = ("schema", "branch", "verdict", "blocked_by", "remote_url", "local_head",
        "remote_head", "ahead", "credential", "account", "gates")
LEGACY_MISSING = {"uibc-push-readiness/1": ("remote_url",)}
REASONS = ("remote_url_unreadable", "remote_unreachable", "no_credential", "account_mismatch",
           "account_unresolved")
# What a reading cannot say about itself: the two counters move with every commit after it
# is written. Everything else is either fixed by the moment (verdict, credential, gates) or
# fixed by the schema.
DRIFTS_BY_DESIGN = ("local_head", "ahead")


def problems(reading):
    """A reading whose verdict contradicts its own facts is refused, not read.

    The list below is the same shape as "pending must never be written as verified": a
    document that says `ready` while naming a reason, or says `no_credential` while carrying
    a credential, is not an older snapshot - it is a wrong one.
    """
    out = []
    if not isinstance(reading, dict):
        return ["not an object"]
    schema = reading.get("schema")
    if schema != SCHEMA and schema not in LEGACY_SCHEMAS:
        out.append("schema is %r, not %r" % (schema, SCHEMA))
    allowed_missing = LEGACY_MISSING.get(schema, ())
    missing = [k for k in KEYS if k not in reading and k not in allowed_missing]
    if missing:
        out.append("missing key(s): %s" % ", ".join(missing))
    extra = [k for k in reading if k not in KEYS]
    if extra:
        out.append("unknown key(s): %s" % ", ".join(extra))

    verdict = reading.get("verdict")
    reasons = reading.get("blocked_by")
    if verdict not in ("ready", "blocked"):
        out.append("verdict is %r, not ready/blocked" % (verdict,))
    if not isinstance(reasons, list):
        out.append("blocked_by is not a list")
        reasons = []
    for r in reasons:
        if r not in REASONS:
            out.append("reason outside the vocabulary: %r" % (r,))
    if verdict == "ready" and reasons:
        out.append("verdict says ready, but blocked_by names %s" % ", ".join(reasons))
    if verdict == "blocked" and not reasons:
        out.append("verdict says blocked, but no reason is named")

    cred = reading.get("credential") or {}
    acct = reading.get("account") or {}
    rhead = reading.get("remote_head") or {}
    url = reading.get("remote_url")
    if "no_credential" in reasons and cred.get("state") != ABSENT:
        out.append("blocked_by says no_credential, but credential.state is %r"
                   % (cred.get("state"),))
    if "account_unresolved" in reasons and acct.get("state") != "unresolved":
        out.append("blocked_by says account_unresolved, but account.state is %r"
                   % (acct.get("state"),))
    if "account_mismatch" in reasons and acct.get("state") != "mismatch":
        out.append("blocked_by says account_mismatch, but account.state is %r"
                   % (acct.get("state"),))
    if "remote_unreachable" in reasons and rhead.get("state") != UNKNOWN:
        out.append("blocked_by says remote_unreachable, but remote_head.state is %r"
                   % (rhead.get("state"),))
    if "remote_url_unreadable" in reasons:
        if not isinstance(url, dict):
            out.append("blocked_by says remote_url_unreadable, but the file records no url "
                       "to test that against (schema %r cannot)" % (schema,))
        elif url.get("state") == PRESENT:
            out.append("blocked_by says remote_url_unreadable, but remote_url.state is present")
    return out


def _flat(value):
    """One line per field, for the comparison table - not a second serialisation."""
    if isinstance(value, dict):
        known = ("state", "sha", "commits", "why")
        if any(k in value for k in known):
            return "  ".join("%s=%s" % (k, value[k]) for k in known
                             if k in value and value[k] is not None)
        return "  ".join("%s=%s" % (k, value[k]) for k in value) or "-"
    if isinstance(value, list):
        return ",".join(str(v) for v in value) or "-"
    return value


def compare(reading, current):
    """Say what moved, and put each move in one of two boxes."""
    rows = []
    for key in KEYS:
        was, now = reading.get(key), current.get(key)
        if was == now:
            rows.append({"field": key, "was": _flat(was), "now": _flat(now),
                         "class": "same"})
            continue
        cls = "drift_by_design" if key in DRIFTS_BY_DESIGN else "liable_to_change"
        rows.append({"field": key, "was": _flat(was), "now": _flat(now), "class": cls})
    return rows


def check(path, current=None, run=None):
    """Read a dated reading back and say whether it still means what it said."""
    text = open(path, encoding="utf-8").read()
    try:
        reading = json.loads(text)
    except ValueError as exc:
        return {"path": path, "problems": ["not json: %s" % exc], "rows": [],
                "result": "REFUSED"}
    bad = problems(reading)
    if bad:
        return {"path": path, "problems": bad, "rows": [], "result": "REFUSED"}
    current = assess(run=run) if current is None else current
    rows = compare(reading, current)
    legacy = reading.get("schema") in LEGACY_SCHEMAS
    if reading.get("branch") != current.get("branch"):
        bad.append("the reading was taken on branch %r, this tree is %r"
                   % (reading.get("branch"), current.get("branch")))
        return {"path": path, "problems": bad, "rows": rows, "result": "REFUSED"}
    return {"path": path, "problems": [], "rows": rows, "result": "HOLDS",
            "legacy": legacy}


def render_check(result):
    lines = ["CHECKING %s" % result["path"]]
    if result.get("legacy"):
        lines.append("note: this file predates schema %s - a field it could not have is "
                     "shown as None, not as missing" % SCHEMA)
    for row in result["rows"]:
        lines.append("%-12s %s -> %s   [%s]" % (row["field"], row["was"], row["now"],
                                               row["class"]))
    if result["result"] == "REFUSED":
        lines += ["REFUSED:"] + ["  - " + p for p in result["problems"]]
    else:
        moved = [r for r in result["rows"] if r["class"] != "same"]
        drift = [r["field"] for r in moved if r["class"] == "drift_by_design"]
        lines.append("READING HOLDS: %d field(s) agree, %d moved (%s), %d drift by design"
                     % (len(result["rows"]) - len(moved), len(moved),
                        ", ".join(r["field"] for r in moved) or "-", len(drift)))
    return "\n".join(lines)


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


def render_step_summary(report):
    """The same answer as a block a workflow can append to `$GITHUB_STEP_SUMMARY`.

    It prints the token's *name*, never its value: a summary is a public page.
    """
    def cell(value):
        return "`%s`" % value if value else "-"

    lines = ["### Could this machine push?", "",
             "| field | value |", "|---|---|",
             "| verdict | %s |" % cell(report["verdict"]),
             "| blocked_by | %s |" % cell(", ".join(report["blocked_by"]) or ""),
             "| remote | %s |" % cell(report["remote_url"].get("url")),
             "| remote head | %s |" % cell(report["remote_head"].get("sha")),
             "| ahead | %s |" % cell(report["ahead"].get("commits")
                                      if report["ahead"]["state"] == PRESENT else "unknown"),
             "| credential | %s (%s) |" % (cell(report["credential"]["state"]),
                                          "token in `%s`" % report["credential"]["env_token"]
                                          if report["credential"]["env_token"]
                                          else "no token in the environment"),
             "| account | %s |" % cell(report["account"].get("state")),
             "| gates | %s |" % cell("tool=%s hook=%s" % (report["gates"]["gate_tool"],
                                                        report["gates"]["hook"]))]
    for key in ("credential", "account", "ahead", "remote_url", "remote_head"):
        why = (report[key] or {}).get("why")
        if why:
            lines.append("")
            lines.append("%s: %s" % (key, why))
    lines.append("")
    if report["verdict"] == "blocked":
        lines.append("`blocked` here is a reading, not a failure. The step that writes this "
                     "block exits 0 on purpose; the verdict belongs to the report.")
    else:
        lines.append("`ready` means the four facts this tool reads all agree. It does not "
                     "push; `tools/push_safe.py` is still the only thing that does.")
    return "\n".join(lines)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    branch, as_json, check_path, summary = None, False, None, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            as_json = True
        elif a == "--step-summary":
            summary = True
        elif a == "--check":
            if i + 1 >= len(argv):
                print(USAGE)
                return 2
            check_path = argv[i + 1]
            i += 1
        elif a == "--branch":
            if i + 1 >= len(argv):
                print("usage: push_readiness.py [--branch NAME] [--json] [--check FILE] [--step-summary]")
                return 2
            branch = argv[i + 1]
            i += 1
        elif a in ("-h", "--help"):
            print("usage: push_readiness.py [--branch NAME] [--json] [--check FILE] [--step-summary]")
            return 0
        else:
            print("usage: push_readiness.py [--branch NAME] [--json] [--check FILE] [--step-summary]")
            return 2
        i += 1

    if check_path is not None:
        current = assess(branch=branch)
        result = check(check_path, current)
        print(json.dumps(result, ensure_ascii=False, indent=1) if as_json
              else render_check(result))
        return 0 if result["result"] == "HOLDS" else 3

    report = assess(branch=branch)
    if summary:
        print(render_step_summary(report))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=1) if as_json else render(report))
    return 0 if report["verdict"] == "ready" else 3


if __name__ == "__main__":
    sys.exit(main())
