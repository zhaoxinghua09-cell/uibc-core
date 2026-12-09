"""Regenerate the fixture sidecars from the payloads that sit next to them.

Why this exists: the sidecar used to be written by hand, one JSON object at a time, and a
hand-written sidecar is the one file in the set that nothing checks. Every field it holds
is derivable from the payload (bytes, sha256, run id, job definitions, step names), so the
derivation belongs in a program that can be re-run: `--check` says whether the sidecars on
disk still say what the payloads say, and `--write` rewrites them.

Round 66 adds two fields, and they are the reason for the tool:

  steps           {job definition: [step names that actually ran, in order]} - the runner
                  injects `Set up job`, `Run actions/<action>@<sha>` and `Post ...`; those
                  are removed, so what is left is what `ci.yml` named.
  steps_unsampled [job definitions the payload cannot speak for] - a skipped job comes back
                  with an empty `steps` array, so the API never shows what it *would* have
                  run. A fixture must say that out loud instead of leaving a hole.

Nothing here touches the network: it reads the gzipped payload already committed.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import sys

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "tests", "fixtures", "jobs")
RUNNER_NOISE = ("Set up job", "Complete job", "Post ")


def normalise(name):
    """One spelling for a step name, so a matrix and the workflow can be compared.

    `test (3.10)` and `test (3.11)` run the same job with different versions, and the runner
    resolves `${{ matrix.python-version }}` before naming the step, so the payload says
    "Set up Python 3.10" where `ci.yml` says "Set up Python ${{ matrix.python-version }}".
    Both sides lose the version: `X` stands for "a value the matrix substituted".
    """
    name = re.sub(r"\$\{\{[^}]*\}\}", "X", name)
    name = re.sub(r"\b\d+(?:\.\d+)+\b", "X", name)
    return re.sub(r"\s+", " ", name).strip()


def _definition(name):
    return re.sub(r"\s*\(.*\)$", "", name)


def _ran_steps(job):
    return [normalise(s["name"]) for s in job.get("steps", [])
            if not s["name"].startswith(RUNNER_NOISE)]


def derive(run_dir, run):
    payload_path = os.path.join(run_dir, "jobs-%s.json.gz" % run)
    with gzip.open(payload_path, "rb") as fh:
        raw = fh.read()
    doc = json.loads(raw)
    heads = {j.get("head_sha", "") for j in doc["jobs"]}
    if len(heads) != 1:
        raise SystemExit("a payload must come from one head, found %s" % sorted(heads))
    out = {
        "run": run,
        "head": sorted(heads)[0][:7],
        "api": ("https://api.github.com/repos/UIBC/uibc-core/actions/runs/%s/jobs?per_page=40" % run),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "total_count": doc["total_count"],
        "instances": len(doc["jobs"]),
        "job_definitions": sorted({_definition(j["name"]) for j in doc["jobs"]}),
        "steps": {},
        "steps_unsampled": [],
        "sidecar": 3,
    }
    by_def = {}
    for j in doc["jobs"]:
        by_def.setdefault(_definition(j["name"]), []).append(j)
    for definition, jobs in sorted(by_def.items()):
        ran = [_ran_steps(j) for j in jobs if j.get("conclusion") != "skipped" and j.get("steps")]
        if not ran:
            out["steps_unsampled"].append(definition)
            continue
        first = ran[0]
        for other in ran[1:]:
            if other != first:
                raise SystemExit("two instances of %s ran different steps - the payload "
                                 "cannot back a single step list" % definition)
        out["steps"][definition] = first
    return out


def _existing(run_dir, run):
    path = os.path.join(run_dir, "jobs-%s.provenance.json" % run)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if a sidecar disagrees with the payload beside it")
    ap.add_argument("--write", action="store_true", help="rewrite the sidecars")
    args = ap.parse_args()
    if not (args.check or args.write):
        print("usage: jobs_fixture_sidecar.py --check | --write", file=sys.stderr)
        return 2
    runs = sorted({re.match(r"jobs-(\d+)\.json\.gz$", n).group(1)
                   for n in os.listdir(FIXTURES) if re.match(r"jobs-(\d+)\.json\.gz$", n)})
    bad = 0
    for run in runs:
        fresh = derive(FIXTURES, run)
        old = _existing(FIXTURES, run)
        # `fetched` is the one field that cannot be derived from the bytes; keep what is on
        # disk rather than inventing a date the payload does not carry.
        if old.get("fetched"):
            fresh = dict(fresh, fetched=old["fetched"])
        if args.write:
            path = os.path.join(FIXTURES, "jobs-%s.provenance.json" % run)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(fresh, fh, indent=2, sort_keys=True)
                fh.write("\n")
            print("wrote %s" % os.path.basename(path))
        elif old != fresh:
            bad += 1
            keys = sorted(k for k in set(old) | set(fresh) if old.get(k) != fresh.get(k))
            print("sidecar disagrees with payload for %s: %s" % (run, keys))
    if args.check:
        print("SIDECAR-CHECK %s: %d payload(s), %d disagreement(s)"
              % ("FAIL" if bad else "OK", len(runs), bad))
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
