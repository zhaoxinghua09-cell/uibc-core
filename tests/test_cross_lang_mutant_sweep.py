"""Smoke the cross-language mutant sweep in CI.

The full sweep over 58 packages takes minutes because it spawns the JavaScript
verifier once per mutant; CI runs a six-case slice and asserts the properties
rather than the wall-clock. The command a stranger runs is the same one, without
``--limit``:

    python tools/cross_lang_mutant_sweep.py --json
"""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_sweep_agrees_on_a_slice():
    out = subprocess.run([sys.executable, "tools/cross_lang_mutant_sweep.py", "--json", "--limit", "6"],
                         cwd=REPO, capture_output=True, text=True, timeout=600)
    assert out.stdout, out.stderr
    summary = json.loads(out.stdout)
    assert summary["mutants_run"] >= 40, summary
    assert summary["mutant_disagreements"] == [], summary["mutant_disagreements"]
    assert summary["meaning_mutation_passed_anything"] == [], summary["meaning_mutation_passed_anything"]
    assert summary["formatting_changed_verdict"] == [], summary["formatting_changed_verdict"]
    assert out.returncode == 0, (out.returncode, out.stderr[-400:])
