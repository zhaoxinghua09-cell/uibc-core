"""The verdict has to be pinned to real payloads, and a payload has to say where it came from.

Round 63 produced three numbers that only lived in `/tmp`: red 6 / green 20 / green 20, read
from three runs' jobs answers. A machine that did not have those files could re-derive the
numbers from the API - if it had a token - or not at all. So the three answers are here,
gzipped, next to a sidecar that states what the file is supposed to be: which run, which
head, how many bytes, which sha256, and how the tool must read it.

That splits one claim into two checks:

  provenance  the file is the bytes GitHub answered with - bytes and sha256 must match the
              sidecar, and the run id inside the payload must match its own name. A fixture
              edited by hand to make a test pass stops being that run's answer.
  reading     the numbers the tool produces from those bytes must be exactly the numbers
              round 63 reported. If `_failed_step`, the skip declaration or the ignore rule
              drifts, this goes red instead of the next round rediscovering it by eye.

No network: everything here is on disk, which is the point - the reading is recomputable on
a machine with no token and no access to the API.
"""

import gzip
import hashlib
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "jobs")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import job_verdicts  # noqa: E402
import jobs_fixture_sidecar  # noqa: E402

DECLARED = ["reseal-gate", "pin-recompute", "chase-nightly"]

# run -> (head, judged, green, declared-skip, red, exit code)
EXPECTED = {
    "48198944036": ("53503b6", 23, 14, 3, 6, 1),
    "48209932105": ("7990ad2", 23, 20, 3, 0, 0),
    "48214753000": ("4d4f7dc", 23, 20, 3, 0, 0),
    "48257346067": ("736398a", 23, 20, 3, 0, 0),
}

# The steps round 63 named, as (job, step number, step name). Nothing else may appear.
RED_STEPS = {
    "48198944036": [
        ("test (3.10)", 7, "The CI test leg, as the Makefile defines it"),
        ("test (3.11)", 7, "The CI test leg, as the Makefile defines it"),
        ("test (3.12)", 7, "The CI test leg, as the Makefile defines it"),
        ("test (3.13)", 7, "The CI test leg, as the Makefile defines it"),
        ("sdist-self-check", 5, "Run the suite from the unpacked archive"),
        ("test-macos", 8, "Run the suite"),
    ],
}


def runs():
    if not os.path.isdir(FIXTURES):
        pytest.skip("this archive carries no tests/fixtures/jobs, so the pinned payloads "
                    "are not here - the check runs in a git clone, not in an sdist")
    return sorted(EXPECTED)


def _payload(run):
    with gzip.open(os.path.join(FIXTURES, "jobs-%s.json.gz" % run), "rb") as fh:
        return fh.read()


def _provenance(run):
    with open(os.path.join(FIXTURES, "jobs-%s.provenance.json" % run), encoding="utf-8") as fh:
        return json.load(fh)


@pytest.mark.parametrize("run", runs())
def test_the_fixture_is_the_bytes_its_sidecar_claims(run):
    raw = _payload(run)
    prov = _provenance(run)
    assert len(raw) == prov["bytes"], "byte count drifted from the sidecar"
    assert hashlib.sha256(raw).hexdigest() == prov["sha256"], "the payload is not the one fetched"
    assert prov["api"].endswith("/runs/%s/jobs?per_page=40" % run), prov["api"]


@pytest.mark.parametrize("run", runs())
def test_the_run_inside_the_payload_is_the_run_in_the_filename(run):
    doc = json.loads(_payload(run).decode("utf-8"))
    assert doc["total_count"] == len(doc["jobs"]) == 24, "not every job of the run is in the fixture"
    assert {j["run_id"] for j in doc["jobs"]} == {int(run)}, "the payload belongs to another run"
    assert _provenance(run)["head"] == doc["jobs"][0]["head_sha"][:7]


