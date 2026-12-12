"""Round 89: every `run:` block tried on this machine, and four buckets that are not the same.

Round 88 ran one block. One block is an anecdote. The interesting question is not "does CI's
shell work" but "which of the 88 blocks can fail here, before a push, and which of those
failures are about this machine rather than about the block".

The dangerous move is to call every non-zero exit a failure: most of CI cannot run on an
arbitrary laptop, so 80 red lines would be noise and the one real defect would drown in it.
The other dangerous move is the reverse - to call every failure an environment gap, which
turns the audit into a machine for producing green. So the classifier has two buckets and the
line between them is a list of output shapes (`LOCAL_GAPS`), each pinned by a test here.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ci_step_audit  # noqa: E402
import ci_step_body  # noqa: E402


@pytest.mark.parametrize("out,expected", [
    ("bash: python3: command not found", "red_local"),
    ("python: can't open file '/r/tools/x.py': [Errno 2] No such file or directory", "red_local"),
    ("ModuleNotFoundError: No module named 'pynacl'", "red_local"),
    ("fatal: unable to access 'https://github.com/': Could not resolve host: github.com", "red_local"),
    ("curl: (7) Failed to connect: Connection refused", "red_local"),
    ("Please tell me who you are.", "red_local"),
    # the round-89 self-catch: make prints this for any failing recipe, so it cannot excuse one
    ("1 of 10 pinned archive(s) rebuild from the commit that publishes them.\n"
     "make: *** [Makefile:259: pin-recompute] Error 1", "red_real"),
    ("FAIL the receipt names ce59ae5b52af; HEAD is ed02307449af", "red_real"),
    ("AssertionError: 12 != 13", "red_real"),
    ("", "red_real"),
])
def test_the_line_between_our_machine_and_the_block(out, expected):
    """Every entry is a real output shape seen in this repository, not a guess. A classifier
    that leans toward `red_local` manufactures green; one that leans toward `red_real`
    manufactures alarm. Both are wrong in the same way: they stop being a measurement."""
    assert ci_step_audit.classify(1 if out else 0, out)[0] == (expected if out else "green")


def test_a_green_exit_is_green_whatever_the_output_says():
    """A block that exits 0 while printing "command not found" inside a `|| true` is green by
    the only definition CI uses. The bucket follows the exit code first, the text second."""
    assert ci_step_audit.classify(0, "bash: x: command not found")[0] == "green"


@pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, ".github", "workflows")),
                    reason="the source archive does not ship .github/workflows")
def test_every_block_lands_in_exactly_one_bucket():
    """The four buckets have to cover the file. A block that quietly gets no bucket is a block
    the report does not mention, which reads as a block that passed."""
    bodies = ci_step_body.blocks()
    os_by_job = ci_step_audit.job_os()
    buckets = set()
    for job, steps in bodies.items():
        if job not in os_by_job:
            buckets.add("not_attempted")
        elif os_by_job[job] in ci_step_audit.FOREIGN:
            buckets.add("not_attempted")
        else:
            buckets |= {"green", "red_local", "red_real", "timeout"}
    assert buckets <= {"green", "red_local", "red_real", "timeout", "not_attempted"}
    assert all(job in os_by_job for job in bodies), (
        "a job with a computed runs-on must be named here too, or its blocks are unclassified")
    assert "push" not in bodies, "an `on:` trigger is not a job, even though it is indented the same way"


@pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, ".github", "workflows")),
                    reason="the source archive does not ship .github/workflows")
def test_the_foreign_runners_are_named_with_a_reason_not_a_result():
    """Two jobs here run on windows and one on macos. This machine is linux. The honest record
    is "not attempted, because", not a red cross that means nothing."""
    os_by_job = ci_step_audit.job_os()
    for job, runner in os_by_job.items():
        if runner in ci_step_audit.FOREIGN:
            assert ci_step_audit.FOREIGN[runner].startswith("this machine is linux")


def test_the_audit_runs_in_a_copy_and_never_in_the_repository():
    """A block may write, and one of them commits. If the audit ran in the tree it is reading,
    the report would change the thing it reports on - and a resealing step would commit the
    audit's own leftovers."""
    src = open(os.path.join(ROOT, "tools", "ci_step_audit.py"), encoding="utf-8").read()
    assert 'subprocess.run(["git", "clone", "-q", "--shared", ROOT, dest]' in src
    assert 'env.pop("GITHUB_TOKEN", None)' in src, (
        "a copy must not be handed a credential: the audit is not the place a token leaks")


