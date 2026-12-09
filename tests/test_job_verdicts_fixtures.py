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

DECLARED = ["reseal-gate", "pin-recompute", "chase-nightly"]

# run -> (head, judged, green, declared-skip, red, exit code)
EXPECTED = {
    "48198944036": ("53503b6", 23, 14, 3, 6, 1),
    "48209932105": ("7990ad2", 23, 20, 3, 0, 0),
    "48214753000": ("4d4f7dc", 23, 20, 3, 0, 0),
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
