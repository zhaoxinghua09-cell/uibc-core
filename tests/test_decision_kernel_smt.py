"""The SMT proofs are optional tooling: skipped where z3 is not installed.

Skipped, not silently passed. A skip says "this did not run here", which is the
truth, and the receipt in docs/ records the run that did happen, with the z3
version, the property names and the digest of every emitted script.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
HAVE_Z3 = importlib.util.find_spec("z3") is not None
RECEIPT = REPO / "docs" / "decision-kernel-smt-receipt.json"


@pytest.mark.skipif(not HAVE_Z3, reason="z3-solver is not installed; proofs cannot run here")
def test_the_kernel_proofs_reproduce(tmp_path):
    out = subprocess.run(
        [sys.executable, "tools/decision_kernel_smt.py", "--receipt", str(tmp_path / "r.json")],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    assert out.returncode == 0, out.stdout[-500:] + out.stderr[-500:]
    r = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert r["properties_proved"] >= 17, r["properties_proved"]
    assert r["controls_refuted"] == 1, r
    assert r["vector_disagreements"] == [], r["vector_disagreements"]
    assert r["scripts_that_did_not_reprove"] == [], r


@pytest.mark.skipif(not HAVE_Z3, reason="z3-solver is not installed; proofs cannot run here")
def test_the_committed_receipt_still_reproduces():
    assert RECEIPT.is_file()
    out = subprocess.run(
        [sys.executable, "tools/decision_kernel_smt.py", "--verify", str(RECEIPT)],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    assert out.returncode == 0, out.stdout[-500:] + out.stderr[-500:]
    assert "reproduces" in out.stdout
