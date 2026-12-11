"""The proof set must refuse a wrong rule, not just agree with the right one.

Skipped where z3 is absent, exactly like the proofs themselves; the receipt in
docs/decision-kernel-mutants.json records the run that did happen.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
HAVE_Z3 = importlib.util.find_spec("z3") is not None
RECEIPT = REPO / "docs" / "decision-kernel-mutants.json"


@pytest.mark.skipif(not HAVE_Z3, reason="z3-solver is not installed; proofs cannot run here")
def test_every_wrong_rule_is_caught(tmp_path):
    out = subprocess.run(
        [sys.executable, "tools/prove_kernel_mutants.py",
         "--receipt", str(tmp_path / "m.json")],
        cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    assert out.returncode == 0, out.stdout[-500:] + out.stderr[-500:]
    r = json.loads((tmp_path / "m.json").read_text(encoding="utf-8"))
    assert r["baseline_ok"] is True, r
    assert r["mutants"] >= 6, r["mutants"]
    assert r["mutants_uncaught"] == [], r["mutants_uncaught"]


@pytest.mark.skipif(not HAVE_Z3, reason="z3-solver is not installed; proofs cannot run here")
def test_the_committed_mutant_receipt_names_the_counterexample():
    assert RECEIPT.is_file()
    r = json.loads(RECEIPT.read_text(encoding="utf-8"))
    assert r["baseline_ok"] is True and r["baseline_properties_proved"] >= 17, r
    assert r["mutants_uncaught"] == [], r["mutants_uncaught"]
    for row in r["rows"]:
        assert row["caught"] is True, row
        assert row["example_counterexample"], row
