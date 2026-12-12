"""Round 88: the `run:` block is executed, not just parsed.

A YAML lint proves a workflow reads. It does not prove the shell inside a step runs. Until
round 87 this repository had no way to find that out except by pushing and reading a run it
does not control. `tools/ci_step_body.py` closes that gap the only honest way available: it
takes the block out of `ci.yml` verbatim and runs it with the same shell, on a machine that is
not a runner - and the tool prints that sentence before it prints anything else.

What these tests pin is narrow on purpose: the block is extractable, it executes, it writes
the summary, and **a token handed to it does not appear in what it writes**. The last one is
the only one that matters for safety - a step whose output goes to a summary page that the
world can read must not reprint the secret it was given, and nobody notices a leak like that
until it is on the page.
"""
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Measured on run 48937859705: an unpacked source archive carries tests/ and not
# .github/workflows/, so every test here opened a path that cannot exist in the archive
# and reported it as a failure. The workflow file itself is not shipped (MANIFEST.in says so),
# therefore this module skips there rather than pretending the archive is a repository.
NOT_SHIPPED = "the source archive does not ship .github/workflows, so there is no ci.yml to read"
# Round 95: the step bodies are `bash -e -c` strings, and the tool runs them with bash.
# A Windows machine that has no bash raised FileNotFoundError and reported four failures
# that describe the machine, not the workflow. Skipping is the honest word for "not
# attempted"; CI's runners always have bash, so nothing is hidden by it there.
NO_BASH = "this machine has no bash, and the step bodies are bash; the runner does"
import shutil

pytestmark = [
    pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, ".github", "workflows")),
                       reason=NOT_SHIPPED),
    pytest.mark.skipif(shutil.which("bash") is None, reason=NO_BASH),
]
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ci_step_body  # noqa: E402

TOOL = os.path.join("tools", "ci_step_body.py")
PUSH_STEP = "Ask whether this machine could push"
SENTINEL = "ghp_THIS_MUST_NOT_APPEAR_001"


def _run(*args):
    return subprocess.run([sys.executable, TOOL] + list(args), cwd=ROOT,
                          capture_output=True, text=True, timeout=180)


def test_every_run_block_in_the_workflow_is_extractable():
    """If this reader cannot see a step, nobody runs it: a step it skips is a step whose shell
    has never been tried. So the count is compared against a plain grep of the file, and a
    disagreement fails rather than silently comparing fewer steps."""
    bodies = ci_step_body.blocks()
    total = sum(len(steps) for steps in bodies.values())
    with open(ci_step_body.CI, encoding="utf-8") as fh:
        text = fh.read()
    # every `run:` in the file, minus the ones in comments
    declared = len([l for l in text.split("\n")
                    if re.match(r"^\s+(run:\s|run:\s*\|)", l) and not l.lstrip().startswith("#")])
    assert total == declared, ("this reader found %d run block(s) and the file declares %d - a "
                              "block it cannot see is a block no one has executed"
                              % (total, declared))


def test_the_push_readiness_step_is_the_bytes_we_think_it_is():
    """The step that runs the preflight must start with the preflight. If someone reorders it,
    or puts the `|| true` on the wrong side of a `>>`, the summary is written from a different
    command than the one this repository documents."""
    body = ci_step_body.blocks()["verdict"][PUSH_STEP]
    lines = [l.strip() for l in body.split("\n") if l.strip()]
    assert lines[0] == ('python tools/push_readiness.py --step-summary >> '
                        '"$GITHUB_STEP_SUMMARY" || true'), lines[0]
    assert lines[1].startswith("python tools/push_readiness.py --json >"), lines[1]


@pytest.mark.parametrize("env", [(), ("GITHUB_TOKEN=" + SENTINEL,)])
def test_the_step_body_runs_and_writes_a_summary(env):
    """Both environments are exercised, because both are real: a build host with nothing, and a
    job with a token. The second is the one that produces `account_unresolved`."""
    res = _run("--job", "verdict", "--step", PUSH_STEP, *sum([["--env", e] for e in env], []))
    assert res.returncode == 0, res.stdout + res.stderr
    assert "RAN HERE, NOT ON A RUNNER" in res.stdout, (
        "the tool has to say what it is before it says anything else")
    assert "### Could this machine push?" in res.stdout
    assert not os.path.exists(os.path.join(ROOT, "push-readiness.json")), (
        "the body writes push-readiness.json and the tool must not leave it behind")
    if env:
        assert "account_unresolved" in res.stdout, res.stdout
    else:
        assert "no_credential" in res.stdout


@pytest.mark.parametrize("where", ["stdout", "stderr"])
def test_a_token_fed_to_the_step_never_reaches_the_summary(where):
    """The summary page is public. The step is given a token. Nothing it prints may contain
    that token - not the table, not a traceback, not a debug line someone adds later."""
    res = _run("--job", "verdict", "--step", PUSH_STEP, "--env", "GITHUB_TOKEN=" + SENTINEL)
    assert res.returncode == 0, res.stdout + res.stderr
    assert SENTINEL not in res.stdout, "the token value appeared in stdout"
    assert SENTINEL not in res.stderr, "the token value appeared in stderr"
    assert "GITHUB_TOKEN" in res.stdout, (
        "the step should still say the token's name - that is the difference between naming a "
        "credential and printing one")


def test_the_tool_refuses_to_guess_at_a_step_that_does_not_exist():
    res = _run("--job", "verdict", "--step", "A step nobody wrote")
    assert res.returncode != 0
    body = res.stdout + res.stderr
    assert "has no run block named" in body
    assert PUSH_STEP in body, "the refusal should list what does exist"

def test_a_step_named_twice_in_one_job_is_not_swallowed():
    """`generated-in-sync` guards its writers with four steps all called "And that check can
    fail", one per guard. Keying by name alone lost three of them, and the total count above is the only reason
    it was noticed. A reader that silently drops steps reports a pipeline safer than the one
    that exists, so the duplicate gets a label instead of a shrug."""
    bodies = ci_step_body.blocks()
    steps = bodies["generated-in-sync"]
    same = [k for k in steps if k.startswith("And that check can fail")]
    assert len(same) == 4, same
    assert same == ["And that check can fail", "And that check can fail #2",
                    "And that check can fail #3", "And that check can fail #4"], same
    assert len({v for v in steps.values()}) == len(steps), (
        "two labelled steps hold the same body - a label that points at the wrong block is "
        "worse than no label")

