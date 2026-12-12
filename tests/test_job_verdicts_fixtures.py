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
    # the run that proved round 67's fix: the same tree with the sdist guard in place. It
    # was not captured for eight days because the API rate-limited every exit this host has;
    # the payload is what the API finally answered, not what the run page said.
    "48287317427": ("d73735d", 23, 20, 3, 0, 0),
    # the run on the tree that carries the with:/uses: fingerprinting itself - the one
    # payload whose green conclusion was produced by the check it now backs
    "48308871572": ("7ebb01c", 23, 20, 3, 0, 0),
    # round 68's second push, and round 69's starting tree: the run that first executed
    # the with:/uses: fingerprints inside CI on a tree that already carried them
    "48315608145": ("d564741", 23, 20, 3, 0, 0),
    # round 69's run: the first one to execute the matrix digest and the pin refusal in CI
    "48323664941": ("8e952df", 23, 20, 3, 0, 0),
    # round 70's run: the first payload whose red conclusion comes from a leg that never
    # got a machine. 24 instances, one cancelled with no runner and no step; the judge
    # answers not-judged, which is its own code (3), not red. A 7-tuple carries that count.
    "48333622025": ("fb8270a", 23, 19, 3, 0, 3, 1),
    # round 71's run: the control the cancelled one lacked - the same pipeline, a leg that
    # did get a machine, 21 success and 3 declared skips. Taken in round 72.
    "48380013324": ("e950f1d", 23, 20, 3, 0, 0),
    # round 74's run and round 75's fixture: the first payload whose red was produced by
    # a leg that had a *name* and no machine (test-macos, queued 901 s, 0 steps), on the
    # tree that carries the tag-push lesson. 20 success including the judge, 3 declared
    # skips, 1 cancelled - so 19 green of 23 judged, and `platform-only`, not `agree`.
    "48410666734": ("07a32a1", 23, 19, 3, 0, 3, 1),
    # round 75's first push and round 76's fixture: the same pipeline with a machine for
    # `test-macos`. 24 instances, 21 success (20 judged green plus the judge), 3 declared
    # skips, nothing cancelled. The run is green *and* the judge agrees, which is the pair
    # rounds 70-74 never had on this branch.
    "48428415614": ("faab88c", 23, 20, 3, 0, 0, 0),
    # round 76's second payload: the next push (d3fbff67) came back green as well, so
    # the tree now carries two consecutive greens instead of one good afternoon.
    "48433390460": ("d3fbff6", 23, 20, 3, 0, 0, 0),
    # round 77's fixture: the third green. Round 76 reported three greens and could show
    # two payloads; the third was a line in a readout. Now every one of the three is bytes
    # on disk, so "three in a row" is recomputable rather than remembered.
    "48435412528": ("95222d6", 23, 20, 3, 0, 0, 0),
    # round 77's second fixture: the fourth green, and the one that closes round 76's own
    # left-over. Round 76 pushed 465deba and shipped the readout while its CI was still
    # in_progress - "six runs, conclusions not awaited". It is green now, and the payload is
    # here, so the streak is four payloads rather than four remembered conclusions.
    "48442137080": ("465deba", 23, 20, 3, 0, 0, 0),
    # round 91's fixture, and the first payload captured from a run this branch produced
    # itself: 24 instances, 21 success including the judge, 3 declared skips, nothing
    # cancelled - and the first sidecar whose `run_conclusion` is not null. It is also the
    # payload that ends round 87's UNOBSERVED entry: the `verdict` job really did run
    # "Ask whether this machine could push", so the step is no longer unobserved and the
    # registry entry has to go, which is the rule the registry was written with.
    "48943689271": ("6271a68", 23, 20, 3, 0, 0, 0),
    # round 92's run and round 93's fixture: the push that made all sixteen colours machine
    # read. 24 instances, 21 success including the judge, 3 declared skips, nothing
    # cancelled, and the payload was taken from the API within the same hour it finished -
    # which is why its chain of custody is the shortest of the seventeen.
    "48952901011": ("70ba2bf", 23, 20, 3, 0, 0, 0),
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