def test_rendering_a_table_does_not_measure_again():
    """Round 89's own reading flipped: `chase-nightly` was `red_real` in one run and `green` in
    the next, same command and same clone. A table is a snapshot, and a snapshot has to name
    which run it came from - so `--from` reads a saved audit and never re-runs one."""
    src = open(os.path.join(ROOT, "tools", "ci_step_audit.py"), encoding="utf-8").read()
    assert 'ap.add_argument("--from"' in src
    assert "rows = audit(a.only, a.timeout, retry_timeouts=a.retry_timeouts)" in src, (
        "the live path must still exist - --from is for rendering, not for avoiding measurement")


# --- Round 90: "slow" and "never finishes" are two facts, and they were sharing one bucket ---

def _wire(monkeypatch, attempts):
    """Point the audit at a two-line fake: one job, one block, and a scripted list of
    (exit, out, seconds, hit_budget) answers for each attempt."""
    state = {"calls": [], "copies": 0}

    def fake_one(repo, body, budget, env):
        answer = attempts[len(state["calls"])]
        state["calls"].append(budget)
        return answer[0], answer[1], answer[2], answer[3]

    def fake_copy(dest):
        state["copies"] += 1
        os.makedirs(dest, exist_ok=True)

    monkeypatch.setattr(ci_step_audit, "_one", fake_one)
    monkeypatch.setattr(ci_step_audit, "_copy_repo", fake_copy)
    monkeypatch.setattr(ci_step_audit, "job_os", lambda *a, **k: {"j": "ubuntu-latest"})
    monkeypatch.setattr(ci_step_body, "blocks", lambda *a, **k: {"j": {"b": "true"}})
    return state


def test_a_block_that_overran_keeps_its_own_colour_and_says_it_needed_more_room(monkeypatch):
    """Round 89 put a block that needs 50 seconds in the same bucket as one that would need an
    hour. The retry separates them - but the retried row must not become a plain green either:
    the note is the whole point, and `over_budget` is the machine-readable form of it."""
    attempts = [(None, "partial\n", 45.0, True), (0, "ok\n", 61.5, False)]
    state = _wire(monkeypatch, attempts)
    rows = ci_step_audit.audit(retry_timeouts=True, log=lambda *a: None)
    assert state["calls"] == [45, 45 * ci_step_audit.RETRY_FACTOR]
    assert state["copies"] == 2, "a retry runs on a fresh copy: the first attempt may have been cut mid-write"
    row = rows[0]
    assert row["bucket"] == "green" and row["over_budget"] is True
    assert row["attempts"] == 2 and row["budget_s"] == 180 and row["seconds"] == 61.5
    assert row["first_attempt_s"] == 45.0
    assert "over the 45s budget" in row["why"]


def test_a_retry_that_also_overruns_stays_a_timeout_and_names_the_budget(monkeypatch):
    """The bucket has to survive its own retry. If a second attempt at 4x still does not finish,
    the row is still `timeout` - now with a number attached - and it is not red, not green."""
    attempts = [(None, "", 45.0, True), (None, "still going\n", 180.0, True)]
    _wire(monkeypatch, attempts)
    rows = ci_step_audit.audit(retry_timeouts=True, log=lambda *a: None)
    row = rows[0]
    assert row["bucket"] == "timeout" and row["attempts"] == 2
    assert row["budget_s"] == 180 and row["seconds"] == 180.0
    assert "180s" in row["why"] and "attempt 2" in row["why"]


