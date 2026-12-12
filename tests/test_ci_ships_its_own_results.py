"""The test leg must leave behind something a stranger can open.

Round 98 read five CI systems for the same property - who leaves a recomputable
scene when they fail - and found one: rekor uploads its compose logs on
`if: failure()` in six places. Ours left a red tally on a page that expires and
nothing else: eleven artifacts, none of them the test suite's own result.

This tests the repair, not the intention: `ci.yml` must run the leg with
`--junitxml`, and must upload that directory with `if: always()`. A scene that
only survives a green run is not a scene.
"""
import os

import pytest

yaml = pytest.importorskip("yaml")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CI = os.path.join(ROOT, ".github", "workflows", "ci.yml")

if not os.path.exists(CI):
    pytest.skip("the sdist ships no workflows, so there is no CI leg to read here",
                allow_module_level=True)


def _doc():
    return yaml.safe_load(open(CI, encoding="utf-8"))


def test_the_test_leg_writes_a_case_file():
    legs = [s for s in _doc()["jobs"]["test"]["steps"]
            if s.get("name") == "The CI test leg, as the Makefile defines it"]
    assert legs, "the leg step was renamed; this test names it on purpose"
    run = "\n".join(filter(None, [legs[0].get("run")]))
    assert "--junitxml=" in run, run
    assert "ci-junit" in run, run


def test_the_case_file_is_kept_on_failure_too():
    keep = [s for s in _doc()["jobs"]["test"]["steps"]
            if s.get("uses", "").startswith("actions/upload-artifact")
            and "ci-junit" in str(s.get("with", {}).get("path", ""))]
    assert keep, "nothing uploads ci-junit; the file dies with the runner"
    assert str(keep[0].get("if", "")).strip() == "always()", keep[0].get("if")
    assert keep[0]["with"].get("retention-days") == 7


def test_the_case_file_is_not_in_a_hidden_directory():
    """upload-artifact 的 include-hidden-files 默认 false，点开头的目录整份被丢掉。

    第一次上线就是这么丢的：pytest 写了文件，上传步骤报 no files were found，
    而且只在一条 warning 里说。目录名看不见就不许用。
    """
    keep = [s for s in _doc()["jobs"]["test"]["steps"]
            if s.get("uses", "").startswith("actions/upload-artifact")
            and "junit" in str(s.get("with", {}).get("path", ""))]
    path = str(keep[0]["with"]["path"])
    assert not path.startswith("."), path