def _history_is_available(root=None):
    """Whether this tree carries git history, asked of git instead of of a directory entry.

    Round 94: this used to be `os.path.isdir(ROOT/.git)`. That is false in a linked worktree
    - where `.git` is a *file* naming the real git dir - and false for a submodule checkout
    as well. On the second machine (DESKTOP-IGJBTUB, a `git worktree add` of this commit) the
    ancestry test below therefore skipped and printed "an sdist has the payloads but not the
    history" about a tree that carried both. git is the only thing that knows the answer, so
    git is asked.
    """
    import subprocess
    root = str(root or ROOT)
    try:
        out = subprocess.run(["git", "-C", root, "rev-parse", "--is-inside-work-tree"],
                             capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == "true"


def _answer_files():
    """The /actions/runs answers stored beside the payloads, one per run."""
    return [os.path.join(ROOT, "tests/fixtures/jobs", n)
            for n in sorted(os.listdir(os.path.join(ROOT, "tests/fixtures/jobs")))
            if n.startswith("run-") and n.endswith(".json")]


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
    row = EXPECTED[run]
    head, judged, green, skip, red, code = row[:6]
    not_judged = row[6] if len(row) > 6 else 0
    doc = job_verdicts.verdicts(
        job_verdicts._drop(job_verdicts._jobs(json.loads(_payload(run))), ["verdict"]), DECLARED)
    assert doc["jobs"] == judged, "the judge itself must not be counted"
    want = {"green": green, "declared-skip": skip}
    if red:
        want["red"] = red
    if not_judged:
        want["not-judged"] = not_judged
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


def test_the_platform_only_reading_has_a_real_sample_and_not_only_a_dict():
    """Round 71 introduced `platform-only` and tested it with a hand-built counts dict.
    A reading whose only witness is a dictionary the test wrote itself has not been
    observed - it has been asserted.

    Round 75 takes run 48410666734 (round 74's payload) as the eleventh fixture and derives
    the reading from its bytes: the run is `failure`, no job failed, exactly one job never
    ran, and the tool says `platform-only` with the leg named. The fixture also pins the
    reason string, so "901 s in the queue" cannot quietly become "no runner ever" without
    this going red.
    """
    raw = json.loads(_payload("48410666734"))
    doc = job_verdicts.verdicts(job_verdicts._drop(job_verdicts._jobs(raw), ["verdict"]),
                                DECLARED)
    reading = job_verdicts.run_reading("failure", doc["counts"])
    assert reading["agreement"] == "platform-only", reading
    assert reading["red_jobs"] == 0, "a job failed, so this run is not platform-only"
    assert reading["not_judged_jobs"] == 1, "the count of legs that never ran moved"
    never = [j["name"] for j in raw["jobs"]
             if j["conclusion"] not in ("success", "skipped") and not j.get("steps")]
    assert never == ["test-macos"], never
    rows = [r for r in doc["rows"] if r["verdict"] == "not-judged"]
    assert [r["job"] for r in rows] == ["test-macos"], rows
    assert "no runner" in rows[0]["why"], rows[0]["why"]
    assert "901s" in rows[0]["why"], "the queue time is not the one the payload carries"


def test_the_green_run_is_a_fixture_so_the_good_day_is_recomputable():
    """Round 75's report said "the branch CI is green this time". That is a sentence about
    one afternoon; the payload behind it was in an evidence tarball and nowhere in the tree,
    so a reader could not recompute it and a future round could not tell the difference
    between a green run and a claim.

    This fixture is the other half of `48410666734`: same workflow, same 24 instances, and
    the leg that never started there ran here. Both numbers live on disk; neither is a
    memory of a good day.
    """
    raw = json.loads(_payload("48428415614"))
    doc = job_verdicts.verdicts(job_verdicts._drop(job_verdicts._jobs(raw), ["verdict"]),
                                DECLARED)
    reading = job_verdicts.run_reading("success", doc["counts"])
    assert reading["agreement"] == "agree", reading
    assert reading["not_judged_jobs"] == 0, "something was cancelled in a run called green"
    assert generation(raw) == generation(json.loads(_payload("48410666734"))), (
        "the two payloads no longer describe the same pipeline, so 'the same pipeline on a "
        "good day' is not what this fixture shows")
    macos = [j for j in raw["jobs"] if j["name"] == "test-macos"][0]
    assert macos["conclusion"] == "success", macos["conclusion"]
    assert macos["runner_name"], "a cancelled leg has no runner name; this one must have"
    assert macos["steps"], "every step that ran here is what the other payload could not show"


def test_two_consecutive_greens_are_on_disk_and_not_a_story():
    """Round 75 could claim one green run. One green is a day; two in a row on consecutive
    heads is a property of the pipeline, and until it is on disk it is only a sentence.

    The pair (`48428415614` at faab88c and `48433390460` at d3fbff67) is the evidence, and
    the assertion that they are consecutive - the second run's head must be the tree that
    carried the first one's reseal - keeps a future fixture from being read as a streak
    when it is two unrelated days.
    """
    first = json.loads(_payload("48428415614"))
    second = json.loads(_payload("48433390460"))
    for payload in (first, second):
        doc = job_verdicts.verdicts(job_verdicts._drop(job_verdicts._jobs(payload), ["verdict"]),
                                    DECLARED)
        reading = job_verdicts.run_reading("success", doc["counts"])
        assert reading["agreement"] == "agree" and reading["not_judged_jobs"] == 0
        macos = [j for j in payload["jobs"] if j["name"] == "test-macos"][0]
        assert macos["conclusion"] == "success" and macos["runner_name"]
    assert generation(first) == generation(second)
    first_head, second_head = _provenance("48428415614")["head"], _provenance("48433390460")["head"]
    assert (first_head, second_head) == ("faab88c", "d3fbff6"), (
        "these two payloads are no longer the consecutive heads this record claims")


FOUR_GREENS = ("48428415614", "48433390460", "48435412528", "48442137080")


def test_four_greens_are_four_payloads_on_disk_over_four_pushes():
    """Round 76 wrote "three consecutive greens" into a readout with two of them on disk, and
    pushed a fourth head whose CI it did not wait for.

    Round 77 closes both halves: the third run (`48435412528`) and the fourth
    (`48442137080`, the very tree round 76 pushed) are fixtures, each read the same way -
    agree, nothing cancelled, the macOS leg had a machine and ran steps. Four greens in a
    row is now four files, not four remembered conclusions.

    The word "consecutive" is doing real work here and it is narrower than it sounds: the
    greens sit on four consecutive *pushes*, not on consecutive commits - 2 commits between
    the first and second head, 3 between the second and third, 3 between the third and
    fourth, every one of them a reseal. That is what a green run measures: the tree as it
    was pushed, reseal commits included. The ancestry check below is what stops a run from
    another branch being dropped into this list as a fifth green.
    """
    heads = []
    for run in FOUR_GREENS:
        payload = json.loads(_payload(run))
        doc = job_verdicts.verdicts(job_verdicts._drop(job_verdicts._jobs(payload), ["verdict"]),
                                    DECLARED)
        reading = job_verdicts.run_reading("success", doc["counts"])
        assert reading["agreement"] == "agree", (run, reading)
        assert reading["not_judged_jobs"] == 0, (run, "a green with a leg that never started")
        assert doc["counts"] == {"green": 20, "declared-skip": 3}, (run, doc["counts"])
        macos = [j for j in payload["jobs"] if j["name"] == "test-macos"][0]
        assert macos["conclusion"] == "success" and macos["runner_name"] and macos["steps"], run
        assert generation(payload) == generation(json.loads(_payload(FOUR_GREENS[0]))), run
        heads.append(_provenance(run)["head"])
    assert heads == ["faab88c", "d3fbff6", "95222d6", "465deba"], heads

    if not _history_is_available():
        pytest.skip("an sdist has the payloads but not the history, so ancestry cannot be checked")
    for older, newer in zip(heads, heads[1:]):
        out = subprocess.run(["git", "merge-base", "--is-ancestor", older, newer], cwd=ROOT)
        assert out.returncode == 0, "%s is not an ancestor of %s" % (older, newer)


def generation(payload):
    """The pipeline shape a payload describes: job names and the number of instances."""
    return (payload["total_count"], sorted({j["name"] for j in payload["jobs"]}))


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
    assert prov.get("sidecar") == 6, "this sidecar predates the run-colour field"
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

    Round 67 fingerprinted the `run:` body. Round 68 adds the other half of a `uses:` step:
    the action is pinned by its 40-hex sha, but the parameters it is *given* are not covered
    by that sha. `python-version: "3.13"` under the same pinned setup-python runs a different
    interpreter, and a digest of the bodies would never notice. So each row now carries
    `uses`, `uses_sha` and `with_digest`, and this test compares all four fields.

    When it goes red the message says which job, which step, which field, and both values:
    rewriting the commands or parameters of CI is a decision, and this test does not get to
    make it silently.
    """
    recorded = _digests_file()
    now = jobs_fixture_sidecar.workflow_steps()
    assert recorded["schema"] == "uibc-ci-steps/4", (
        "this digest file predates one of the with / uses / matrix / settings fields")
    for job, rows in sorted(now.items()):
        assert job in recorded["jobs"], (
            "the workflow has job %r, which no digest was ever taken for - the fixtures "
            "describe a pipeline that gained a job" % job)
        want = recorded["jobs"][job]
        for i, (w, g) in enumerate(zip(want, rows)):
            for field in ("step", "uses", "uses_sha", "digest", "with_digest"):
                assert w[field] == g[field], (
                    "step %d of %s changed its %s: %r -> %r\n"
                    "  this payload was taken in against the first one; either take a fresh "
                    "payload or write down that the pipeline changed"
                    % (i + 1, job, field, w[field], g[field]))
        assert len(want) == len(rows), ("job %s has %d step(s) now and %d when the payload "
                                        "was taken in" % (job, len(rows), len(want)))


def test_the_matrix_values_are_fingerprinted_and_still_the_same():
    """Round 69. `python-version: ${{ matrix.python-version }}` is an expression: its
    with_digest can be identical while the list it expands to changes, because the list lives
    under `strategy.matrix`, not in the step. Dropping "3.13" from the list would shrink what
    CI proves from four interpreters to three, with every step digest unchanged.

    So the matrix block gets its own normalised fingerprint (strip, drop comments and blank
    lines, sort lines, sha256[:8]), and this test compares it job by job - including the jobs
    that have no matrix, where both sides must say None.
    """
    recorded = _digests_file()
    now = jobs_fixture_sidecar.matrices()
    assert recorded["matrices"] == now, (
        "the matrix a job expands to changed: %r -> %r\n"
        "  this is what the job actually runs; the step digests cannot see it"
        % (recorded["matrices"], now))
    assert any(now.values()), "no job has a matrix, yet two did when the payload was taken"


def test_every_action_is_pinned_by_a_full_sha():
    """Round 68 could *compare* `uses_sha` but never *refuse* a moving reference: `uses: x@v4`
    stores the string "v4", and as long as nobody rewrites that line it stays green forever.

    A tag is not a pin. This is the one place the tree is checked for that: every action step
    in `ci.yml` must name 40 hex characters. The repository is 37 of 37 today, so this test
    exists to keep it that way rather than to fix anything - and when it goes red it names
    the job and the step that carry the moving reference.
    """
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    if not os.path.exists(path):
        pytest.skip("this archive is an sdist and carries no .github/, so the refs cannot be "
                    "read here - the pin check runs in a git clone")
    moving = []
    for job, rows in sorted(jobs_fixture_sidecar.workflow_steps(path).items()):
        for row in rows:
            if row["uses"] and not re.fullmatch(r"[0-9a-f]{40}", row["uses_sha"]):
                moving.append((job, row["step"] or "(%s)" % row["uses"], row["uses_sha"]))
    assert not moving, (
        "these action steps name something that is not a 40-hex sha, so the action can change "
        "under a green run: %r" % (moving,))


def test_the_settings_a_job_runs_with_are_fingerprinted_and_unchanged():
    """Round 70. The step rows describe what happens inside a job, not whether the job runs.

    `if: always()` is why `verdict` still reports after something above it failed; turn it
    into `if: success()` and the judge stops running exactly when it is needed - a job that
    never runs cannot turn red. `continue-on-error: true` decides whether a failing job
    counts at all. Both are job-level keys, so neither was in any digest until now.

    The block is normalised (strip comments, sort lines) and compared job by job, including
    the 14 jobs that set none of these keys, where both sides must say None.
    """
    recorded = _digests_file()
    now = jobs_fixture_sidecar.settings()
    assert recorded["settings"] == now, (
        "the job-level env / if / continue-on-error changed: %r -> %r\n"
        "  this decides whether a job runs and whether its failure counts"
        % (recorded["settings"], now))
    assert any(now.values()), "no job sets env/if/continue-on-error, yet four did when the " \
                               "payload was taken in"


def test_a_comment_edit_moves_no_digest():
    """Round 68-69 handled comments in three different ways: `uses` split on `#`, `with`
    dropped comment-only lines and kept inline ones, `matrix` only dropped whole lines.
    So editing a comment could move a digest - noise, because a comment is not what runs.

    This mutates a copy of the workflow the way a person tidying it would: an inline
    comment after a matrix value, and a comment removed from a `with:` block. Every digest
    must come out identical, and the one thing that must still move is the value itself -
    which the other tests cover.
    """
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    if not os.path.exists(path):
        pytest.skip("this archive is an sdist and carries no .github/, so there is no copy "
                    "to mutate - the comment check runs in a git clone")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    base = jobs_fixture_sidecar.digests(path)
    mutated = text.replace(
        'python-version: ["3.10", "3.11", "3.12", "3.13"]',
        'python-version: ["3.10", "3.11", "3.12", "3.13"]  # four interpreters, as agreed')
    assert mutated != text, "the matrix line this test edits is gone"
    with tempfile.NamedTemporaryFile("w", suffix=".yml", delete=False, encoding="utf-8") as fh:
        fh.write(mutated)
        tmp = fh.name
    try:
        after = jobs_fixture_sidecar.digests(tmp)
    finally:
        os.unlink(tmp)
    assert base == after, ("adding a comment moved a digest: %r -> %r"
                           % (base, after))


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

    Derived from the same reader the digest file comes from, so there is one parse of
    `ci.yml` in this repository rather than three that can disagree: a row with `uses` set is
    an action step (named by its action), a row with a `digest` is a step we run.
    """
    path = os.path.join(ROOT, ".github", "workflows", "ci.yml")
    if not os.path.exists(path):
        pytest.skip("this archive is an sdist and carries no .github/, so the step list "
                    "cannot be read here - the comparison runs in a git clone")
    out = {}
    rows_by_job = jobs_fixture_sidecar.workflow_steps(path)
    # an action step is counted whether or not it has a `name:` - `- uses:` alone is one too,
    # and the payload names it after the action ("Run actions/checkout@<sha>")
    counts = {}
    for job, block in jobs_fixture_sidecar._blocks(path):
        counts[job] = counts.get(job, 0) + (1 if re.search(r"\buses:", "\n".join(block)) else 0)
    for job in rows_by_job:
        named = [jobs_fixture_sidecar.normalise(r["step"]) for r in rows_by_job[job]
                 if r["uses"] is None]
        out[job] = (named, counts.get(job, 0))
    return out


def _unobserved():
    """{job: {"steps": [...], "first_seen_in": run}}, from UNOBSERVED.json.

    Round 87 added a step to the `verdict` job. The pin walks ci.yml against what a real run
    returned, so a new step made it red - correctly, because nothing had executed it. The
    answer was to name the step as unobserved, allow it only at the end of its job, and
    require the entry to leave the moment a payload contained it.

    Round 91 is that moment. Run 48943689271 executed the step, so the entry did *not*
    simply vanish: a payload that predates the step legitimately lacks it, and deleting the
    entry would have made those fifteen payloads fail for a step that did not exist when
    they ran. The entry now carries `first_seen_in`: the run whose payload first contains
    the step. Payloads older than that run may cut the step from the end of the comparison;
    that run and anything after it must show the step.
    """
    path = os.path.join(FIXTURES, "UNOBSERVED.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    assert d["schema"] == "uibc-ci-steps-unobserved/2", "this registry predates its schema"
    out = {}
    for job, v in d["jobs"].items():
        out[job] = {"steps": list(v["steps"]), "first_seen_in": v.get("first_seen_in")}
    return out


def test_a_step_no_payload_has_seen_is_named_as_such():
    """The registry is a debt, not a hiding place: every entry has a reason and a date, and
    every entry has to be a step ci.yml still names - a stale entry is a lie about what is
    unchecked."""
    unobs = _unobserved()
    named_now = _workflow_steps()
    for job, entry in sorted(unobs.items()):
        steps, first_seen = entry["steps"], entry["first_seen_in"]
        assert job in named_now, "UNOBSERVED.json names job %r, which ci.yml no longer has" % job
        names = named_now[job][0]
        for step in steps:
            assert step in names, ("UNOBSERVED.json holds %r for job %r, but ci.yml does not "
                                   "name it any more - the entry outlived the step" % (step, job))
        assert names[-len(steps):] == steps, (
            "job %r lists %d unobserved step(s), and they must be the last %d steps - a gap in "
            "the middle is a step that went missing, not a step that was added\n  tail: %s"
            % (job, len(steps), len(steps), names[-len(steps):]))
        seen_where = []
        for run in runs():
            prov = _provenance(run)
            if job not in prov["steps"]:
                continue
            for step in steps:
                if step in prov["steps"][job]:
                    seen_where.append(run)
        if first_seen is None:
            assert seen_where == [], (
                "payload %s already ran %r, so UNOBSERVED.json is stale: the step has been "
                "seen, and the entry has to say which run saw it" % (seen_where[0], steps[0]))
        else:
            assert first_seen in runs(), (
                "the run that first saw %r (%s) has no payload here - a claim about when a step "
                "appeared cannot rest on a run this repository cannot walk" % (steps[0], first_seen))
            assert first_seen in seen_where, (
                "%r is recorded as first seen in %s, and that payload does not contain it"
                % (steps[0], first_seen))
            earlier = [r for r in seen_where if int(r) < int(first_seen)]
            assert earlier == [], (
                "payload(s) %s ran %r before the run that supposedly first saw it - the "
                "ordering in this registry is wrong" % (", ".join(earlier), steps[0]))


@pytest.mark.parametrize("run", runs())
def test_the_steps_the_workflow_names_ran_in_that_order(run):
    """Round 65 checked that the job *names* still match. A step can be renamed or dropped
    without touching any job name, and then the fixture describes a pipeline whose middle
    no longer exists while the count stays green. So the sidecar now carries the step list
    each job actually ran, and this test walks it against `ci.yml` as it is now:

      every step ci.yml names must appear, in order, in what ran;
      the payload may hold only as many extra steps as the job has `uses:` actions, because
      a `uses:` step is named by its action, not by `ci.yml`.

    Round 87 adds one allowance, and only one: steps listed in UNOBSERVED.json (added, never
    seen by any payload) are cut from the end of the comparison, and a stale entry there is
    itself a failure. Everything else is still walked in order.

    A skipped job has no steps at all (its array is empty in the API answer), so it cannot
    be checked this way; the sidecar lists it under `steps_unsampled` instead of pretending.
    """
    prov = _provenance(run)
    assert prov.get("sidecar") == 6, "this sidecar predates the run-colour field"
    now = _workflow_steps()
    for job, (named, uses) in sorted(now.items()):
        if job in prov["steps_unsampled"]:
            continue
        if job in {row["job"] for row in prov.get("steps_never_ran", [])}:
            continue
        assert job in prov["steps"], "the payload has steps for %s but the sidecar drops them" % job
        ran = prov["steps"][job]
        entry = _unobserved().get(job)
        unobs = entry["steps"] if entry else []
        # A payload older than the run that first saw a step may legitimately lack it; that
        # run and later ones must show it. The cut is therefore per payload, not global.
        cuts = bool(unobs) and entry["first_seen_in"] and int(run) < int(entry["first_seen_in"])
        named = named[:len(named) - len(unobs)] if cuts else named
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


def test_the_payloads_travel_as_bytes_and_never_as_text():
    """Round 71 found this the hard way. `tests/fixtures/** text eol=lf` normalises CRLF to
    LF, which is right for JSON and fatal for a gzip stream: the ninth payload went into the
    index one byte short and `gunzip` answered `invalid compressed data--crc error`. The
    eight older payloads happened to contain no CRLF pair, so seven rounds of them travelled
    through a normalising rule unharmed. This test reads the rule and then reads the blobs.
    """
    import glob
    import subprocess
    for path in sorted(glob.glob(os.path.join(FIXTURES, "*.json.gz"))):
        with gzip.open(path, "rb") as fh:
            json.loads(fh.read().decode("utf-8"))
    sample = "tests/fixtures/jobs/jobs-48323664941.json.gz"
    for attr in ("text", "eol"):
        attrs = subprocess.run(["git", "check-attr", attr, sample], cwd=ROOT,
                               capture_output=True, text=True)
        if attrs.returncode != 0:
            pytest.skip("not a git checkout, so the attributes cannot be asked")
        assert "%s: unset" % attr in attrs.stdout, (
            "the payloads are again being normalised (%s is not unset):\n%s"
            % (attr, attrs.stdout))
    blob = subprocess.run(["git", "cat-file", "blob",
                           ":tests/fixtures/jobs/jobs-48323664941.json.gz"], cwd=ROOT,
                          capture_output=True)
    if blob.returncode != 0:
        pytest.skip("the index is not readable here")
    json.loads(gzip.decompress(blob.stdout).decode("utf-8"))


@pytest.mark.parametrize("run", runs())
def test_a_job_that_concluded_with_no_step_is_not_a_skip(run):
    """Round 71: `48333622025` carries a job that produced no steps without being skipped -
    `test-macos` was cancelled with no runner named. Read as `steps_unsampled` that fact
    becomes "its `if:` said no", which is a different claim about a different thing. The
    sidecar therefore names the job under `steps_never_ran` with one sentence saying why."""
    d = json.loads(_payload(run))
    never = {re.sub(r"\s*\(.*\)$", "", j["name"]) for j in d["jobs"]
             if j["conclusion"] not in ("skipped", "success") and not j.get("steps")}
    prov = _provenance(run)
    assert sorted(never) == sorted(row["job"] for row in prov["steps_never_ran"]), (
        "a job concluded without a single step and the sidecar does not say so")
    assert not (never & set(prov["steps_unsampled"])), (
        "the same job is listed as skipped and as never run")
    for row in prov["steps_never_ran"]:
        assert row["why"].strip(), "a never-ran entry must carry a reason"
    if never:
        assert prov["steps_never_ran"][0]["why"].startswith("cancelled"), prov["steps_never_ran"]


@pytest.mark.parametrize("run", runs())
def test_the_sidecar_steps_are_the_payload_steps(run):
    """Every step the sidecar claims must be re-derivable from the bytes beside it."""
    prov = _provenance(run)
    fresh = jobs_fixture_sidecar.derive(FIXTURES, run)
    for key in ("steps", "steps_unsampled", "steps_never_ran", "job_definitions", "instances",
                "total_count", "sha256"):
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


def _window_doc():
    with open(os.path.join(ROOT, "docs", "queue-window.json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_the_measured_legs_are_recomputed_from_the_payloads_not_from_their_own_row():
    """Until round 78 the three `measured` rows were three numbers a person had typed after
    reading an API answer in a terminal. Two of those runs are fixtures now, so the number
    can be recomputed from the bytes; the third is not on disk, and the point of this test
    is that it says so in its own row instead of sitting in the list looking equally solid.

    It also pins the semantics: a job that never got a machine comes back with
    `started_at == created_at`, so the span is "time until GitHub gave up", not "time it
    ran". Without that assertion, 901 s reads like a run time.
    """
    doc = _window_doc()
    for row in doc["measured"]:
        run, seconds = row["run"], row["queued_seconds"]
        path = os.path.join(FIXTURES, "jobs-%s.json.gz" % run)
        if not os.path.exists(path):
            assert row["on_disk"] is False, (
                "%s has no payload on disk but the row claims to be recomputable" % run)
            assert row["fixture"] is None
            continue
        assert row["on_disk"] is True and row["fixture"] == (
            "tests/fixtures/jobs/jobs-%s.json.gz" % run), row
        payload = json.loads(_payload(run))
        leg = [j for j in payload["jobs"]
               if j["conclusion"] not in ("success", "skipped") and not j.get("steps")]
        assert len(leg) == 1, (run, [j["name"] for j in leg])
        job = leg[0]
        assert job["runner_name"] == "", "%s had a runner, so it is not a queue statement" % run
        assert job["started_at"] == job["created_at"], (
            "this leg started at %s and was cancelled at %s: reading the span as a run time "
            "would be wrong" % (job["started_at"], job["completed_at"]))
        assert job_verdicts._seconds(job) == seconds, (
            "%s: the payload says %r s, the document says %r s"
            % (run, job_verdicts._seconds(job), seconds))


def test_the_window_is_wider_than_every_wait_the_payloads_show():
    """A threshold checked only against the legs that triggered it is a threshold fitted to
    three points. Round 93: there are 355 job waits on disk across seventeen payloads -
    every job that got a machine, since the legs that never started would inflate the
    distribution with the very rows the window is about - and the widest of them is still
    610 s.

    Round 78 writes that number down and this test recomputes it, so the window is now
    compared with a distribution rather than with its own evidence. If a future fixture
    carries a successful wait longer than the window, this goes red and the question is the
    real one: did the window get too narrow, or did the platform get slower?
    """
    doc = _window_doc()
    scale = doc["for_scale"]
    waits = []
    for run in runs():
        for job in json.loads(_payload(run))["jobs"]:
            if job.get("started_at") and job.get("runner_name"):
                from datetime import datetime
                t0 = datetime.strptime(job["created_at"], "%Y-%m-%dT%H:%M:%SZ")
                t1 = datetime.strptime(job["started_at"], "%Y-%m-%dT%H:%M:%SZ")
                waits.append(((t1 - t0).total_seconds(), run, job["name"]))
    assert len(waits) == scale["job_waits_measured"], (
        "the document says %d job waits were measured; the payloads hold %d"
        % (scale["job_waits_measured"], len(waits)))
    assert scale["fixtures"] == len(runs()), scale["fixtures"]
    widest = max(waits)
    assert widest[0] == scale["widest_successful_wait_seconds"], widest
    assert "%s %s" % (widest[1], widest[2]) == scale["widest_successful_wait_from"], widest
    assert widest[0] < doc["window_seconds"], (
        "a leg waited %s s and then ran successfully - the window (%s s) is narrower than a "
        "wait this pipeline already survived" % (widest[0], doc["window_seconds"]))


# Round 80 gave each claimed colour a source. Round 81 found the date was the wrong
# date: `read_on: 2026-12-10` had been stamped on all fifteen rows by the edit that wrote
# them, so it recorded the day I typed, not the day anybody looked at a run page.
# `claimed_on` is the day the claim entered this repository; `observed_on` is the day
# somebody saw the page. Nobody wrote that day down, so it is null, and the reason for
# the null travels with the row instead of living in a comment somebody can drop.
CLAIM_OBSERVED_WHY = (
    "the day the page was read was never written down; what was kept is the sentence, "
    "not the moment")

CLAIMED_COLOURS = {

    # Round 92: every row is `api`. Sixteen answers were fetched from
    # /actions/runs/<id>, stored beside their payloads, and applied in one pass through
    # `jobs_fixture_sidecar.py --write --run-answers`. The human-read claims turned out
    # right in all sixteen cases - 13 success, 3 failure - which is now a fact a stranger
    # can re-derive instead of a sentence they have to trust. `claimed_on` still records
    # the day the claim first entered this repository; `observed_on` is the day the answer
    # was read, taken from the answer's own `updated_at`.

    "48198944036": {
        "colour": "failure",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48198944036.json",
    },
    "48209932105": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48209932105.json",
    },
    "48214753000": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48214753000.json",
    },
    "48257346067": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48257346067.json",
    },
    "48287317427": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48287317427.json",
    },
    "48308871572": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48308871572.json",
    },
    "48315608145": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48315608145.json",
    },
    "48323664941": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48323664941.json",
    },
    "48333622025": {
        "colour": "failure",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48333622025.json",
    },
    "48380013324": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48380013324.json",
    },
    "48410666734": {
        "colour": "failure",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48410666734.json",
    },
    "48428415614": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48428415614.json",
    },
    "48433390460": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-09",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48433390460.json",
    },
    "48435412528": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-10",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48435412528.json",
    },
    "48442137080": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-10",
        "observed_on": "2026-12-10",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48442137080.json",
    },
    "48943689271": {
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-12",
        "observed_on": "2026-12-12",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48943689271.json",
    },
    "48952901011": {
        # Round 93: the run round 92's push produced, taken in while it was still same-day.
        "colour": "success",
        "source": "api",
        "claimed_on": "2026-12-12",
        "observed_on": "2026-12-12",
        "observed_on_why": "",
        "rereadable_offline": True,
        "artifact": "tests/fixtures/jobs/run-48952901011.json",
    },
}