@pytest.mark.parametrize("run", runs())
def test_the_tool_still_reads_this_payload_the_way_round_63_did(run):
    head, judged, green, skip, red, code = EXPECTED[run]
    doc = job_verdicts.verdicts(
        job_verdicts._drop(job_verdicts._jobs(json.loads(_payload(run))), ["verdict"]), DECLARED)
    assert doc["jobs"] == judged, "the judge itself must not be counted"
    want = {"green": green, "declared-skip": skip}
    if red:
        want["red"] = red
    assert doc["counts"] == want, doc["counts"]
    assert doc["code"] == code
    assert _provenance(run)["head"] == head


@pytest.mark.parametrize("run", runs())
def test_a_red_job_is_named_by_the_step_the_log_would_have_shown(run):
    doc = job_verdicts.verdicts(
        job_verdicts._drop(job_verdicts._jobs(json.loads(_payload(run))), ["verdict"]), DECLARED)
    got = sorted((r["job"], r["step"], r["why"].split(": ", 1)[1])
                 for r in doc["rows"] if r["verdict"] == "red")
    want = sorted(RED_STEPS.get(run, []))
    assert got == want, "the named steps moved"
    for r in doc["rows"]:
        if r["verdict"] != "red":
            assert r["step"] is None, "%s is %s and carries a step number" % (r["job"], r["verdict"])


