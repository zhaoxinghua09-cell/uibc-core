"""Does the probe command itself run on more than one platform?

TC-4 states the problem: probe strings are handed to the platform shell, and
quoting and path rules differ between POSIX sh and cmd.exe. Saying "handled"
requires a place where the command is actually executed under both, not an
argument that it probably works.

Three checks, all offline, each able to fail:

  1. two-families  ci.yml defines jobs on at least two distinct runner families
  2. same-tool     tools/recheck.py is reached by a step of a job in each family
  3. not-echoed    the step runs it, rather than printing it for a human to run

What changed on 2026-12-07, and why the second check is no longer `same-command`:

The Ubuntu leg now says `make ci-recheck`; the Windows leg still says
`python tools/recheck.py`. The tool is the same, the string is not. The old check
compared step text, so it went red - correctly, by its own definition - and that
redness travelled: TC-4's probe *is* this script, so the crosswalk recheck read
the new CI as an OVERCLAIM and the tool-contract verdict digest moved. A cosmetic
YAML edit changing a crosswalk verdict is the kind of coupling this project keeps
finding late; this time the gate found it before the push.

Rather than restore the old spelling (the Windows leg exists precisely to run
under cmd.exe, where assuming `make` would be a new unstated dependency), the
check resolves `make <target>` through the Makefile and reports the spelling each
family uses. It asserts the narrower thing it can still assert: the same tool
runs in both families. It does NOT assert that both shells execute the same
string, and it prints that limit in its own output.

Reads two files and nothing else. It cannot exercise macOS or a third shell.

Usage: python tools/probe_platform_matrix.py [--workflow PATH] [--makefile PATH]
Exit 0 when all three hold, 1 otherwise.
"""
from __future__ import annotations

import argparse
import re
import sys

WORKFLOW = ".github/workflows/ci.yml"
MAKEFILE = "Makefile"
COMMAND = "tools/recheck.py"


def make_targets(text):
    """{target: [recipe lines]} - one-line recipes, which is what a CI step can call."""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+):(?!=)", line)
        if m:
            cur = m.group(1)
            out.setdefault(cur, [])
            continue
        if line.startswith("\t"):
            if cur is not None:
                out[cur].append(line.strip())
        elif line.strip():
            cur = None
    return out


def _reaches(command, targets, depth=2):
    """Does running `command` reach COMMAND, one or two make hops down?"""
    command = command.strip()
    # Recipes spell the interpreter as $(PYTHON); CI steps spell it `python`. Both run
    # the tool, so both count - the point is the tool, not the variable that names it.
    if COMMAND in command and re.match(r"^(python3?|\$\(PYTHON\))(\s|$)", command):
        return True
    m = re.match(r"^make\s+([A-Za-z0-9_.\-]+)$", command)
    if m and depth:
        for recipe in targets.get(m.group(1), []):
            if _reaches(recipe, targets, depth - 1):
                return True
    return False


def parse(text, targets=None):
    """Return {family: {"jobs": [...], "reaches": bool, "echoes": bool, "spelling": [...]}}."""
    targets = targets or {}
    families = {}
    job = None
    family = None
    for line in text.splitlines():
        m = re.match(r"^\s{2}([A-Za-z0-9_.-]+):\s*$", line)
        if m:
            job = m.group(1)
            family = None
            continue
        m = re.match(r"^\s+runs-on:\s*(\S+)", line)
        if m and job:
            family = m.group(1).strip("'\"")
            families.setdefault(family, {"jobs": [], "reaches": False,
                                         "echoes": False, "spelling": []})
            families[family]["jobs"].append(job)
            continue
        if not family:
            continue
        stripped = line.strip()
        if not (stripped.startswith("run:") or stripped.startswith("- run:")):
            continue
        body = re.sub(r"^-?\s*run:\s*", "", stripped)
        if body.startswith("echo") and COMMAND in body:
            families[family]["echoes"] = True
        elif _reaches(body, targets):
            families[family]["reaches"] = True
            if body not in families[family]["spelling"]:
                families[family]["spelling"].append(body)
    return families


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--workflow", default=WORKFLOW)
    ap.add_argument("--makefile", default=MAKEFILE)
    args = ap.parse_args(argv)

    try:
        text = open(args.workflow, encoding="utf-8").read()
    except OSError as exc:
        print("cannot read %s: %s" % (args.workflow, exc))
        return 1
    try:
        targets = make_targets(open(args.makefile, encoding="utf-8").read())
    except OSError:
        # No Makefile is not an error: nothing to resolve, so a `make x` step does not
        # reach the command and the check reports that instead of guessing.
        targets = {}

    fams = parse(text, targets)
    linux = [f for f in fams if f.startswith("ubuntu")]
    win = [f for f in fams if f.startswith("windows")]
    ok = {"two-families": bool(linux and win),
          "same-tool": any(fams[f]["reaches"] for f in linux) and
                       any(fams[f]["reaches"] for f in win),
          "not-echoed": not any(fams[f]["echoes"] for f in fams)}

    for k, v in ok.items():
        print("%s: %s" % (k, "PASS" if v else "FAIL"))
    for f in sorted(fams):
        print("spelling %s: %s" % (f, " | ".join(fams[f]["spelling"]) or "(not reached)"))
    print("families: %s" % ", ".join(sorted(fams)))
    print("not asserted: that the two shells execute the same string, only the same tool")
    print("not exercised here: macOS, and any shell that is neither posix-sh nor cmd.exe")
    return 0 if all(ok.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