def test_the_colour_we_claim_for_each_fixture_is_one_its_jobs_make_possible():
    """Round 79's question was embarrassing and simple: the fixture holds the jobs answer,
    which does not carry the run's colour - so who decided the colour?

    The answer was "the test, from a note in a readout". Every agreement this project
    prints is therefore jobs-vs-a-colour-written-beside-them, and nothing checked that the
    colour was even possible for that tree. `possible_run_colours` is as far as the bytes
    reach: a red job rules out `success`, a leg with no machine rules it out too, and a run
    of nothing but green jobs rules out `failure`.

    This is a bound, not a confirmation. The test says so out loud because the difference
    between "possible" and "confirmed" is the whole reason the sidecar now carries
    `run_conclusion: null`.
    """
    assert set(CLAIMED_COLOURS) == set(runs()), (
        "a fixture has no claimed colour, or a claim names no fixture")
    for run, claim in CLAIMED_COLOURS.items():
        colour = claim["colour"]
        prov = _provenance(run)
        assert prov.get("sidecar") == 6, run
        if prov["run_conclusion"] is not None:
            assert claim["source"] == "api" and claim["observed_on"], (
                "%s carries a colour from a machine read, but its claim still says `%s` "
                "with no observation date - the two files would disagree about who saw it"
                % (run, claim["source"]))
        if prov["run_conclusion"] is None:
            assert "does not carry" in (prov["run_conclusion_why"] or "") or "not the run's" in (
                prov["run_conclusion_why"] or ""), prov["run_conclusion_why"]
        else:
            # Round 91: the sidecar holds the colour, so "who decided it" has an answer here
            # and no apology is needed. What has to hold is that the answer on disk agrees.
            answer = json.load(open(os.path.join(ROOT, claim["artifact"]), encoding="utf-8"))
            assert answer["conclusion"] == prov["run_conclusion"], (answer["conclusion"], prov["run_conclusion"])
            assert not prov["run_conclusion_why"], prov["run_conclusion_why"]
        doc = job_verdicts.verdicts(job_verdicts._drop(job_verdicts._jobs(json.loads(_payload(run))),
                                                       ["verdict"]), DECLARED)
        possible = job_verdicts.possible_run_colours(doc["counts"])
        assert possible[colour] is True, (
            "%s: the tests claim `%s` but its jobs make that impossible (%s)"
            % (run, colour, possible["based_on"]))


