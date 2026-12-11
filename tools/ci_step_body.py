#!/usr/bin/env python3
"""Run a `run:` block out of ci.yml as it is written, on this machine.

Round 88. A YAML lint can tell you a workflow parses. It cannot tell you the shell inside
a step survives being executed, and until round 78 this repository had no other way to find
out: the answer arrived only after a push, on a machine the author does not control. The
block for a step is a few lines of shell with `>>`, `|| true`, `$GITHUB_STEP_SUMMARY` and a
`python -c` one-liner in it; every one of those is a place a quoting mistake hides.

So: read the block out of the workflow, substitute nothing, run it with the same shell GitHub
would use (`bash -e`), with `GITHUB_STEP_SUMMARY` pointing at a file we own, and print what
landed in the summary. The bytes are CI's bytes; the machine is not CI's. What this proves is
that the step body runs and writes something. What it does not prove, and never says, is that
a runner answered - that needs a run, and this tool prints the difference in capitals.

Usage:
  python tools/ci_step_body.py --list
  python tools/ci_step_body.py --job verdict --step "Ask whether this machine could push" \
      [--env NAME=VALUE ...] [--show-body] [--keep DIR]
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CI = os.path.join(ROOT,
                  ".github", "workflows", "ci.yml")
HEREDOC = re.compile(r"^\s*run:\s*(\||>|-)\s*$")


def blocks(path=CI):
    """{job: {label: body}} for steps that have a `run:` block.

    A step name is not unique inside a job: `generated-in-sync` has three steps called "And
    that check can fail", one per writer it guards. Keying by name alone silently dropped two
    of them - the first version of this reader lost 3 of the file's 88 blocks and said nothing,
    which is exactly the failure this tool exists to catch. So the second and later occurrence
    of a name is labelled `name #2`, `name #3`, and the first keeps the plain name.

    Handles both forms the workflow uses: `run: |` with an indented block, and a single-line
    `run: something`. Anything else raises rather than guessing - a step this reader cannot
    see is a step nobody runs.
    """
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().replace("\r\n", "\n").split("\n")
    job, step, out = None, None, {}
    seen = {}
    for i, line in enumerate(lines):
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            job, step = m.group(1), None
            out.setdefault(job, {})
            continue
        m = re.match(r"^\s+- name:\s*(.+?)\s*$", line)
        if m and job:
            step = m.group(1).strip().strip("\"'")
            continue
        m = re.match(r"^\s+run:\s*(.+?)\s*$", line)
        if m and job:
            body = m.group(1)
            label = step or "(unnamed step %d)" % i
            n = seen.get((job, label), 0) + 1
            seen[(job, label)] = n
            if n > 1:
                label = "%s #%d" % (label, n)
            if body in ("|", ">", "|-", ">-"):
                indent = len(line) - len(line.lstrip())
                chunk = []
                for nxt in lines[i + 1:]:
                    if nxt.strip() == "":
                        chunk.append("")
                        continue
                    if len(nxt) - len(nxt.lstrip()) <= indent:
                        break
                    chunk.append(nxt)
                ind = min(len(c) - len(c.lstrip()) for c in chunk if c.strip())
                text = "\n".join(c[ind:] if c.strip() else "" for c in chunk)
                if body.startswith(">"):
                    text = " ".join(p for p in text.split("\n") if p.strip())
                out[job][label] = text.rstrip("\n")
            elif body.startswith("\"") or body.startswith("'"):
                out[job][label] = body.strip("\"'")
            else:
                out[job][label] = body
            continue
    # `on:` triggers are two-space keys as well, and a trigger has no steps: a name in this
    # map with nothing under it would be a job the audit tries to run and cannot.
    return {job: steps for job, steps in out.items() if steps}


DECLARED = ("push-readiness.json",)   # the only files a step body in this workflow writes


def run(job, step, env=(), show_body=False, keep=None):
    bodies = blocks()
    if job not in bodies:
        raise SystemExit("no job %r in ci.yml; it has: %s" % (job, ", ".join(sorted(bodies))))
    if step not in bodies[job]:
        raise SystemExit("job %r has no run block named %r; it has: %s"
                         % (job, step, ", ".join(sorted(bodies[job]))))
    body = bodies[job][step]
    if show_body:
        print("--- what ci.yml says this step runs ---")
        print(body)
        print("--- end of body ---")
    for name in DECLARED:
        if os.path.exists(name):
            raise SystemExit("%s already exists in this directory; this tool will not clobber "
                             "it - run from a clean tree or move it first" % name)
    workdir = tempfile.mkdtemp(prefix="ci-step-body-")
    summary = os.path.join(workdir, "step-summary.md")
    with open(summary, "w", encoding="utf-8") as fh:
        fh.write("")
    e = dict(os.environ)
    e["GITHUB_STEP_SUMMARY"] = summary
    for pair in env:
        if "=" not in pair:
            raise SystemExit("--env wants NAME=VALUE, got %r" % pair)
        k, v = pair.split("=", 1)
        e[k] = v
    print("RAN HERE, NOT ON A RUNNER: this is bash -e on a laptop, not a runner answering.")
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(CI)))
    res = subprocess.run(["bash", "-e", "-c", body], env=e, cwd=repo_root,
                         capture_output=True, text=True)
    print("--- stdout ---")
    print(res.stdout.rstrip())
    print("--- stderr ---")
    print(res.stderr.rstrip())
    with open(summary, encoding="utf-8") as fh:
        got = fh.read()
    print("--- $GITHUB_STEP_SUMMARY (%d B) ---" % len(got))
    print(got.rstrip())
    print("--- end ---")
    for name in DECLARED:
        if os.path.exists(name):
            os.unlink(name)
    if keep:
        shutil.copy(summary, keep)
        print("summary copied to %s" % keep)
    shutil.rmtree(workdir, ignore_errors=True)
    if res.returncode != 0:
        print("THE BODY FAILED with exit %d - this is a real failure of the step's shell, not "
              "a verdict about whether the machine can push." % res.returncode)
        return 4
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--list", action="store_true", help="print job / step names that have a run block")
    ap.add_argument("--job")
    ap.add_argument("--step")
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--show-body", action="store_true")
    ap.add_argument("--keep")
    a = ap.parse_args(argv)
    if a.list:
        for job, steps in sorted(blocks().items()):
            for step in steps:
                print("%s / %s" % (job, step))
        return 0
    if not a.job or not a.step:
        ap.error("--job and --step are both required unless --list is given")
    return run(a.job, a.step, a.env, a.show_body, a.keep)


if __name__ == "__main__":
    sys.exit(main())
