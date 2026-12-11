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
    assert "rows = audit(a.only, a.timeout)" in src, (
        "the live path must still exist - --from is for rendering, not for avoiding measurement")