def test_at_least_two_fixtures_rule_out_the_green_claim():
    """If every payload made every colour possible, the bound above would be decoration.

    Three of them do not: 48198944036 has red jobs, 48333622025 and 48410666734 are the
    runs whose red came from legs that never got a machine. (The first draft of this
    docstring said "two" from memory; the assertion below is what corrected it.) So "success" is not a colour these
    fixtures can be read with, and the shape of the set is visible in the constraint rather
    than in a doc sentence.
    """
    ruled_out = []
    for run in runs():
        doc = job_verdicts.verdicts(job_verdicts._drop(job_verdicts._jobs(json.loads(_payload(run))),
                                                       ["verdict"]), DECLARED)
        if not job_verdicts.possible_run_colours(doc["counts"])["success"]:
            ruled_out.append(run)
    assert ruled_out == ["48198944036", "48333622025", "48410666734"], ruled_out


CLAIM_SOURCES = ("run_page", "readout", "api")


def test_every_claim_names_its_source_and_which_date_is_which():
    """Round 79 made the fixture admit the colour is not in the payload; round 80 made the
    claim name its source; round 81 is the date.

    Fifteen rows had `read_on: 2026-12-10`, which is the day the table was written, not the
    day anybody looked at a run page - a field that answers a question nobody asked and
    leaves the one that matters empty. Now `claimed_on` is when the claim entered the
    repository, `observed_on` is when somebody saw the page, and the second one is null
    with its reason attached.
    """
    import datetime

    for run, claim in CLAIMED_COLOURS.items():
        allowed = {"colour", "source", "claimed_on", "observed_on", "observed_on_why",
                   "rereadable_offline"}
        extra = set(claim) - allowed
        assert extra <= {"artifact"}, "%s carries a field nothing reads: %r" % (run, sorted(extra))
        assert "artifact" not in claim or claim["rereadable_offline"], (
            "%s names an artifact but says it cannot be re-read offline" % run)
        assert claim["colour"] in ("success", "failure", "cancelled"), run
        assert claim["source"] in CLAIM_SOURCES, (run, claim["source"])
        datetime.date.fromisoformat(claim["claimed_on"])
        if claim["source"] != "api":
            assert claim["rereadable_offline"] is False, (
                "%s says it can be re-read offline, but its source is `%s`; only a stored "
                "machine answer can be re-read" % (run, claim["source"]))
        if claim["observed_on"] is None:
            assert claim["observed_on_why"].strip(), (
                "%s has no observation date and no reason - a null has to say why it is "
                "null" % run)
            assert "never written down" in claim["observed_on_why"], (
                "%s: if the reason changed, change it in one place (%s)"
                % (run, claim["observed_on_why"]))
        else:
            datetime.date.fromisoformat(claim["observed_on"])
            assert claim["source"] == "api", (
                "%s can date the observation but its source is `%s` - only a machine read "
                "carries the moment it read" % (run, claim["source"]))
            assert not claim["observed_on_why"], run