@pytest.mark.parametrize("run", runs())
def test_the_command_says_out_loud_when_the_judge_is_in_the_dump(run):
    """A relabelled red 7 looks exactly like a red 7 that is only about the code."""
    d = tempfile.mkdtemp()
    path = os.path.join(d, "jobs-%s.json" % run)
    with open(path, "wb") as out:
        out.write(_payload(run))
    try:
        loose = subprocess.run([sys.executable, "tools/job_verdicts.py", path,
                                "--expect-skip", "reseal-gate", "--expect-skip", "pin-recompute",
                                "--expect-skip", "chase-nightly"], cwd=ROOT,
                               capture_output=True, text=True)
        strict = subprocess.run([sys.executable, "tools/job_verdicts.py", path, "--ignore", "verdict",
                                 "--expect-skip", "reseal-gate", "--expect-skip", "pin-recompute",
                                 "--expect-skip", "chase-nightly"], cwd=ROOT,
                                capture_output=True, text=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert "contains the `verdict` job" in loose.stderr, "the note is missing when it matters"
    assert "contains the `verdict` job" not in strict.stderr, "the note fires even when ignored"
    # The note changes no number; the flag does: one more job is judged without it.
    assert "23 job(s)" in strict.stdout
    assert "24 job(s)" in loose.stdout
    assert loose.returncode == strict.returncode == EXPECTED[run][5]


def _workflow_jobs():
    """The current workflow's job definitions - the thing a fixture describes.

    Read as text for the same reason `test_ci_verdict_job.py` does: pyyaml is not a
    dependency of this package, and reading `.github/workflows/ci.yml` with a YAML
    parser would mean pinning and attesting a second library to answer one question.
    """
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    if not os.path.exists(path):
        pytest.skip("this archive is an sdist and carries no .github/, so the workflow "
                    "cannot be read here - the staleness check runs in a git clone")
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    start = [i for i, line in enumerate(lines) if line.strip() == "jobs:"][0]
    return sorted(m.group(1) for m in (re.match(r"^  ([A-Za-z0-9_\-]+):\s*$", line)
                                       for line in lines[start + 1:]) if m)


@pytest.mark.parametrize("run", runs())
def test_the_fixture_still_describes_the_workflow_it_was_taken_from(run):
    """A payload is evidence about the pipeline that produced it, not about pipelines in general.

    Round 64 pinned the bytes; that only says "this is what GitHub answered then". If the
    workflow later gains a job, the fixture keeps passing while quietly describing a
    pipeline that no longer exists - the reader takes "20 green of 23" as a fact about
    today. So the sidecar records the job definitions, and this test compares them with
    `.github/workflows/ci.yml` as it is now. When it goes red the question is a real one:
    either take a fresh payload, or write down that the shape changed. Both are decisions
    a person makes; neither is one a test may make for them.
    """
    prov = _provenance(run)
    assert prov.get("sidecar") == 3, "this sidecar predates the job-definition list"
    assert prov["instances"] == len(json.loads(_payload(run))["jobs"]) == 24
    now = _workflow_jobs()
    assert sorted(prov["job_definitions"]) == now, (
        "the workflow no longer has the job set this fixture describes.\n"
        "  in the fixture, not in ci.yml: %s\n"
        "  in ci.yml, not in the fixture: %s"
        % (sorted(set(prov["job_definitions"]) - set(now)), sorted(set(now) - set(prov["job_definitions"]))))


DIGESTS = os.path.join(FIXTURES, "ci-workflow-digests.json")


def _digests_file():
    if not os.path.exists(os.path.join(ROOT, ".github", "workflows", "ci.yml")):
        pytest.skip("this archive is an sdist: it carries the fingerprints but not the "
                    "workflow they were taken from, so the comparison cannot run here")
    if not os.path.exists(DIGESTS):
        pytest.skip("this archive carries no tests/fixtures/jobs/ci-workflow-digests.json, "
                    "so the step bodies were never fingerprinted here - this runs in a git clone")
    with open(DIGESTS, encoding="utf-8") as fh:
        return json.load(fh)


def test_the_body_of_every_step_still_hashes_to_what_the_fixture_saw():
    """Round 66 compared step *names*. Rename one and it goes red - but change what a step
    runs and it stays green, because `Lint` would still be called `Lint` while running
    something else. A step's command is the part that decides what CI proves.

    So the digest file records sha256[:8] of each named step's `run:` body at the time the
    payloads were taken in, and this test re-derives the same digests from `ci.yml` as it is
    now. When it goes red, the message says which step and both digests: rewriting the
    commands of CI is a decision, and this test does not get to make it silently.

    A `uses:` step has no body of ours - its identity is the pinned 40-hex sha in the
    workflow - so its digest is None and only the name is compared.
    """
    recorded = _digests_file()
    now = jobs_fixture_sidecar.workflow_steps()
    for job, steps in sorted(now.items()):
        assert job in recorded["jobs"], (
            "the workflow has job %r, which no digest was ever taken for - the fixtures "
            "describe a pipeline that gained a job" % job)
        want = [(row["step"], row["digest"]) for row in recorded["jobs"][job]]
        got = [(name, d) for name, d in steps]
        if want == got:
            continue
        for i, (w, g) in enumerate(zip(want, got)):
            assert w == g, ("step %d of %s changed: %r (%s) -> %r (%s)\n"
                            "  this payload was taken in against the first one; either take a "
                            "fresh payload or write down that the pipeline changed"
                            % (i + 1, job, w[0], w[1], g[0], g[1]))
        assert len(want) == len(got), ("job %s has %d step(s) now and %d when the payload was "
                                       "taken in" % (job, len(got), len(want)))


def test_the_digest_file_was_derived_from_this_workflow():
    """The digest file is an artefact of a tool, so a hand edit must not survive either."""
    recorded = _digests_file()
    fresh = jobs_fixture_sidecar.digests()
    assert recorded == fresh, ("ci-workflow-digests.json is not what the tool derives from "
                               "ci.yml today - regenerate it with --digests and say why in the "
                               "commit message")


def test_the_judge_is_not_in_its_own_needs():
    """`verdict` reads the other jobs through `needs`; a job cannot need itself.

    That asymmetry is what keeps `--from-needs` honest: inside the workflow the judge
    never sees its own job, so the count there cannot include the tool. The API view has
    no such protection - the dump lists every job, including `verdict` - which is why
    `--ignore` exists and why the head line says so when it is missing.
    """
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    if not os.path.exists(path):
        pytest.skip("this archive is an sdist and carries no .github/, so the workflow "
                    "cannot be read here - the asymmetry check runs in a git clone")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    start = text.index("\n  verdict:\n")
    needs_line = [l for l in text[start:].splitlines() if l.strip().startswith("needs:")][0]
    listed = [w.strip().strip(",[]") for w in needs_line.split(":", 1)[1].split(",")]
    assert "verdict" not in [w for w in listed if w], "the judge now needs the judge"


@pytest.mark.parametrize("run", runs())
def test_the_line_a_reader_keeps_says_the_judge_is_in_the_dump(run):
    """stderr is easy to lose; the head line is what gets pasted into a report."""
    d = tempfile.mkdtemp()
    path = os.path.join(d, "jobs-%s.json" % run)
    with open(path, "wb") as out:
        out.write(_payload(run))
    try:
        loose = subprocess.run([sys.executable, "tools/job_verdicts.py", path], cwd=ROOT,
                               capture_output=True, text=True)
        strict = subprocess.run([sys.executable, "tools/job_verdicts.py", path,
                                 "--ignore", "verdict"], cwd=ROOT, capture_output=True, text=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    head_loose = loose.stdout.splitlines()[0]
    head_strict = strict.stdout.splitlines()[0]
    assert "the judge is in this dump and is being counted" in head_loose
    assert "the judge is in this dump" not in head_strict
    assert head_strict.startswith("JOB-VERDICTS: 23 job(s)")


def _workflow_steps():
    """{job: (named run steps in order, how many steps are `uses:` actions)}.

    Read as text, like `_workflow_jobs`: pyyaml is not a dependency, and the shape this test
    needs is shallow - a step begins at the six-space indent with `- `, and a step that says
    `uses:` somewhere in its block is an action, named by its action rather than by the
    workflow (`Set up Python` carries both a name and a `uses:`).
    """
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    if not os.path.exists(path):
        pytest.skip("this archive is an sdist and carries no .github/, so the step list "
                    "cannot be read here - the comparison runs in a git clone")
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    start = [i for i, line in enumerate(lines) if line.strip() == "jobs:"][0]
    jobs, order, cur, block = {}, [], None, []
    for line in lines[start + 1:]:
        m = re.match(r"^  ([A-Za-z0-9_\-]+):\s*$", line)
        if m:
            if cur:
                order.append((cur, block))
            cur, block = m.group(1), []
            jobs[cur] = None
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
    named, actions = {}, {}
    for job in jobs:
        named[job], actions[job] = [], 0
    for job, block in order:
        if block is None:
            continue
        body = "\n".join(block)
        is_action = re.search(r"\buses:", body) is not None
        if is_action:
            actions[job] += 1
            continue
        name = re.search(r"^      - name:\s*(.+)$", block[0])
        if name:
            named[job].append(jobs_fixture_sidecar.normalise(name.group(1)))
        elif block[0].startswith("      - "):
            named[job].append(jobs_fixture_sidecar.normalise(block[0][8:].strip()))
    return {job: (named[job], actions[job]) for job in jobs}


@pytest.mark.parametrize("run", runs())
def test_the_steps_the_workflow_names_ran_in_that_order(run):
    """Round 65 checked that the job *names* still match. A step can be renamed or dropped
    without touching any job name, and then the fixture describes a pipeline whose middle
    no longer exists while the count stays green. So the sidecar now carries the step list
    each job actually ran, and this test walks it against `ci.yml` as it is now:

      every step ci.yml names must appear, in order, in what ran;
      the payload may hold only as many extra steps as the job has `uses:` actions, because
      a `uses:` step is named by its action, not by `ci.yml`.

    A skipped job has no steps at all (its array is empty in the API answer), so it cannot
    be checked this way; the sidecar lists it under `steps_unsampled` instead of pretending.
    """
    prov = _provenance(run)
    assert prov.get("sidecar") == 3, "this sidecar predates the step list"
    now = _workflow_steps()
    for job, (named, uses) in sorted(now.items()):
        if job in prov["steps_unsampled"]:
            continue
        assert job in prov["steps"], "the payload has steps for %s but the sidecar drops them" % job
        ran = prov["steps"][job]
        i = 0
        for step in named:
            assert step in ran[i:], ("step %r is gone from what ran, or moved: the fixture "
                                     "describes a pipeline that no longer exists\n"
                                     "  ran: %s" % (step, ran))
            i = ran.index(step, i) + 1
        extra = len(ran) - len(named)
        assert extra <= uses, ("%s ran %d step(s) ci.yml does not name, but has only "
                               "%d action step(s)" % (job, extra, uses))


@pytest.mark.parametrize("run", runs())
def test_a_skipped_job_carries_no_steps_and_the_sidecar_says_so(run):
    """The API answers a skipped job with an empty `steps` array - it never says what would
    have run. That is the honest limit of this fixture, so it is written down rather than
    left as a gap a reader could mistake for "checked and fine"."""
    d = json.loads(_payload(run))
    skipped = {re.sub(r"\s*\(.*\)$", "", j["name"]) for j in d["jobs"]
               if j["conclusion"] == "skipped" and not j.get("steps")}
    assert sorted(skipped) == sorted(_provenance(run)["steps_unsampled"])


@pytest.mark.parametrize("run", runs())
def test_the_sidecar_steps_are_the_payload_steps(run):
    """Every step the sidecar claims must be re-derivable from the bytes beside it."""
    prov = _provenance(run)
    fresh = jobs_fixture_sidecar.derive(FIXTURES, run)
    for key in ("steps", "steps_unsampled", "job_definitions", "instances", "total_count", "sha256"):
        assert prov[key] == fresh[key], "the sidecar's %s no longer derives from the payload" % key


def test_the_declared_skips_are_a_table_a_reader_can_check():
    """Three flags in a Makefile recipe cannot be reviewed; a dated file can.

    Round 62 declared the three skips by writing them into the recipe. A reader could see
    them only by reading the Makefile, and the *reason* was nowhere at all. Now they live in
    `docs/volatile-jobs.json`, the tool reads it with `--declare-from`, and this test holds
    the table to the payloads: every job declared must actually be skipped by design, and
    every skipped job in the samples must be declared. A skip that appears in a dump and
    not in the table stays `unjustified` - which is the only thing that makes the table
    worth having.
    """
    path = os.path.join(ROOT, "docs", "volatile-jobs.json")
    if not os.path.exists(path):
        pytest.skip("this archive is an sdist and carries no docs/, so the declaration table "
                    "cannot be read here - it is checked in a git clone")
    table = json.loads(open(path, encoding="utf-8").read())
    declared = sorted(row["job"] for row in table["jobs"])
    assert all(row.get("why") and row.get("evidence") for row in table["jobs"]), (
        "a declared skip without a reason and its evidence is a flag with a nicer name")
    sampled = set()
    for run in runs():
        d = json.loads(_payload(run))
        sampled |= {j["name"] for j in d["jobs"] if j["conclusion"] == "skipped"}
    assert sorted(sampled) == declared, (
        "the table and the samples disagree: declared %s, seen skipped %s"
        % (declared, sorted(sampled)))
    with tempfile.TemporaryDirectory() as d:
        path_jobs = os.path.join(d, "jobs.json")
        payload = _payload("48214753000")
        with open(path_jobs, "wb") as out:
            out.write(payload)
        from_table = subprocess.run([sys.executable, "tools/job_verdicts.py", path_jobs,
                                     "--declare-from", path], cwd=ROOT, capture_output=True,
                                    text=True)
        by_flag = subprocess.run([sys.executable, "tools/job_verdicts.py", path_jobs]
                                 + [w for job in DECLARED for w in ("--expect-skip", job)],
                                 cwd=ROOT, capture_output=True, text=True)
    assert from_table.returncode == by_flag.returncode == 0
    assert from_table.stdout.splitlines()[0] == by_flag.stdout.splitlines()[0]


@pytest.mark.parametrize("run", runs())
def test_the_sidecar_says_what_the_dump_says(run):
    """Everything the sidecar asserts must be re-derivable from the payload itself."""
    prov = _provenance(run)
    d = json.loads(_payload(run))
    assert prov["total_count"] == d["total_count"] == len(d["jobs"])
    assert prov["instances"] == len(d["jobs"])
    assert prov["job_definitions"] == sorted({re.sub(r"\s*\(.*\)$", "", j["name"]) for j in d["jobs"]})
