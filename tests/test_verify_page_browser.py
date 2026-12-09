"""F2 must be measured in a browser, and the caveat must come back when the record goes stale.

The line "F2 caveat: the page's verifier ran; the page did not load in a browser" was true
every round for many rounds. A caveat that is always true is a claim nobody checks. This
record is the check: a real browser opened verify.html, pressed the two buttons, and the
verdict was read out of the page's own #out element.

Two failure modes are pinned here:
  * the record drifting from the page it describes (a page whose bytes changed invalidates
    the reading, so the caveat comes back instead of a stale pass);
  * the caveat being deleted outright, which would replace one unmeasured claim with another.
"""

import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import five_minute_check  # noqa: E402

RECORD = os.path.join(ROOT, "docs", "verify-page-browser.json")
PAGE = os.path.join(ROOT, "verify.html")


def load_record():
    if not os.path.exists(RECORD):
        pytest.skip("docs/verify-page-browser.json is not shipped in this tree; "
                    "the browser reading lives in the repository, and a package cannot open one")
    with open(RECORD, encoding="utf-8") as fh:
        return json.load(fh)


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def test_the_record_describes_the_page_that_is_committed():
    record = load_record()
    assert record["page"] == "verify.html"
    assert record["page_sha256"] == sha256(PAGE), (
        "the browser record was taken on different page bytes; rerun "
        "python tools/verify_page_browser.py --write")


def test_the_record_names_a_browser_and_a_verdict_it_read_out_of_the_page():
    record = load_record()
    assert record["browser_version"].startswith("Chromium") or record["browser_version"].startswith("Google")
    assert "button" in record["transport"], "the transport has to say the buttons were pressed"
    assert record["verdict"] in ("PASS", "FAIL", "INCONCLUSIVE"), record["verdict"]
    assert record["checks_run"] >= 10, record["checks_run"]
    assert len(record["output_sha256"]) == 64


def test_the_caveat_is_replaced_only_by_a_matching_record():
    load_record()  # skips when the record is not in this tree, rather than asserting on absence
    assert five_minute_check.f2_browser_note().startswith("F2 measured:")


def test_a_stale_record_brings_the_caveat_back(tmp_path):
    stale = tmp_path / "record.json"
    stale.write_text(json.dumps({"page_sha256": "0" * 64, "browser_version": "x",
                                 "transport": "file://", "verdict": "PASS", "checks_run": 10}),
                     encoding="utf-8")
    note = five_minute_check.f2_browser_note(record_path=str(stale), page_path=PAGE)
    assert note.startswith("F2 caveat:"), note
    assert "stale" in note, note


def test_the_caveat_survives_a_missing_record(tmp_path):
    note = five_minute_check.f2_browser_note(record_path=str(tmp_path / "absent.json"),
                                             page_path=PAGE)
    assert note.startswith("F2 caveat:"), note


def test_the_printer_prints_the_note_not_a_hardcoded_caveat():
    with open(os.path.join(ROOT, "tools", "five_minute_check.py"), encoding="utf-8") as fh:
        source = fh.read()
    assert "print(f2_browser_note())" in source
    assert 'print("F2 caveat' not in source