def test_every_colour_is_recheckable_offline_and_each_artifact_is_on_disk():
    """Round 91 opened this door for one run; round 92 walked all sixteen through it.

    This test used to be written as a count of 1 of 16, with a docstring saying the next
    machine-read colour would be "another code change with another file behind it". That is
    exactly what happened sixteen times: the count is now 16, and for each row the artifact
    the claim names is in the tree, its `id` is the run it claims to be about, its
    `conclusion` is the colour the row shows, and its `updated_at` starts with the day the
    row dates the observation.

    The old count was a ratchet and it still is: a row cannot become re-readable without a
    file behind it, and the sixteen numbers are here so that quietly dropping one is a
    failure rather than a smaller loop.
    """
    offline = sorted((r for r, c in CLAIMED_COLOURS.items() if c["rereadable_offline"]),
                     key=int)
    assert offline == sorted(CLAIMED_COLOURS, key=int), (
        "%d of %d claims are re-readable (%s): a row needs its /runs answer stored beside "
        "the payload before it may say `rereadable_offline: True`"
        % (len(offline), len(CLAIMED_COLOURS), ", ".join(offline)))
    for run in offline:
        claim = CLAIMED_COLOURS[run]
        assert claim["source"] == "api", (run, claim["source"])
        path = os.path.join(ROOT, claim["artifact"])
        assert os.path.exists(path), "the artifact a claim names is not in the tree: %s" % path
        with open(path, encoding="utf-8") as fh:
            answer = json.load(fh)
        assert str(answer["id"]) == run, (
            "run %s points at an answer for run %s" % (run, answer["id"]))
        assert answer["conclusion"] == claim["colour"], (run, answer["conclusion"],
                                                         claim["colour"])
        assert answer["updated_at"].startswith(claim["observed_on"]), (
            "run %s: the moment the answer was read is %s, the claim dates it %s"
            % (run, answer["updated_at"], claim["observed_on"]))
    answers = sorted(_answer_files())
    assert len(answers) == len(CLAIMED_COLOURS), (
        "%d answer files for %d claims - an orphan answer is evidence nothing points at"
        % (len(answers), len(CLAIMED_COLOURS)))
    assert len(CLAIMED_COLOURS) == 17, (
        "the count in this docstring is part of the claim - update both together")


