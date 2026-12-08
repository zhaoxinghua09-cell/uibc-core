"""The measurement page must not outlive the set of pins it describes.

`docs/PIN-REPRO.md` reports a verdict per pinned archive - 2026-12-08, zero of ten. A page
like that decays quietly: someone pins 0.5.10 and the table keeps saying "ten". These
checks hold coverage (a row for every pin file), the date, and the two commands a reader
needs to redo the measurement. They do not re-run the rebuild - that belongs to
`make pin-recompute`, which takes minutes and needs the whole history.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "PIN-REPRO.md")
PINS = os.path.join(ROOT, "anchors", "pins")


def _text():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def _flat():
    return " ".join(_text().split())


def pinned_versions():
    out = []
    for name in os.listdir(PINS):
        m = re.match(r"uibc-conformance-(\d+\.\d+\.\d+)\.sha256$", name)
        if m:
            out.append(m.group(1))
    return sorted(out)


def test_every_pinned_archive_has_a_row():
    body = _text()
    rows = re.findall(r"^\| (\d+\.\d+\.\d+) \|", body, re.M)
    missing = [v for v in pinned_versions() if v not in rows]
    assert not missing, "pinned archive(s) with no row on the page: %s" % missing


def test_the_page_dates_the_measurement():
    assert "2026-12-08" in _text()


def test_the_page_gives_the_commands_that_redo_it():
    flat = _flat()
    assert "tools/pin_recompute.py 0.5.9" in flat
    assert "tools/pin_recompute.py --all" in flat


def test_the_page_says_what_a_pin_is_not():
    flat = _flat()
    assert "the file did not change" in flat
    assert "you can make this file" in flat, "the distinction the page exists for is gone"


def test_the_page_does_not_pretend_to_judge_correctness():
    flat = _flat()
    assert "verify_corpus" in flat, "the page must point at the tool that judges contents"
