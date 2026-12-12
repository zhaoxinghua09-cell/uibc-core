"""The three-way table now has a gate - and the gate found it stale on day one.

`tools/canonicalize_threeway.py` writes `docs/canonicalize-threeway.json`: ten
canonicalisation vectors, three implementations of our own (shipped Python,
independent Python, the JS leg's jcs). Until round 98 it was a tool with no step
that noticed when a leg moved. First run of the new `--check`: the committed table
still carried `js_source_sha256 9bc8c678...`, which is the digest from 2026-12-03;
the JS source had changed on 2026-12-08 (`verify.mjs`, through main). Five days
of a document that claimed a digest its own code no longer had.

These tests hold the gate: it passes on a table that matches the legs, and it
names the field when one does not.
"""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "canonicalize_threeway.py")
DOC = os.path.join(ROOT, "docs", "canonicalize-threeway.json")


@pytest.mark.skipif(not os.path.exists(DOC), reason="the sdist ships no docs table, so the gate has nothing to compare")
def test_the_gate_passes_on_this_tree():
    r = subprocess.run([sys.executable, TOOL, "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "table agrees with the three legs" in r.stdout


@pytest.mark.skipif(not os.path.exists(DOC), reason="the sdist ships no docs table, so the gate has nothing to compare")
def test_a_moved_leg_is_named_not_counted(tmp_path):
    """Perturb one recorded digest; the gate must exit 3 and say which field moved."""
    doc = json.loads(open(DOC, encoding="utf-8").read())
    doc["js_source_sha256"] = "0" * 64
    copy = tmp_path / "table.json"
    copy.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    r = subprocess.run([sys.executable, TOOL, "--check", "--out", str(copy)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 3, r.stdout + r.stderr
    assert "js_source_sha256" in r.stdout