def test_a_run_answer_becomes_the_colour_and_the_moment_the_sidecar_lacks():
    """Round 83: fetching the `/runs/<id>` answer became a command last round. This is the
    other half - the answer must be usable, and the sidecar must be able to hold it.

    Two refusals, both of them the same mistake in different clothes: an answer that
    belongs to another run (evidence under the wrong name), and a run with no conclusion
    yet (a running run stored as a colour).
    """
    good = {"id": 48442137080, "conclusion": "success",
            "status": "completed", "updated_at": "2026-12-10T04:11:22Z",
            "created_at": "2026-12-10T04:01:00Z"}

    conclusion, at = jobs_fixture_sidecar.run_conclusion_from(good, "48442137080")
    assert conclusion == "success"
    assert at == "2026-12-10T04:11:22Z", "the moment must be the read moment, not created_at"

    with pytest.raises(SystemExit) as exc:
        jobs_fixture_sidecar.run_conclusion_from(good, "48198944036")
    assert "was offered to fixture" in str(exc.value)

    running = dict(good, conclusion=None, status="in_progress")
    with pytest.raises(SystemExit) as exc:
        jobs_fixture_sidecar.run_conclusion_from(running, "48442137080")
    assert "no conclusion yet" in str(exc.value)


def test_every_sidecar_carries_a_machine_read_colour_and_none_says_why_not():
    """Round 91 landed the first machine-read colour; round 92 landed the other fifteen.

    The cross-file rule was written in round 91 as "exactly one sidecar holds the colour and
    the rest say why they do not". Sixteen fetched answers later the first half is empty: no
    sidecar carries `run_conclusion_why` any more, because none of them is guessing. The
    second half is the point - a sidecar that holds the colour must still not carry a reason
    for not holding it, and the sidecar must agree with the claim row about both the colour
    and the day.
    """
    filled = sorted(runs(), key=int)
    for run in filled:
        prov = _provenance(run)
        assert prov["run_conclusion"] is not None, (
            "fixture %s has an answer beside it and a null colour - --write --run-answers "
            "was not run" % run)
        assert not prov["run_conclusion_why"], (
            "%s holds the colour and still explains why it does not" % run)
        assert prov["run_conclusion_at"], run
        claim = CLAIMED_COLOURS[run]
        assert claim["colour"] == prov["run_conclusion"], (run, claim["colour"],
                                                          prov["run_conclusion"])
        assert claim["observed_on"] == prov["run_conclusion_at"][:10], (
            run, claim["observed_on"], prov["run_conclusion_at"])

