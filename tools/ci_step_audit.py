#!/usr/bin/env python3
"""Try every `run:` block in ci.yml on this machine, and say which colour is whose.

Round 89. Round 88 executed one block (the push-readiness preflight) and proved the idea
works. One block is an anecdote. This tool is the rest of the sentence: it walks all 88, runs
each in a copy of the repository, and sorts the outcome into four buckets that are not the
same thing:

  green          exited 0
  red_local      exited non-zero, and the output names something this machine does not have
                 (a missing command, a missing module, no route to a host, a Windows-only path)
  red_real       exited non-zero with no such excuse: the shell itself is broken
  timeout        did not finish inside the budget, which is neither green nor red

The point of `red_local` is honesty in one direction and usefulness in the other: most of what
CI runs cannot run on an arbitrary laptop, and calling that "red" would be wrong; but a
`red_real` is the CI failure you would otherwise only learn about after a push. Measured,
not guessed - the patterns are listed in LOCAL_GAPS and a test pins each of them.

Two rules this tool keeps:
  - it runs in a copy, never in the repository it is reading (a block may write, and one of
    them commits);
  - jobs pinned to windows-latest or macos-latest are not attempted here, and are recorded
    with that reason rather than with an invented result.

Usage:
  python tools/ci_step_audit.py --out docs/ci-step-audit-20261211.json [--json] [--markdown]
                                [--only JOB] [--timeout 45]
"""
import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ci_step_body  # noqa: E402

ROOT = ci_step_body.ROOT

#: output shapes that mean "this machine cannot", not "this block is broken".
#: `make: *** [target] Error 1` is deliberately absent: GNU make prints that for every failing
#: recipe, including one whose recipe genuinely disagrees with the repository. Round 89 caught
#: itself using it as an excuse and read a real defect - "1 of 10 pinned archive(s) rebuild
#: from the commit that publishes them" - as an environment gap. A pattern that fires on every
#: failure is not a classifier, it is a rubber stamp.
LOCAL_GAPS = (
    (re.compile(r"command not found|: not found$", re.M), "a command this machine lacks"),
    (re.compile(r"No such file or directory|can't open file", re.M), "a file only CI lays out"),
    (re.compile(r"ModuleNotFoundError|No module named", re.M), "a module this machine lacks"),
    (re.compile(r"could not resolve host|could not resolve|Temporary failure in name resolution",
                re.M | re.I), "no route to that host from here"),
    (re.compile(r"Connection refused|Network is unreachable|timed out", re.M), "no route to that host from here"),
    (re.compile(r"Permission denied|Operation not permitted", re.M), "a permission only the runner has"),
    (re.compile(r"unrecognized arguments|unknown option|Usage:", re.M), "a flag this version of the tool lacks"),
    (re.compile(r"requires|missing (required )?environment variable|not set", re.M), "a setting only CI supplies"),
    (re.compile(r"Please tell me who you are", re.M), "no git identity in this copy"),
)

#: a job whose runner is not this machine
FOREIGN = {
    "windows-latest": "this machine is linux; the job is pinned to windows-latest",
    "macos-latest": "this machine is linux; the job is pinned to macos-latest",
}


#: How much more room a block that overran the budget gets on its one retry. Round 89 counted
#: three `timeout` rows and could not say what they were: a block that needs 50 seconds and one
#: that would need an hour landed in the same bucket, and the bucket said "did not finish".
RETRY_FACTOR = 4


def _one(repo, body, budget, env):
    """Run one block once. Returns (exit, output, seconds, hit_budget).

    The seconds are part of the finding, not decoration: "slow" and "never finishes" are two
    different facts about a block, and the only way to tell them apart is to time the thing.
    """
    started = time.monotonic()
    try:
        res = subprocess.run(["bash", "-e", "-c", body], cwd=repo, env=env,
                             capture_output=True, text=True, timeout=budget)
        return (res.returncode, (res.stdout or "") + (res.stderr or ""),
                round(time.monotonic() - started, 2), False)
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        return None, out, round(time.monotonic() - started, 2), True


def job_os(path=ci_step_body.CI):
    """{job: runs-on} as written - no resolution of matrix values, because a job whose runner
    is computed is a job this tool cannot honestly place."""
    out, job = {}, None
    with open(path, encoding="utf-8") as fh:
        for line in fh.read().replace("\r\n", "\n").split("\n"):
            m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
            if m:
                job = m.group(1)
            m = re.match(r"^\s+runs-on:\s*(.+)$", line)
            if m and job:
                out.setdefault(job, m.group(1).strip())
    return out


def classify(code, out):
    """(bucket, why). A non-zero exit with an excuse is `red_local`; without one, `red_real`."""
    if code == 0:
        return "green", ""
    for pat, why in LOCAL_GAPS:
        if pat.search(out or ""):
            return "red_local", why
    return "red_real", ""


