"""The published page has to say that an anchor belongs to one receipt.

Measured twice: #835 merged a `BitcoinBlockHeaderAttestation(979410)` for receipt
`32f74302`; the #837 reseal replaced that receipt with `4c8ca790`, and the block
went with it. Anyone reading the page afterwards saw only `pending_calendar` and
had to guess whether something had broken.

The mechanism is not a defect, so it belongs on the page, and the page is
generated - so the sentence lives in the generator and these cases keep both the
sentence and its wiring in place.
"""

import importlib.util
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_tool():
    spec = importlib.util.spec_from_file_location(
        "outsider_rerun_note", os.path.join(HERE, "tools", "outsider_rerun.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_note_says_what_it_has_to_say():
    text = load_tool().anchor_scope_note()
    assert "锚只属于一枚回执" in text
    assert "sha256" in text
    assert "pending_calendar" in text
    # The consequence, not just the fact: a reseal retires one anchor.
    assert "重封一次，退一枚" in text


def test_the_generator_puts_the_note_on_the_page():
    source = open(os.path.join(HERE, "tools", "outsider_rerun.py"), encoding="utf-8").read()
    assert "page += [\"\", anchor_scope_note()]" in source


def test_the_committed_page_carries_the_note():
    page = open(os.path.join(HERE, "docs", "OUTSIDER-RERUN.md"), encoding="utf-8").read()
    assert "锚只属于一枚回执" in page
    assert "重封一次，退一枚" in page