def test_a_linked_worktree_carries_history_even_though_dot_git_is_a_file(tmp_path):
    """Round 94's own bug, pinned as a test.

    Three trees, three answers: a plain clone has history, a linked worktree has history
    (its `.git` is a file reading `gitdir: ...`), and an exported archive has none. Before
    round 94 the middle case was read as the third, which is a false claim about the tree -
    the worst kind, because it reads like a considered abstention.
    """
    import subprocess

    def git(*args, cwd=None):
        return subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True, text=True)

    clone = tmp_path / "clone"
    assert git("init", "-q", str(clone)).returncode == 0
    assert git("-C", str(clone), "config", "user.email", "t@example.invalid").returncode == 0
    assert git("-C", str(clone), "config", "user.name", "t").returncode == 0
    (clone / "a.txt").write_text("a\n", encoding="utf-8")
    assert git("-C", str(clone), "add", "a.txt").returncode == 0
    assert git("-C", str(clone), "commit", "-q", "-m", "one").returncode == 0
    assert _history_is_available(clone) is True

    worktree = tmp_path / "linked"
    assert git("-C", str(clone), "worktree", "add", "-q", str(worktree)).returncode == 0
    assert (worktree / ".git").is_file(), "a linked worktree must carry a gitdir file"
    assert (worktree / ".git").read_text(encoding="utf-8").startswith("gitdir:")
    assert _history_is_available(worktree) is True

    archive = tmp_path / "archive"
    archive.mkdir()
    (archive / "a.txt").write_text("a\n", encoding="utf-8")
    assert _history_is_available(archive) is False

