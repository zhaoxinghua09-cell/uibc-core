"""Every CI job must have an entry point, and the ones that don't must say why.

The defect this guards is the one that already shipped: round 32 delivered a `make check`
that did not run the linter while the `lint` job did. Two copies of a command list agree on
the day they are written. What is asserted here is not that the reasons in
`docs/CI-ENTRY-POINTS.md` are good - that is a judgement, and this project has spent several
rounds refusing to put judgements behind a gate. What is asserted:

  * a job with no `make` step and no exemption row is a failure;
  * an exemption row naming a job that no longer exists is a failure;
  * the reading is not vacuous (the workflow was actually parsed);
  * the doc's stated counts are the counts the tool takes.

The last one matters because a page of counts drifts toward the flattering direction: the
number of converted jobs grows, the page keeps saying the old number, and nobody subtracts.
"""
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "ci_entry_parity.py")
DOC = os.path.join(ROOT, "docs", "CI-ENTRY-POINTS.md")
# The sdist does not ship .github/workflows: in an unpacked archive there is no
# workflow to parse, and a guard that fails for absence is a guard that gets deleted.
# Everything this module asserts is about a checkout, so it is skipped outside one.
if not os.path.isfile(os.path.join(ROOT, ".github", "workflows", "ci.yml")):
    pytest.skip("sdist does not ship .github/workflows; repo-only guard",
                allow_module_level=True)

sys.path.insert(0, os.path.join(ROOT, "tools"))
import ci_entry_parity as cep  # noqa: E402


def _check():
    return subprocess.run([sys.executable, TOOL, "--check"], capture_output=True, text=True)


def test_the_workflow_was_actually_parsed():
    jobs = cep._jobs()
    assert len(jobs) >= 10, "the parser found %d jobs; it stopped reading the file" % len(jobs)
    assert {"lint", "docs-claims", "test"} <= set(jobs)


def test_no_job_is_inline():
    r = cep.reading()
    assert r["inline"] == [], (
        "these jobs carry their own copy of commands and have no written reason: %r"
        % [(i["job"], i["steps"]) for i in r["inline"]])


def test_the_check_passes_on_the_current_tree():
    out = _check()
    assert out.returncode == 0, out.stdout + out.stderr


def test_the_doc_states_the_counts_the_tool_takes():
    r = cep.reading()
    text = open(DOC, encoding="utf-8").read()
    # The page states four numbers in a bullet list; read them where they are stated.
    m_jobs = re.search(r"^- job \*\*(\d+)\*\*", text, re.M)
    m_behind = re.search(r"在目标后面 \*\*(\d+)\*\*", text)
    m_exempt = re.search(r"豁免 \*\*(\d+)\*\*", text)
    m_inline = re.search(r"内联判决步 \*\*(\d+)\*\*", text)
    assert m_jobs and m_behind and m_exempt and m_inline, "the page's count lines are missing"
    assert int(m_jobs.group(1)) == r["jobs"]
    assert int(m_behind.group(1)) == len(r["behind_a_target"])
    assert int(m_exempt.group(1)) == len(r["exempt"])
    assert int(m_inline.group(1)) == r["inline_steps"]


def test_every_exemption_row_has_a_reason_longer_than_a_shrug():
    """A row says "no target can own this job", so the table must name exactly the jobs
    that are not behind one.

    Until round 39 this test carried `len(rows) >= 5` as a floor against shrinking the
    table to hide jobs. That floor was a guess about the count, and a guess goes stale
    silently: round 39 moved three jobs (`test-macos`, `test-with-extras`,
    `second-implementation`) behind `make receipt-of-this-tree` and the floor failed
    while the property it was protecting still held. The property is an identity, so
    state it as one: table == jobs without a `make` step. A job that gains a target
    must lose its row; a job with neither a target nor a row is already a failure
    (`inline`), so the two rules together cover every job exactly once.
    """
    rows = cep.exemptions()
    jobs = cep._jobs()
    behind = set(cep.reading()["behind_a_target"])
    assert sorted(rows) == sorted(set(jobs) - behind), (
        sorted(rows), sorted(set(jobs) - behind))
    for job, why in rows.items():
        assert len(why) > 30, "%s is exempted in fewer than 30 characters: %r" % (job, why)


