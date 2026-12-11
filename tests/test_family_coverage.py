"""The family map is only worth having if a one-line mistake makes it fail.

docs/FAMILIES.json says which case sits in which family. It was drafted by reading
directory names; the first draft silently left out cases 16 and 35 and still looked
complete. That is the failure mode this file pins: not "is the map pretty", but
"does the tree contradict it, and does the checker say so".
"""

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP_PATH = os.path.join(ROOT, "docs", "FAMILIES.json")
TOOL = os.path.join(ROOT, "tools", "check_families.py")

pytestmark = pytest.mark.skipif(
    not os.path.isfile(TOOL),
    reason="tools/ is not shipped in every archive; this guard runs in a checkout")


def _run(*args):
    return subprocess.run([sys.executable, TOOL, *args], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def test_the_self_test_covers_the_five_ways_a_map_breaks():
    result = _run("--self-test")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "self-test 5/5" in result.stdout


@pytest.mark.skipif(not os.path.isfile(MAP_PATH), reason="the map is a docs-side artefact")
def test_the_committed_map_matches_the_tree():
    result = _run()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK: every case in exactly one family" in result.stdout


@pytest.mark.skipif(not os.path.isfile(MAP_PATH), reason="the map is a docs-side artefact")
def test_every_family_says_what_it_covers():
    with open(MAP_PATH, encoding="utf-8") as handle:
        doc = json.load(handle)
    assert doc.get("schema") == "uibc.conformance.families/1"
    for family, spec in doc["families"].items():
        assert spec.get("covers"), "%s carries no statement of what it covers" % family
        assert spec.get("cases"), "%s is empty" % family


def test_a_missing_map_is_reported_as_unmeasurable_not_as_a_pass():
    """Exit 3, not 0: 'I could not measure' must never read as 'nothing is wrong'."""
    missing = os.path.join(ROOT, "tools", "no-such-map-here.json")
    result = _run("--root", os.path.dirname(missing))
    assert result.returncode in (1, 3), result.stdout + result.stderr
    assert "MAP MISSING" in result.stdout or "case directories" in result.stdout
