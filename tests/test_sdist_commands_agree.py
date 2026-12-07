"""Local and CI must judge the archive with the same commands, or there are two truths.

`make sdist-check` was written to reproduce the `sdist-self-check` job locally. Nothing
kept the two in step: CI could start running the suite from a different directory, or drop
the "collected enough tests" assertion, and the local target would go on passing while
meaning something else. That is the same failure the Makefile was created to end - a
second description of the checks - one level down.

What is compared is the part that decides the result:

1. the archive is built with `build --sdist`;
2. it is extracted into a temporary directory and the suite runs from inside the
   unpacked `uibc_core-*`;
3. the suite that runs is `pytest tests`;
4. the collected count is asserted, so a suite that silently collected fewer tests fails.

What is allowed to differ is how `pytest` gets into the environment: CI installs it from
wheels because it runs on a runner with no guarantee of a usable interpreter path, and
copying that into the Makefile would make the local target depend on the network. The
difference is packaging, not judgement, and this test says so explicitly rather than
allowing a general drift.
"""

import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
# The archive does not carry .github/ or the Makefile: they are how the repository is
# built, not what it ships. A test that compared two absent files would fail inside the
# sdist for a reason that has nothing to do with what it checks - the same shape of
# accident as rounds 22, 27 and 31 - so it skips there instead of asserting nothing.
if not (REPO / ".github" / "workflows" / "ci.yml").is_file() or not (REPO / "Makefile").is_file():
    pytest.skip("this comparison needs the repository, not the archive", allow_module_level=True)

MAKEFILE = (REPO / "Makefile").read_text(encoding="utf-8")
CI = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def _job(name):
    """The lines of one top-level job: from its key until the next two-space key."""
    lines = CI.splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == name + ":")
    out = [lines[start]]
    for line in lines[start + 1:]:
        if re.match(r"^  [A-Za-z][A-Za-z0-9_-]*:\s*$", line):
            break
        out.append(line)
    return "\n".join(out)


def sdist_job():
    return _job("sdist-self-check")


def makefile_target(name):
    start = MAKEFILE.index("\n%s:" % name)
    rest = MAKEFILE[start:]
    nxt = re.search(r"\n[a-z][a-z0-9-]+:", rest[1:])
    return rest if nxt is None else rest[: nxt.start() + 1]


def test_both_build_an_sdist_from_the_same_command():
    job = sdist_job()
    target = makefile_target("sdist-check")
    assert "build --sdist" in job
    assert "build --sdist" in target


def test_both_run_the_suite_from_inside_the_unpacked_archive():
    job = sdist_job()
    target = makefile_target("sdist-check")
    for text, name in ((job, "ci.yml"), (target, "Makefile")):
        assert "tar xzf" in text and "uibc_core-*" in text, name
        assert re.search(r"cd \S*uibc_core-\*.*pytest tests", text, re.S), \
            "%s no longer runs pytest from inside the unpacked archive" % name


def test_both_assert_the_archive_carried_enough_tests():
    job = sdist_job()
    target = makefile_target("sdist-check")
    for text, name in ((job, "ci.yml"), (target, "Makefile")):
        assert "--collect-only" in text, "%s stopped collecting before running" % name
        assert re.search(r"-ge 500", text), "%s dropped the collected-count floor" % name


def test_the_only_allowed_difference_is_how_pytest_arrives():
    job = sdist_job()
    target = makefile_target("sdist-check")
    # CI installs pytest and the package's extras from wheels inside the archive.
    assert "pip wheel" in job and "pip install" in job
    assert "pip install" not in target, (
        "the local target now installs inside the archive; either CI and the Makefile have "
        "drifted, or the local check needs the network - decide which, do not let it happen")


def test_the_target_is_declared_phony():
    phony = MAKEFILE.split(".PHONY:", 1)[1].split("\n", 1)[0]
    for target in ("sdist-check", "anchor-replan", "reseal-plan"):
        assert target in phony, "%s is not phony" % target