def _copy_repo(dest):
    # A --shared clone: objects are borrowed through an alternates file, so the copy is instant
    # and still owns every object it writes. A full clone cost about a minute per block here,
    # which turned a sweep of 84 blocks into an afternoon; a cheap copy is what makes "try
    # everything" something a person does rather than something a person schedules.
    subprocess.run(["git", "clone", "-q", "--shared", ROOT, dest], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["git", "-C", dest, "config", "user.name", "uibc-audit"],
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["git", "-C", dest, "config", "user.email", "audit@uibc.invalid"],
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def audit(only=None, budget=45, log=print, retry_timeouts=False):
    bodies = ci_step_body.blocks()
    os_by_job = job_os()
    rows = []
    for job, steps in sorted(bodies.items()):
        if only and job != only:
            continue
        if job not in os_by_job:
            for label in steps:
                rows.append({"job": job, "step": label, "bucket": "not_attempted",
                             "why": "the job has no literal runs-on, so this tool will not guess"})
            continue
        foreign = FOREIGN.get(os_by_job[job])
        if foreign:
            for label in steps:
                rows.append({"job": job, "step": label, "bucket": "not_attempted", "why": foreign})
            continue
        for label, body in steps.items():
            workdir = tempfile.mkdtemp(prefix="ci-audit-")
            repo = os.path.join(workdir, "repo")
            try:
                _copy_repo(repo)
            except subprocess.CalledProcessError:
                shutil.rmtree(workdir, ignore_errors=True)
                rows.append({"job": job, "step": label, "bucket": "not_attempted",
                             "why": "could not copy the repository"})
                continue
            summary = os.path.join(workdir, "summary.md")
            open(summary, "w").close()
            env = copy.deepcopy(os.environ)
            env["GITHUB_STEP_SUMMARY"] = summary
            env.pop("GITHUB_TOKEN", None)          # a copy must not be handed a credential
            code, out, seconds, hit = _one(repo, body, budget, env)
            attempts, budget_s, over_budget, first_seconds = 1, budget, False, seconds
            if hit and retry_timeouts:
                # One retry, four times the room, and a fresh copy: the first attempt may have
                # been interrupted mid-write, and re-running in its leftovers would measure a
                # state no runner ever had.
                shutil.rmtree(workdir, ignore_errors=True)
                workdir = tempfile.mkdtemp(prefix="ci-audit-")
                repo = os.path.join(workdir, "repo")
                try:
                    _copy_repo(repo)
                except subprocess.CalledProcessError:
                    shutil.rmtree(workdir, ignore_errors=True)
                    rows.append({"job": job, "step": label, "bucket": "not_attempted",
                                 "why": "could not copy the repository for the retry"})
                    continue
                summary = os.path.join(workdir, "summary.md")
                open(summary, "w").close()
                env["GITHUB_STEP_SUMMARY"] = summary
                code, out, seconds, hit = _one(repo, body, budget * RETRY_FACTOR, env)
                attempts, budget_s = 2, budget * RETRY_FACTOR
                over_budget = not hit
            if hit:
                bucket, why = "timeout", "did not finish in %ds (attempt %d)" % (budget_s, attempts)
            else:
                bucket, why = classify(code, out)
                if over_budget:
                    # The bucket keeps the colour the exit code earned; the note records that
                    # it only earned it with four times the room. Dropping that note would
                    # turn "too slow for the budget" into a plain green.
                    note = ("finished, but only with %ds: over the %ds budget"
                            % (budget_s, budget))
                    why = (why + "; " + note) if why else note
            dirty = subprocess.run(["git", "-C", repo, "status", "--porcelain"],
                                   capture_output=True, text=True).stdout.strip().split("\n")
            dirty = [d for d in dirty if d]
            rows.append({"job": job, "step": label, "bucket": bucket, "why": why,
                         "exit": code, "wrote": len(dirty),
                         "seconds": seconds, "budget_s": budget_s, "attempts": attempts,
                         "over_budget": over_budget,
                         "first_attempt_s": first_seconds,
                         "first_line": (out.strip().split("\n") or [""])[0][:120],
                         "runner": os_by_job[job]})
            log("%-18s %-45s %s %6.1fs %s" % (job, label[:45], bucket, seconds, why))
            shutil.rmtree(workdir, ignore_errors=True)
    return rows


def compare(old_rows, new_rows):
    """Rows whose bucket changed between two readings, and whether the budget explains it.

    A bucket that changes while the block does not is not a measurement of the block. Round 89
    saw `chase-nightly` answer `red_real` and then `green`; round 90 saw it answer `red_local`,
    same command, same `--shared` clone. Three readings, three answers. That row cannot be read
    as a colour at all, and the only way to keep it from being quietly read as the latest one is
    to name the flip and say which flips a wider budget accounts for.
    """
    was = {(r["job"], r["step"]): r for r in old_rows}
    out = []
    for r in new_rows:
        o = was.get((r["job"], r["step"]))
        if not o or o["bucket"] == r["bucket"]:
            continue
        out.append({"job": r["job"], "step": r["step"], "was": o["bucket"], "now": r["bucket"],
                    "explained_by_budget": bool(r.get("over_budget")),
                    "seconds": r.get("seconds")})
    return out


def summarise(rows):
    counts = {}
    for r in rows:
        counts[r["bucket"]] = counts.get(r["bucket"], 0) + 1
    return counts


def as_markdown(rows):
    counts = summarise(rows)
    timed = [r for r in rows if isinstance(r.get("seconds"), (int, float))]
    out = ["# Every `run:` block, tried on this machine", "",
           "%d block(s): %s" % (len(rows), ", ".join("%s %d" % (k, v)
                                                     for k, v in sorted(counts.items()))),
           "",
           "| job | step | bucket | why | exit | seconds |",
           "|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | `%s` | %s | %s | %s |" % (
            r["job"], r["step"].replace("|", "\\|"), r["bucket"], r.get("why") or "-",
            "" if r.get("exit") is None else r["exit"],
            "" if r.get("seconds") is None else r["seconds"]))
    out += ["", "`red_local` is not a failure of the block: it is this machine missing something "
            "the runner has. `red_real` is the one worth reading - it is the CI failure that "
            "would otherwise arrive after a push."]
    if timed:
        slowest = max(timed, key=lambda r: r["seconds"])
        out.append("")
        out.append("Slowest block seen: `%s` / `%s` at %.1fs against a %ss budget. A `timeout` "
                   "row records the budget it was given, not a verdict about the block: with "
                   "`--retry-timeouts` a block that overran is retried once at %dx, and a row "
                   "that then finishes keeps its own colour with `over_budget` set."
                   % (slowest["job"], slowest["step"], slowest["seconds"],
                      slowest.get("budget_s") or "?", RETRY_FACTOR))
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--from", dest="frm", help="render a saved audit instead of running one again")
    ap.add_argument("--timeout", type=int, default=45)
    ap.add_argument("--retry-timeouts", action="store_true",
                    help="a block that overran the budget is tried once more at %dx, on a "
                         "fresh copy, so 'slow' and 'never finishes' stop sharing a bucket"
                         % RETRY_FACTOR)
    ap.add_argument("--compare", metavar="EARLIER",
                    help="name the rows whose bucket changed since an earlier reading, and say "
                         "whether a wider budget accounts for the change")
    a = ap.parse_args(argv)
    if a.frm:
        # Rendering must not re-measure. A second run is a second reading, and round 89 saw
        # the same block answer `red_real` in one run and `green` in the next: the table has
        # to say which run it came from, or the count is a coincidence dressed as a result.
        with open(a.frm, encoding="utf-8") as fh:
            doc = json.load(fh)
        rows, budget = doc["rows"], doc.get("budget_seconds")
        print("rendering %s: %d row(s), taken with a %ss budget (schema %s)"
              % (a.frm, len(rows), budget, doc.get("schema")), file=sys.stderr)
        a.timeout = budget
    else:
        rows = audit(a.only, a.timeout, retry_timeouts=a.retry_timeouts)
    flips, frm_cmp = [], a.compare
    if a.compare:
        with open(a.compare, encoding="utf-8") as fh:
            earlier = json.load(fh)["rows"]
        flips = compare(earlier, rows)
        for f in flips:
            print("%-18s %-45s %s -> %s %s" % (f["job"], f["step"][:45], f["was"], f["now"],
                                               "(a wider budget explains it)"
                                               if f["explained_by_budget"] else
                                               "(no budget explains it: this row is unstable)"),
                  file=sys.stderr)
    doc = {"schema": "uibc-ci-step-audit/2", "rows": rows, "counts": summarise(rows),
           "budget_seconds": a.timeout, "retry_factor": (RETRY_FACTOR if a.retry_timeouts else None),
           "flips_from": frm_cmp, "flips": flips, "rendered_from": a.frm,
           # What this machine handed the blocks. It is not neutral: a venv on PATH makes a
           # block that would fail on `No module named pytest` get further and fail later,
           # which is a different finding. Written down so the reading can be re-taken.
           "env": {"PATH_head": os.environ.get("PATH", "").split(":")[:2],
                   "GITHUB_TOKEN": "removed from the copy",
                   "GITHUB_STEP_SUMMARY": "a file this tool owns",
                   "cwd": "a --shared clone of the repository"}}
    if a.out and not a.frm:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("wrote %s (%d rows)" % (a.out, len(rows)))
    if a.markdown:
        sys.stdout.write(as_markdown(rows))
    elif a.json:
        json.dump(doc, sys.stdout, indent=2, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
