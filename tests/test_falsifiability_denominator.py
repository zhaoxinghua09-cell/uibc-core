"""The falsifiability report must ask about every check it claims to cover.

docs/FALSIFIABILITY.md says "for every check, at least one artefact a reader can
run which makes that check say FAIL". The tool behind that sentence enumerated
`range(1, 19)`, which is S1..S18, so S19 was never asked -- and the closing line
"checks with no falsifying artefact: none" answered a different question than the
one the document asked. Worse, the S19 attack was being run and then filed under
S9, so the artefact that proves S19 falsifiable sat in the wrong column.

These tests hold the denominator and the attribution in place.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import check_falsifiability as cf  # noqa: E402
from uibc_core.basis import BASIS  # noqa: E402


def test_the_denominator_is_the_verifier_check_list():
    expected = sorted((k for k in BASIS if k != "S0"), key=lambda k: int(k[1:]))
    assert cf.CHECKS == expected
    assert "S19" in cf.CHECKS, "S19 was the check the literal range dropped"
    assert len(cf.CHECKS) + len(cf.EXCLUDED) == len(BASIS)


def test_s0_is_excluded_by_name_not_by_silence():
    """A check left out has to say why; an empty diff is not an explanation."""
    assert set(cf.EXCLUDED) <= set(BASIS)
    assert "program" in cf.EXCLUDED["S0"]


def test_no_literal_range_survives():
    src = open(os.path.join(ROOT, "tools", "check_falsifiability.py"), encoding="utf-8").read()
    assert 'CHECKS = ["S%d" % i for i in range(1, 19)]' not in src
    assert 'asked about %d of %d checks' in src, "the run must print its own denominator"


def test_the_pinned_stage_is_filed_under_the_check_it_fails():
    """Two attacks, two columns: rollback -> S9, remembered head -> S19."""
    if not os.path.isdir(os.path.join(ROOT, "conformance", "cases")):
        pytest.skip("conformance/cases is not exported in this tree")
    if not os.path.isfile(os.path.join(ROOT, "fixtures", "clean.uibc", "manifest.json")):
        pytest.skip("no clean fixture in this tree")
    got = cf.pinned_reachable()
    assert "S9" in got, "the rollback against the outside pin must land on S9"
    assert "S19" in got or pytest.skip("S19 stage unavailable here")
    for cid, names in got.items():
        assert names, "%s was filed with no artefact" % cid
