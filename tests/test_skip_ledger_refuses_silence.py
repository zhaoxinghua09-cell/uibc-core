"""The skip ledger has to fail on silence - and has to fail on the right thing.

A page that lists every skip is only useful if a new one cannot appear without it. So
this guard does two things: it runs the tool over the real test tree, and it feeds the
same rule a fake ledger where the answer is known.

Without the fake ledger the guard would pass on any page, including one that lists
nothing, because a check that only ever sees a clean input cannot tell "no problems"
from "no rule".
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import skip_ledger  # noqa: E402


def _run(*argv):
    return subprocess.run([sys.executable, "tools/skip_ledger.py"] + list(argv),
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8")


def test_the_real_tree_passes():
    proc = _run("--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "SKIP-LEDGER OK" in proc.stdout


def test_a_skip_with_no_reason_is_reported():
    bad = skip_ledger.problems([{"file": "tests/x.py", "line": 7, "scope": "test",
                                 "reason": None, "dynamic": False, "cond": ""}],
                               page_text="")
    assert any("has no reason" in b for b in bad), bad


def test_a_shrug_is_reported_as_a_shrug():
    bad = skip_ledger.problems([{"file": "tests/x.py", "line": 7, "scope": "test",
                                 "reason": "no CI", "dynamic": False, "cond": ""}],
                               page_text="")
    assert any("under" in b for b in bad), bad


def test_a_file_that_skips_and_is_not_on_the_page_is_reported():
    rows = [{"file": "tests/ghost.py", "line": 3, "scope": "module",
             "reason": "this distribution does not carry that file at all",
             "dynamic": False, "cond": ""}]
    bad = skip_ledger.problems(rows, page_text="# page with no table\n")
    assert any("not on the page" in b for b in bad), bad


def test_a_page_whose_totals_disagree_is_reported():
    rows = [{"file": "tests/ghost.py", "line": 3, "scope": "module",
             "reason": "this distribution does not carry that file at all",
             "dynamic": False, "cond": ""}]
    page = "| `tests/ghost.py` | 3 | module | ok |\n跳过点 **9** 个，分布在 **9** 个文件里\n"
    bad = skip_ledger.problems(rows, page_text=page)
    assert any("the tool counts 1 in 1" in b for b in bad), bad


def test_a_formatted_reason_is_read_not_called_absent():
    """The first version of the extractor reported 45 sites as silent.

    Their reason was an f-string. That was a defect in the reader, not in the tests, so
    the rule must accept a formatted reason as a reason.
    """
    sites = skip_ledger.sites_in(os.path.join(ROOT, "tools", "skip_ledger.py"))
    assert isinstance(sites, list)
    rows = [{"file": "a.py", "line": 1, "scope": "test",
             "reason": '"%s is not in this distribution" % path', "dynamic": True, "cond": ""}]
    bad = skip_ledger.problems(rows, page_text="")
    assert not any("has no reason" in b or "under" in b for b in bad), bad


def test_the_page_is_regenerated_by_the_rebuild_and_not_by_hand():
    """A generated page that `make reseal` rewrites must be declared as generated."""
    text = open(os.path.join(ROOT, "tools", "rebuild.py"), encoding="utf-8").read()
    assert '"docs/SKIP-LEDGER.md"' in text
    assert "skip_ledger.py" in text


# --- the mechanism classification -------------------------------------------

def test_a_guard_is_classified_by_what_is_missing():
    """`path`, `environment` and `interpreter` are not the same finding.

    A whole-file guard about `.github/` is honest for anyone installing from an sdist;
    a guard about `UIBC_..._CORPUS` is a material we did not hand out; `which('node')`
    is a program that happens not to be installed. Collapsing them into one row would
    hide which of the three is worth fixing.
    """
    assert skip_ledger.mechanism("not os.path.isfile(WORKFLOW)") == "path"
    assert skip_ledger.mechanism("not os.path.isdir(CORPUS)") == "path"  # no environment binding
    assert skip_ledger.mechanism("not os.path.isdir(CORPUS)", bound={"CORPUS"}) == "environment"
    assert skip_ledger.mechanism("not CORPUS", bound={"CORPUS"}) == "environment"
    assert skip_ledger.mechanism("not os.environ.get('UIBC_X')") == "environment"
    assert skip_ledger.mechanism("shutil.which('node') is None") == "interpreter"
    assert skip_ledger.mechanism("") == "other"
    assert skip_ledger.mechanism("1 == 1") == "other"


def test_the_vendored_corpus_is_a_path_not_an_environment_variable():
    """The same identifier names two different things in two files.

    `tests/test_vendored_corpus.py` binds `CORPUS = vv.CORPUS`, a directory inside the
    repository; the seven corpus tests bind `CORPUS = os.environ.get("UIBC_...")`.
    Reading only the guard text makes them identical, and the first classifier did
    exactly that - it filed the vendored corpus under "environment" and claimed a
    variable that nobody sets.
    """
    here = os.path.join(ROOT, "tests")
    assert skip_ledger.env_bound_names(os.path.join(here, "test_vendored_corpus.py")) == set()
    assert "CORPUS" in skip_ledger.env_bound_names(
        os.path.join(here, "test_authority_at_dispatch_corpus.py"))


def test_the_mechanism_table_on_the_page_must_match_the_tool():
    """Negative control: a page that undercounts one mechanism is a failure.

    The page is generated, so this catches the case where a guard changes class and the
    page is not regenerated - the counts are the only thing that would look stale.
    """
    rows = [{"file": "tests/test_skip_ledger_refuses_silence.py", "line": 7, "scope": "module",
             "reason": "x" * 30, "dynamic": False, "cond": "not os.path.isfile(WORKFLOW)"}]
    page = "| `path` | 0 | 0 | m | c |\n"
    bad = skip_ledger.problems(rows, page_text=page)
    assert any("mechanism row for 'path'" in b or "page says path has" in b for b in bad), bad