FIXTURE_BUDGET_BYTES = 320_000

def test_the_fixture_directory_stays_inside_its_declared_size_budget():
    """Round 94: the payloads are a growing pile, and a pile with no ceiling is a pile nobody
    can hold in their head.

    Seventeen payloads (81,488 B gzipped, 1,129,535 B unpacked) plus seventeen /runs answers
    (208,125 B) come to 289,613 B on disk. The ceiling here is 320,000 B - room for roughly
    one more payload-and-answer pair, and deliberately small enough that raising it is an
    edit somebody has to write a reason into rather than a side effect of adding a fixture.

    The cheap fix if this goes red is to stop adding fixtures, not to raise the number. If
    the number has to rise, the reason goes here, next to it.
    """
    total = 0
    for name in os.listdir(os.path.join(ROOT, "tests/fixtures/jobs")):
        if name.startswith("jobs-") and name.endswith(".json.gz"):
            total += os.path.getsize(os.path.join(ROOT, "tests/fixtures/jobs", name))
        elif name.startswith("run-") and name.endswith(".json"):
            total += os.path.getsize(os.path.join(ROOT, "tests/fixtures/jobs", name))
    assert total <= FIXTURE_BUDGET_BYTES, (
        "tests/fixtures/jobs now holds %d B against a declared budget of %d B - either stop "
        "adding fixtures or raise the budget with a reason written beside it"
        % (total, FIXTURE_BUDGET_BYTES))