WRITERS = ("--run", "render_outsider_board.py --write", "rebuild.py --all",
           "skip_ledger.py --write", "> docs/")


def _pr_gated_writers(lines):
    """Steps gated on `pull_request` whose run body runs a writer. Static, narrow."""
    out, name, cond, body, in_run = [], None, "", [], False
    for raw in lines:
        s = raw.strip()
        if s.startswith("- name:"):
            if name and "pull_request" in cond and any(w in b for b in body for w in WRITERS):
                out.append(name)
            name, cond, body, in_run = s[7:].strip(), "", [], False
            continue
        if s.startswith("if:"):
            cond = s
            continue
        if s.startswith("run:"):
            in_run = True
            continue
        if in_run and s and not s.startswith("- "):
            body.append(s)
        elif in_run and s.startswith("- "):
            in_run = False
    if name and "pull_request" in cond and any(w in b for b in body for w in WRITERS):
        out.append(name)
    return out


def test_no_pull_request_step_rewrites_a_tracked_file_before_judging_it():
    """The defect of round 39, pinned.

    A PR step that reseals the tree is followed by `rebuild.py --stable`, which compares
    the disk with the head commit; the reseal itself has just made the two different.
    The step and the rule contradict each other, so the runner can only be red about
    itself - measured on run 47902907358, six legs, one head, all `stale: receipt`.
    A receipt has to be born with the commit that carries it, which a pull request never
    has. So no step gated on `pull_request` may run a writer.
    """
    real = _pr_gated_writers(open(os.path.join(ROOT, ".github", "workflows", "ci.yml"),
                                  encoding="utf-8").read().splitlines())
    assert real == [], real


def test_the_pr_gated_writer_rule_is_not_vacuous():
    """Negative control: the scanner must catch the step this round deleted."""
    fake = [
        "      - name: Seal the receipt for this tree (pull requests)",
        "        if: github.event_name == 'pull_request'",
        "        run: |",
        "          python tools/outsider_rerun.py --run",
        "          python tools/render_outsider_board.py --write",
        "      - name: Next",
        "        run: make test",
    ]
    assert _pr_gated_writers(fake) == ["Seal the receipt for this tree (pull requests)"]


# --- the four ways this could be wrong# --- the four ways this could be wrong --------------------------------------

def test_negative_control_a_job_with_no_entry_and_no_reason_fails():
    jobs = {"lint": ["make lint"], "mystery": ["pytest tests -q"]}
    r = cep.reading(jobs=jobs, exempt={})
    assert [i["job"] for i in r["inline"]] == ["mystery"]


def test_negative_control_an_exemption_is_what_clears_it():
    jobs = {"mystery": ["pytest tests -q"]}
    r = cep.reading(jobs=jobs, exempt={"mystery": "an experiment nobody repeats by hand"})
    assert r["inline"] == []
    assert r["exempt"] == ["mystery"]


def test_negative_control_a_stale_exemption_is_a_failure():
    r = cep.reading(jobs={"lint": ["make lint"]}, exempt={"deleted-job": "a reason that outlived it"})
    assert r["stale_exemptions"] == ["deleted-job"]


def test_negative_control_an_install_step_is_not_a_judgement():
    jobs = {"x": ["python -m pip wheel --wheel-dir .ci-wheels pytest\npython -m pip install --no-deps .ci-wheels/*.whl"]}
    assert cep._judges(jobs["x"][0]) is False
    assert cep._judges("python tools/recheck.py") is True


def test_negative_control_a_make_step_is_not_counted_as_inline():
    assert cep._judges("make ci-trust") is False


@pytest.mark.parametrize("target", ["ci-generated-check", "ci-seal-check", "ci-recheck",
                                    "ci-evidence-index", "ci-docs-claims", "ci-trust", "ci-register"])
def test_every_target_the_workflow_calls_exists(target):
    makefile = open(os.path.join(ROOT, "Makefile"), encoding="utf-8").read()
    assert re.search(r"^%s:" % re.escape(target), makefile, re.M), (
        "%s is called by the workflow and is not defined in the Makefile" % target)
    workflow = open(os.path.join(ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8").read()
    assert "make %s" % target in workflow, (
        "%s exists and nothing calls it - the defect this round is about, one level up" % target)
