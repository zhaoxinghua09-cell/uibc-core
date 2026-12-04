"""A second implementation in a third language has to disagree loudly if the format is wrong."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import third_language as tl  # noqa: E402

DOC = ROOT / "docs" / "verifier-languages.json"
MD = ROOT / "docs" / "VERIFIER-LANGUAGES.md"


def _doc():
    return json.loads(DOC.read_text(encoding="utf-8"))


def test_the_reading_reproduces_byte_for_byte():
    assert tl.build() == _doc()
    assert tl.render_md(_doc()) == MD.read_text(encoding="utf-8")


def test_either_it_ran_or_it_is_skipped_never_passed():
    doc = _doc()
    assert doc["status"] in {"ran", "skipped"}
    if doc["status"] == "skipped":
        assert doc["cross_check"]["agree_with_python"] is None


def test_a_skipped_run_does_not_claim_a_language():
    doc = _doc()
    if doc["status"] == "skipped":
        assert "go" not in doc["languages"]


def test_the_two_checkers_agree_on_both_cases():
    doc = _doc()
    if doc["status"] != "ran":
        return
    assert doc["cross_check"]["agree_with_python"] is True
    assert doc["cross_check"]["agree_with_expected"] is True
    assert [r["verdict"] for r in doc["cases"]] == ["valid", "invalid"]


def test_the_go_checker_refuses_a_non_integral_number_instead_of_rounding():
    go = tl._go_binary()
    if not go:
        return
    work = Path("/tmp/go-number-probe")
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(ROOT / "docs" / "outsider-bundle" / "cases" / "01-allow", work)
    receipt = json.loads((work / "receipt.json").read_text(encoding="utf-8"))
    receipt["latency_us"] = 842.5
    (work / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    proc = subprocess.run([go, "run", "main.go", "--case", str(work)], cwd=str(ROOT / "tools" / "verify-go"),
                          capture_output=True, text=True, timeout=300,
                          env={**__import__("os").environ, "GO111MODULE": "off", "GOCACHE": "/tmp/go-build-cache"})
    assert proc.returncode != 0
    assert "not integral" in proc.stderr
    shutil.rmtree(work, ignore_errors=True)


def test_the_page_states_what_three_languages_do_not_buy():
    text = MD.read_text(encoding="utf-8")
    if _doc()["status"] == "ran":
        assert "not three independent confirmations" in text
