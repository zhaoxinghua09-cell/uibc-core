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

Round 71 splits that hole in two, because a payload now contains a job that produced no
steps without being skipped (`48333622025`: `test-macos` was cancelled with no runner,
0 steps). "Not run because its `if:` said so" and "not run because no machine came" are
different facts about a pipeline, and a single list called `unsampled` reads as the first
one whichever happened:

  steps_never_ran [{"job", "why"}] - a definition whose instances had a conclusion other
                  than `skipped` and produced no steps at all.

Nothing here touches the network: it reads the gzipped payload already committed.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "jobs")
CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")
DIGESTS = os.path.join(FIXTURES, "ci-workflow-digests.json")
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


def step_digest(body):
    """A short fingerprint of *what a step runs*, not what it is called.

    The body is dedented, line endings are normalised and trailing blank lines are dropped,
    so re-indenting a heredoc does not move the digest; changing a command does. Eight hex
    characters are enough here because the question is "is this the same text", not "is this
    unforgeable".
    """
    lines = [line.rstrip() for line in body.replace("\r\n", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    first = min((len(line) - len(line.lstrip()) for line in lines if line.strip()), default=0)
    text = "\n".join(line[first:] if line.strip() else "" for line in lines)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _strip_comment(line):
    """Drop a trailing `# ...` comment and the whitespace before it.

    Round 70: three normalisers (uses ref, with body, matrix body) each handled comments
    their own way - one split on `#`, one dropped comment-only lines, one did nothing for
    inline comments. Changing a comment then moved a digest, which is noise: a comment is
    not what the job runs.
    """
    return re.sub(r"(^|\s)#.*$", "", line).rstrip()


def _blocks(path):
    """Yield (job definition, [lines of one step]) for every step in the workflow."""
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    start = [i for i, line in enumerate(lines) if line.strip() == "jobs:"][0]
    order, cur, block = [], None, []
    for line in lines[start + 1:]:
        m = re.match(r"^  ([A-Za-z0-9_\-]+):\s*$", line)
        if m:
            if cur:
                order.append((cur, block))
            cur, block = m.group(1), []
            continue
        if cur is None:
            continue
        if re.match(r"^      - ", line):
            order.append((cur, block))
            block = [line]
            continue
        block.append(line)
    if cur:
        order.append((cur, block))
    for job, text in order:
        # a job's preamble (`runs-on:`, `strategy:`) arrives as a block that is not a step
        if job and text and text[0].startswith("      - "):
            yield job, text


def _run_body(text):
    """The `run:` body of a step: everything deeper than the `run:` key, dedented later."""
    run_at = [i for i, line in enumerate(text) if re.match(r"^\s+run:\s*(\||>)", line)]
    if run_at:
        body, indent = [], None
        for line in text[run_at[0] + 1:]:
            if not line.strip():
                body.append("")
                continue
            this = len(line) - len(line.lstrip())
            if indent is None:
                if this <= 6:
                    break
                indent = this
            if this < indent:
                break
            body.append(line)
        return "\n".join(body)
    one = [line for line in text if re.match(r"^\s+run:\s*[^|>]", line)]
    return one[0].split("run:", 1)[1] if one else None


def _with_body(text):
    """The `with:` block of a step, as sorted `key=value` lines.

    Round 68: an action is pinned by its sha, but the *parameters* it is given are not
    covered by that - `python-version: "3.13"` under the same pinned setup-python runs a
    different interpreter, and nothing in a digest of the `run:` bodies would notice. So
    the parameters get their own fingerprint, normalised (strip, sort keys) so that
    re-ordering keys does not move it while changing a value does.
    """
    with_at = [i for i, line in enumerate(text) if re.match(r"^\s+with:\s*$", line)]
    if not with_at:
        return None
    indent, body = None, []
    for line in text[with_at[0] + 1:]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        this = len(line) - len(line.lstrip())
        if indent is None:
            if this <= 6:
                break
            indent = this
        if this < indent:
            break
        body.append(_strip_comment(line.strip()))
    pairs = []
    for line in body:
        key, _, value = line.partition(":")
        pairs.append("%s=%s" % (key.strip(), value.strip()))
    return "\n".join(sorted(pairs)) if pairs else None


JOB_KEYS = ("env", "if", "continue-on-error")


def _settings_body(path):
    """{job definition: normalised lines of the job-level env / if / continue-on-error}.

    Round 70. The step rows say what each step is given; they say nothing about the job
    that contains it. `if: always()` vs `if: success()` decides whether the verdict job
    runs at all when something above failed - and a job that never runs cannot turn red.
    `continue-on-error` decides whether its failure counts. Neither is a step, so neither
    was in any digest.
    """
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    out, cur, key, indent = {}, None, None, None
    for line in lines:
        m = re.match(r"^  ([A-Za-z0-9_\-]+):\s*$", line)
        if m:
            cur, key, indent = m.group(1), None, None
            out.setdefault(cur, [])
            continue
        if cur is None or not line.strip():
            continue
        this = len(line) - len(line.lstrip())
        km = re.match(r"^    (%s):\s*(.*)$" % "|".join(JOB_KEYS), line)
        if km:
            key, indent = km.group(1), this
            value = _strip_comment(km.group(2)).strip()
            out[cur].append("%s=%s" % (key, value))
            continue
        if key and indent is not None and this > indent:
            value = _strip_comment(line.strip())
            if value:
                out[cur].append("%s.%s" % (key, value))
            continue
        if this <= 4:
            key, indent = None, None
    return {job: "\n".join(sorted(body)) for job, body in out.items() if body}


def settings(path=CI):
    """{job definition: sha256[:8] of its job-level env / if / continue-on-error, or None}."""
    if not os.path.exists(path):
        raise SystemExit("no workflow at %s - this runs in a git clone, not in an sdist" % path)
    jobs = {j for j, _ in _blocks(path)}
    body = _settings_body(path)
    return {job: (step_digest(body[job]) if job in body else None) for job in sorted(jobs)}


def _matrix_body(path):
    """{job definition: the `matrix:` block, as normalised lines} - None when it has none.

    Round 69: the `with_digest` of a step can say `python-version: ${{ matrix.python-version }}`
    and stay identical while the list it reads changes. The expression is what the workflow
    writes; the list is what the job actually runs. So the list gets its own fingerprint.
    """
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    jobs = {}
    cur, block = None, []
    for line in lines:
        m = re.match(r"^  ([A-Za-z0-9_\-]+):\s*$", line)
        if m:
            if cur:
                jobs[cur] = block
            cur, block = m.group(1), []
            continue
        if cur is not None:
            block.append(line)
    if cur:
        jobs[cur] = block
    out = {}
    for job, text in jobs.items():
        at = [i for i, line in enumerate(text) if re.match(r"^      matrix:\s*$", line)]
        if not at:
            continue
        body, indent = [], None
        for line in text[at[0] + 1:]:
            if not line.strip() or line.strip().startswith("#"):
                continue
            stripped = _strip_comment(line.strip())
            if not stripped:
                continue
            this = len(line) - len(line.lstrip())
            if indent is None:
                if this < 8:
                    break
                indent = this
            if this < indent:
                break
            body.append(stripped)
        out[job] = "\n".join(sorted(body)) if body else None
    return out


def matrices(path=CI):
    """{job definition: sha256[:8] of its normalised matrix block, or None}."""
    if not os.path.exists(path):
        raise SystemExit("no workflow at %s - this runs in a git clone, not in an sdist" % path)
    return {job: (step_digest(body) if body else None)
            for job, body in sorted(_matrix_body(path).items())}


def workflow_steps(path=CI):
    """{job definition: [row]} where a row says what that step is and what it does.

    row = {"step": name, "uses": "owner/repo" or None, "uses_sha": 40-hex or None,
           "digest": sha256[:8] of the run: body (None for a `uses:` step),
           "with_digest": sha256[:8] of its `with:` block (None when it has none)}

    Read as text: pyyaml is not a dependency of this package and this is the third place a
    workflow is read that way. A step begins at the six-space indent.
    """
    if not os.path.exists(path):
        raise SystemExit("no workflow at %s - this runs in a git clone, not in an sdist" % path)
    out = {}
    for job, text in _blocks(path):
        name = re.search(r"^      - name:\s*(.+)$", text[0])
        step = name.group(1).strip() if name else None
        # only a line that *is* the key counts: a `run:` body or a comment may contain the
        # word (`# the same extra the test job uses: ...`), and that is not an action step
        uses = [line for line in text if re.match(r"^\s*(-\s*)?uses:\s*\S", line)]
        row = {"step": step, "uses": None, "uses_sha": None, "digest": None, "with_digest": None}
        if uses:
            pass
            ref = _strip_comment(uses[0].split("uses:", 1)[1]).strip()
            at = ref.rpartition("@")[0]
            sha = ref.rpartition("@")[2]
            row["uses"] = at or ref
            row["uses_sha"] = sha if re.fullmatch(r"[0-9a-f]{40}", sha) else ref
            row["with_digest"] = step_digest(_with_body(text)) if _with_body(text) else None
        else:
            if step is None:
                # `- uses:` with no `name:` - an action step, and it is still a step whose
                # action sha can change under a green run
                out.setdefault(job, []).append(row)
                continue
            body = _run_body(text)
            row["digest"] = step_digest(body) if body else None
        out.setdefault(job, []).append(row)
    return out


def digests(path=CI):
    return {
        "schema": "uibc-ci-steps/4",
        "note": "What each named step of .github/workflows/ci.yml is and does: the run: body "
                "it executes, the action it calls with its 40-hex sha, and the `with:` "
                "parameters that action receives, the values the matrix expands to, and the "
                "job-level env / if / continue-on-error. Written when a jobs payload was "
                "taken in; "
                "compared with the workflow as it is now, so a step whose name did not change "
                "but whose command, action or parameters did turns red.",
        "jobs": {job: steps for job, steps in sorted(workflow_steps(path).items())},
        "matrices": matrices(path),
        "settings": settings(path),
    }


def _definition(name):
    return re.sub(r"\s*\(.*\)$", "", name)


def _ran_steps(job):
    return [normalise(s["name"]) for s in job.get("steps", [])
            if not s["name"].startswith(RUNNER_NOISE)]


def _never_ran_why(jobs):
    """One sentence for "this job concluded something without taking a single step"."""
    names = sorted({(j.get("conclusion") or j.get("status") or "pending") for j in jobs})
    runners = sorted({(j.get("runner_name") or "") for j in jobs})
    if names == ["cancelled"] and runners == [""]:
        return "cancelled with no runner named, and no step ever ran"
    if names == ["cancelled"]:
        return "cancelled after a runner (%s) had it, and no step ever ran" % runners[0]
    return "%s, and no step ever ran" % "/".join(names)


def run_conclusion_from(doc, run):
    """Read the colour out of a `/actions/runs/<id>` answer, or refuse.

    Round 82 made fetching that answer one command. Round 83 makes the answer usable: the
    sidecar can state the colour, and `run_conclusion_at` says which moment it was read.
    Two things are refused rather than guessed - an answer that is not this run's, and a
    run that has not finished (`conclusion` null), because "no conclusion yet" is a
    different fact from "green" and must not be stored as one.
    """
    if str(doc.get("id", "")) != str(run):
        raise SystemExit("a run answer for %r was offered to fixture %s"
                         % (doc.get("id"), run))
    conclusion = doc.get("conclusion")
    if not conclusion:
        raise SystemExit("run %s has no conclusion yet (%r); a running run is not a colour"
                         % (run, doc.get("status")))
    at = doc.get("updated_at") or doc.get("created_at")
    if not at:
        raise SystemExit("run %s carries no timestamp to say when it was read" % run)
    return conclusion, at


def derive(run_dir, run, run_answer=None):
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
        "steps_never_ran": [],
        "sidecar": 6,
        # The jobs answer does not carry the run's own colour. Every `agreement` this
        # project prints is therefore "the jobs" vs "a conclusion written beside them",
        # and round 79 makes the absence a field instead of a habit: `null` plus the
        # reason. Round 83 adds the other half of the same field: given the `/runs/<id>`
        # answer, the colour and the moment are recorded here - and the reason disappears,
        # because there is no longer anything to explain away.
        "run_conclusion": None,
        "run_conclusion_at": None,
        "run_conclusion_why": ("the /runs/<id>/jobs answer carries jobs, not the run's "
                               "conclusion; the colour is recorded in readouts, not here"),
    }
    if run_answer is not None:
        conclusion, at = run_conclusion_from(run_answer, run)
        out["run_conclusion"] = conclusion
        out["run_conclusion_at"] = at
        out["run_conclusion_why"] = None
    by_def = {}
    for j in doc["jobs"]:
        by_def.setdefault(_definition(j["name"]), []).append(j)
    for definition, jobs in sorted(by_def.items()):
        ran = [_ran_steps(j) for j in jobs if j.get("conclusion") != "skipped" and j.get("steps")]
        if not ran:
            ran_out = [j for j in jobs if j.get("conclusion") != "skipped"]
            if ran_out:
                out["steps_never_ran"].append({"job": definition, "why": _never_ran_why(ran_out)})
            else:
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
    ap.add_argument("--run-answer", metavar="FILE",
                    help="a /actions/runs/<id> answer; --write records its colour")
    ap.add_argument("--run-answers", metavar="DIR",
                    help="a directory of /actions/runs/<id> answers, one per payload; --write "
                         "records every colour. A single answer and a directory are both "
                         "allowed; with a directory an answer whose run has no fixture here is "
                         "refused, and a fixture without an answer keeps its null and its why")
    ap.add_argument("--digests", action="store_true",
                    help="rewrite ci-workflow-digests.json from the workflow as it is now")
    args = ap.parse_args()
    if args.digests:
        with open(DIGESTS, "w", encoding="utf-8") as fh:
            json.dump(digests(), fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("wrote %s" % os.path.basename(DIGESTS))
        return 0
    if not (args.check or args.write):
        print("usage: jobs_fixture_sidecar.py --check | --write [--run-answer FILE] | --digests",
              file=sys.stderr)
        return 2
    runs = sorted({re.match(r"jobs-(\d+)\.json\.gz$", n).group(1)
                   for n in os.listdir(FIXTURES) if re.match(r"jobs-(\d+)\.json\.gz$", n)})
    if (args.run_answer or args.run_answers) and not args.write:
        print("--run-answer/--run-answers only mean something with --write", file=sys.stderr)
        return 2
    answers = {}
    if args.run_answer:
        with open(args.run_answer, encoding="utf-8") as fh:
            answer = json.load(fh)
        if str(answer.get("id", "")) not in runs:
            print("this answer is run %r, which has no fixture here" % answer.get("id"),
                  file=sys.stderr)
            return 2
        answers[str(answer["id"])] = answer
    if args.run_answers:
        # Round 92: sixteen answers, sixteen payloads. Applying them one at a time through
        # --run-answer rewrote every sidecar on every call and erased the colours written by
        # the previous call, because each call derived from scratch. A directory is the shape
        # that makes "all of them" one operation instead of sixteen that fight each other.
        import glob
        for path in sorted(glob.glob(os.path.join(args.run_answers, "run-*.json"))):
            with open(path, encoding="utf-8") as fh:
                answer = json.load(fh)
            key = str(answer.get("id", ""))
            if key not in runs:
                print("this answer is run %r, which has no fixture here" % key, file=sys.stderr)
                return 2
            answers[key] = answer
    bad = 0
    for run in runs:
        fresh = derive(FIXTURES, run, answers.get(run))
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
