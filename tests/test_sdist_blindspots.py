"""The check that catches the module the archive forgot, before CI does.

The fake modules below are source text, and one of them once said `def test_it():` inside a
string - which docs/EVIDENCE-INDEX.md counts by regex, so the page's "test functions" number
came out one high and tests/test_our_standing.py went red over a fixture. Its functions are
named for what they do now, not for the pytest prefix.

`tools/sdist_blindspot.py` finds test modules that name a repo-only path (`.github/`,
`.git`, `.githooks/`) with no guard for "this archive has no such directory". Three
`sdist-self-check` reds in a row were that shape, each found by a run, fixed by hand,
and repeated by the next module. These tests hold the rule itself, and hold it to
finding the real tree clean.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import sdist_blindspot  # noqa: E402

UNGUARDED = '''
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github", "workflows", "ci.yml")

def opens_the_workflow():
    assert open(WF).read()
'''

GUARDED_SKIPIF = '''
import os
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github", "workflows", "ci.yml")
pytestmark = pytest.mark.skipif(not os.path.isfile(WF), reason="no workflow in an sdist")
'''

GUARDED_MODULE_SKIP = '''
import os
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github", "workflows", "ci.yml")
if not os.path.isfile(WF):
    pytest.skip("no workflow here", allow_module_level=True)
'''


def test_a_module_that_opens_the_workflow_without_a_guard_is_a_finding():
    found = sdist_blindspot.problems([("tests/x.py", UNGUARDED)])
    assert found and ".github" in found[0], found


def test_a_skipif_at_module_level_is_a_guard():
    assert sdist_blindspot.problems([("tests/x.py", GUARDED_SKIPIF)]) == []


def test_a_module_level_skip_is_a_guard():
    assert sdist_blindspot.problems([("tests/x.py", GUARDED_MODULE_SKIP)]) == []


def test_a_relative_import_segment_is_not_a_repository_path():
    src = ("import os\nROOT = os.path.join(os.path.dirname(__file__), '..')\n")
    assert sdist_blindspot.problems([("tests/x.py", src)]) == []


def test_a_plain_http_url_is_not_a_repository_path():
    src = "URL = 'https://api.github.com/repos/UIBC/uibc-core'\n"
    assert sdist_blindspot.problems([("tests/x.py", src)]) == []


def test_the_real_tree_passes():
    assert sdist_blindspot.problems(sdist_blindspot.scan(ROOT)) == []
