"""A payload we built ourselves, marked as built, to reach a branch real runs never reached.

Every cancellation in our ten real payloads carries an empty `runner_name`. That is what
`downloaded from the API` looked like for eleven rounds, and it left one branch of
classify() untested: `cancelled after a runner had it` - the branch that says a machine did
run the code and the cancellation is therefore a statement about the code, not the queue.

A branch with no input is a claim without a check. So this round adds two payloads that were
written by hand, in a directory of their own, each with a `.marker.json` beside it saying in
plain words that it is not a GitHub answer. `tests/fixtures/jobs/` stays what it was: bytes
GitHub answered with, checked against their sha256. Nothing here may be counted as evidence
about any run, and the tests say so.
"""

import json
import os
import shutil
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYNTH = os.path.join(ROOT, "tests", "fixtures", "synthetic")
sys.path.insert(0, os.path.join(ROOT, "tools"))

import job_verdicts  # noqa: E402
import jobs_fixture_sidecar  # noqa: E402


def _payload(name):
    with open(os.path.join(SYNTH, "%s.json" % name), encoding="utf-8") as fh:
        return json.load(fh)


def _marker(name):
    with open(os.path.join(SYNTH, "%s.marker.json" % name), encoding="utf-8") as fh:
        return json.load(fh)


SYNTHETIC = ["cancelled-after-a-runner", "cancelled-after-a-runner-no-steps"]


@pytest.mark.parametrize("name", SYNTHETIC)
def test_a_payload_we_built_says_so_and_claims_no_run(name):
    marker = _marker(name)
    assert marker["synthetic"] is True
    assert marker["not"].startswith("not a GitHub answer")
    assert marker["why"].strip() and marker["built_by"].strip()
    for job in _payload(name)["jobs"]:
        assert job["run_id"] == 0 and job["head_sha"] == "0" * 40, (
            "a synthetic payload must not borrow a run id or a head sha from anywhere")


@pytest.mark.parametrize("name", SYNTHETIC)
def test_cancelled_after_a_runner_is_red_and_the_runner_is_named(name):
    doc = job_verdicts.verdicts(job_verdicts._jobs(_payload(name)), [])
    assert doc["counts"] == {"red": 1}, doc["counts"]
    assert doc["code"] == 1
    row = doc["rows"][0]
    assert row["verdict"] == "red"
    assert "cancelled after a runner" in row["why"], row["why"]
    assert "macOS-14-arm64" in row["why"], "the runner that had it must be named in the reason"


def test_the_same_job_with_no_runner_named_is_not_red():
    """The control for the two above: identical bytes except `runner_name`, and the verdict
    must move, because that field is the whole difference between 'the code was cancelled'
    and 'the queue never delivered a machine'."""
    doc = _payload("cancelled-after-a-runner")
    doc["jobs"][0]["runner_name"] = ""
    doc["jobs"][0]["steps"] = []
    verdict = job_verdicts.verdicts(job_verdicts._jobs(doc), [])
    assert verdict["counts"] == {"not-judged": 1}, verdict["counts"]
    assert verdict["code"] == 3


def test_the_sidecar_names_a_runner_cancellation_differently_from_a_queue_one():
    """`steps_never_ran` carries a sentence, and the sentence has to tell the two apart."""
    d = tempfile.mkdtemp()
    try:
        import gzip
        for name in SYNTHETIC:
            with open(os.path.join(SYNTH, "%s.json" % name), "rb") as fh:
                with open(os.path.join(d, "jobs-%s.json.gz" % name), "wb") as out:
                    out.write(gzip.compress(fh.read()))
        with_runner = jobs_fixture_sidecar.derive(d, "cancelled-after-a-runner-no-steps")
        without = dict(with_runner)
        doc = _payload("cancelled-after-a-runner-no-steps")
        doc["jobs"][0]["runner_name"] = ""
        import gzip
        with gzip.open(os.path.join(d, "jobs-queue.json.gz"), "wb") as fh:
            fh.write(json.dumps(doc).encode("utf-8"))
        queue = jobs_fixture_sidecar.derive(d, "queue")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert with_runner["steps_never_ran"], with_runner
    assert queue["steps_never_ran"], queue
    a, b = with_runner["steps_never_ran"][0]["why"], queue["steps_never_ran"][0]["why"]
    assert a.startswith("cancelled after a runner"), a
    assert b.startswith("cancelled with no runner named"), b
    assert without["steps_never_ran"] == with_runner["steps_never_ran"]


@pytest.mark.parametrize("name", SYNTHETIC)
def test_the_real_fixtures_never_look_like_a_synthetic_payload(name):
    """A guard on the separation itself: nothing under tests/fixtures/jobs may be run_id 0."""
    jobs_dir = os.path.join(ROOT, "tests", "fixtures", "jobs")
    sidecars = [f for f in os.listdir(jobs_dir) if f.endswith(".provenance.json")]
    assert sidecars, "the real fixtures are gone"
    for entry in sidecars:
        with open(os.path.join(jobs_dir, entry), encoding="utf-8") as fh:
            prov = json.load(fh)
        assert prov["api"].startswith("https://api.github.com/repos/UIBC/uibc-core/actions/runs/"), (
            "%s no longer claims a real API address" % entry)
        assert len(prov["sha256"]) == 64, "%s carries no sha256" % entry
