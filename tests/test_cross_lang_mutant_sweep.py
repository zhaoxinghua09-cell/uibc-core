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
                         cwd=REPO, capture_output=True, text=True, timeout=600)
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
