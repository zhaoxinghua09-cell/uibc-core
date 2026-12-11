"""Smoke the cross-language mutant sweep in CI.

The full sweep over 58 packages takes minutes because it spawns the JavaScript
verifier once per mutant; CI runs a six-case slice and asserts the properties
rather than the wall-clock. The command a stranger runs is the same one, without
``--limit``:

    python tools/cross_lang_mutant_sweep.py --json
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from uibc_core.verify import verify  # noqa: E402

CASE17 = REPO / "conformance" / "cases" / "17-tamper-the-seal"
CASE01 = REPO / "conformance" / "cases" / "01-the-shipped-package-untouched"


def test_sweep_agrees_on_a_slice():
    out = subprocess.run([sys.executable, "tools/cross_lang_mutant_sweep.py", "--json", "--limit", "6"],
                         cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    assert out.stdout, out.stderr
    summary = json.loads(out.stdout)
    assert summary["mutants_run"] >= 40, summary
    assert summary["mutant_disagreements"] == [], summary["mutant_disagreements"]
    assert summary["meaning_mutation_passed_anything"] == [], summary["meaning_mutation_passed_anything"]
    assert summary["formatting_changed_verdict"] == [], summary["formatting_changed_verdict"]
    assert summary["check_disagreements"] == [], summary["check_disagreements"]
    assert summary["duplicate_check_ids"] == [], summary["duplicate_check_ids"]
    assert summary["checks_compared"] > 0, summary
    assert out.returncode == 0, (out.returncode, out.stderr[-400:])

def test_a_kind_is_classified_by_what_it_measured():
    """No kind may be gated on its name. classify() reads the run.

    The rows below are exactly the shapes the ruler distinguishes: nothing
    moved, everything rejected, some moved and some did not. If someone later
    adds a mutation kind and writes it into a gated tuple, this fails before the
    gate can demand anything of a mutation that was never shown to break.
    """
    from tools.cross_lang_mutant_sweep import classify

    rows = [
        {"mutation": "whitespace", "js": "FAIL", "py": "FAIL", "baseline_js": "FAIL", "baseline_py": "FAIL"},
        {"mutation": "invalid-json", "js": "FAIL", "py": "FAIL", "baseline_js": "PASS", "baseline_py": "PASS"},
        {"mutation": "timestamp", "js": "FAIL", "py": "FAIL", "baseline_js": "PASS", "baseline_py": "PASS"},
        {"mutation": "timestamp", "js": "PASS", "py": "PASS", "baseline_js": "PASS", "baseline_py": "PASS"},
    ]
    classes = classify(rows)
    assert classes["whitespace"] == "verdict-neutral", classes
    assert classes["invalid-json"] == "rejected-by-both", classes
    assert classes["timestamp"] == "observed", classes


def test_the_frozen_corpus_rebuilds_byte_for_byte():
    """--freeze then --verify-freeze: the generated corpus, not just the verdicts.

    A stranger cannot inspect the temp directories the sweep builds. Freezing
    their digests is what lets them rebuild the same mutants and check that the
    packages they rebuilt are the packages this run judged.
    """
    tmp = tempfile.mkdtemp(prefix="uibc-freeze-")
    try:
        frozen = Path(tmp) / "corpus.json"
        first = subprocess.run([sys.executable, "tools/cross_lang_mutant_sweep.py",
                                "--limit", "3", "--freeze", str(frozen)],
                               cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        assert first.returncode == 0, (first.stdout[-400:], first.stderr[-400:])
        assert frozen.exists()
        again = subprocess.run([sys.executable, "tools/cross_lang_mutant_sweep.py",
                                "--limit", "3", "--verify-freeze", str(frozen)],
                               cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        assert again.returncode == 0, (again.stdout[-400:], again.stderr[-400:])
        assert "0 failure(s)" in again.stdout, again.stdout[-400:]

        data = json.loads(frozen.read_text(encoding="utf-8"))
        assert data["schema"] == "uibc-mutant-corpus/0"
        assert data["mutants"] and len(data["entries"]) == data["mutants"]
        # A digest that was edited after the fact must be caught, not absorbed.
        data["entries"][0]["digest"] = "0" * 64
        frozen.write_text(json.dumps(data), encoding="utf-8")
        tampered = subprocess.run([sys.executable, "tools/cross_lang_mutant_sweep.py",
                                   "--limit", "3", "--verify-freeze", str(frozen)],
                                  cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        assert tampered.returncode == 1, (tampered.stdout[-400:], tampered.stderr[-400:])
        assert "digest differs" in tampered.stdout
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def test_an_unreadable_seal_fails_once_and_does_not_also_read_as_unsigned():
    """Case 17 regression.

    The package's seal.json cannot be parsed. Before 2026-12-03 the seal branch
    appended S6=FAIL for that and then fell through to the unsigned branch, which
    appended a second S6 carrying INCONCLUSIVE - and a consumer keyed by id read
    whichever row it met last. The pair is worse than either row: the package
    was judged, judged bad, and could still be read as unjudged.
    """
    report = verify(str(CASE17))
    s6 = [c for c in report["checks"] if c["id"] == "S6"]
    assert len(s6) == 1, s6
    assert s6[0]["result"] == "FAIL", s6[0]
    ids = [c["id"] for c in report["checks"]]
    assert len(ids) == len(set(ids)), "a check id is reported twice: %s" % ids
    assert report["result"] == "FAIL"


def test_an_unsigned_package_still_reads_as_unsigned():
    """The other side of the same regression: no seal file at all."""
    tmp = tempfile.mkdtemp(prefix="uibc-unsigned-")
    try:
        work = Path(tmp) / "pkg"
        shutil.copytree(CASE01, work)
        (work / "signatures" / "seal.json").unlink()
        report = verify(str(work))
        s6 = [c for c in report["checks"] if c["id"] == "S6"]
        assert len(s6) == 1, s6
        assert s6[0]["result"] == "INCONCLUSIVE", s6[0]
        assert report["result"] != "PASS", report["result"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