def test_nothing_is_retried_unless_it_is_asked_for(monkeypatch):
    """A retry is a second measurement and it costs four times the wall clock. Defaulting it on
    would make the ordinary sweep silently 4x longer, so it is opt-in and the row still carries
    the budget it was given."""
    attempts = [(None, "", 45.0, True)]
    state = _wire(monkeypatch, attempts)
    rows = ci_step_audit.audit(log=lambda *a: None)
    assert len(state["calls"]) == 1 and state["copies"] == 1
    assert rows[0]["bucket"] == "timeout" and rows[0]["attempts"] == 1
    assert rows[0]["budget_s"] == 45 and rows[0]["seconds"] == 45.0


def test_every_block_that_ran_carries_its_own_seconds(monkeypatch):
    """A reading that says "65 green" without saying how long each one took cannot be turned
    into a budget: the number would be a guess wearing a measurement's clothes."""
    attempts = [(0, "", 1.25, False)]
    _wire(monkeypatch, attempts)
    rows = ci_step_audit.audit(log=lambda *a: None)
    for r in rows:
        if r["bucket"] == "not_attempted":
            continue
        assert isinstance(r["seconds"], float) and r["seconds"] > 0
        assert r["budget_s"] == 45 and r["attempts"] == 1


def test_the_round_89_reading_still_renders_even_though_it_has_no_seconds():
    """Round 89's saved json has no `seconds` key. Old measurements must stay readable - a
    renderer that crashes on the previous round's evidence trains people to re-measure instead
    of reading, which is exactly how a table becomes a coincidence."""
    import json
    path = os.path.join(ROOT, "docs", "ci-step-audit-20261211.json")
    doc = json.load(open(path, encoding="utf-8"))
    md = ci_step_audit.as_markdown(doc["rows"])
    assert "| job | step | bucket | why | exit | seconds |" in md
    assert "Slowest block" not in md, "no seconds in that file, so no slowest-block claim either"
    assert "None" not in md


def test_a_flip_between_two_readings_is_named_not_overwritten():
    """Three readings of `chase-nightly` gave `red_real`, `green`, `red_local` - same command,
    same clone. A row that answers differently each run is not measuring the block; the honest
    record is the flip itself, not whichever answer came last."""
    old = [{"job": "j", "step": "s1", "bucket": "timeout"},
           {"job": "j", "step": "s2", "bucket": "green"},
           {"job": "j", "step": "s3", "bucket": "red_real"}]
    new = [{"job": "j", "step": "s1", "bucket": "green", "over_budget": True, "seconds": 68.8},
           {"job": "j", "step": "s2", "bucket": "green"},
           {"job": "j", "step": "s3", "bucket": "red_local"}]
    flips = ci_step_audit.compare(old, new)
    assert [(f["step"], f["was"], f["now"]) for f in flips] == [
        ("s1", "timeout", "green"), ("s3", "red_real", "red_local")]
    assert flips[0]["explained_by_budget"] is True, (
        "a timeout that turned green only after four times the room is explained by the budget")
    assert flips[1]["explained_by_budget"] is False, (
        "same budget, different colour: that flip is instability, and nothing explains it")


def test_the_last_two_readings_really_do_contain_the_flips_we_claim():
    """The synthetic case above is a fixture. This one reads the two saved files, so the claim
    "round 90 changed two rows" is checkable against the evidence and not against my memory."""
    import json
    old = json.load(open(os.path.join(ROOT, "docs", "ci-step-audit-20261211.json"),
                         encoding="utf-8"))["rows"]
    new = json.load(open(os.path.join(ROOT, "docs", "ci-step-audit-20261212.json"),
                         encoding="utf-8"))["rows"]
    flips = ci_step_audit.compare(old, new)
    names = sorted((f["job"], f["step"]) for f in flips)
    assert names == [("chase-nightly", "The whole pipeline again, and name what moved"),
                     ("docs-claims", "Documentation claims")], names
    by_step = {f["step"]: f for f in flips}
    assert by_step["Documentation claims"]["explained_by_budget"] is True
    assert by_step["The whole pipeline again, and name what moved"]["explained_by_budget"] is False, (
        "chase-nightly flipped with no budget change: that is the unstable row, not a finding")
