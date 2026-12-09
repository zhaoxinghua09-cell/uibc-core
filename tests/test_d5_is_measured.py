"""D5 has to be a measurement, not a literal.

The table used to print D5 = 0 for all 41 competitors because `score_one` returned
a hard-coded 0 -- no search had been run. The document then read "0 of 41" as if
it were a finding. These four contracts keep that from coming back:

1. the `falsification` counter alone moves D5, and it still obeys the assertion
   floor every other dimension obeys;
2. an empty counter leaves D5 at 0 by the same rule, not by a constant;
3. the number the document prints is the number in the snapshot -- if the search
   finds nothing, the page says so, but it cannot inherit a stale constant;
4. the document no longer describes an unrun search as a measurement.
"""

import importlib.util
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        "competitor_gate_parity", os.path.join(ROOT, "tools", "competitor_gate_parity.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def parity():
    return _load()


def _raw(parity, **test_hits):
    base = {k: 0 for k in ("fuzz", "mutation_testing", "property_based", "bit_level",
                           "address_derive", "exit_code_gate", "reject_assertion",
                           "falsification")}
    base.update(test_hits)
    return {"test_hits": base,
            "nontest_hits": {k: 0 for k in base},
            "assertion_lines": parity.ASSERT_FLOOR + 50}


def test_a_falsification_hit_scores_d5_and_nothing_else(parity):
    dims = parity.score_one(_raw(parity, falsification=1))
    assert dims["D5"] == 1, "D5 must read the falsification counter"
    assert sum(dims.values()) == 1, "one counter must not light up the other four"


def test_no_falsification_hit_leaves_d5_at_zero_by_the_rule(parity):
    dims = parity.score_one(_raw(parity, falsification=0, reject_assertion=500))
    assert dims["D5"] == 0
    assert dims["D1"] == 1, "the rest of the row still scores from its own counters"


def test_the_floor_applies_to_d5_too(parity):
    raw = _raw(parity, falsification=40)
    raw["assertion_lines"] = parity.ASSERT_FLOOR - 1
    assert parity.score_one(raw)["D5"] == 0, (
        "a keyword-stuffed tree must not earn D5 by the same floor every other "
        "dimension is held to")


def test_the_document_prints_the_counted_number(parity):
    snap = json.load(open(parity.SNAPSHOT, encoding="utf-8"))
    repos = [r for r in snap["repos"] if "error" not in r]
    raw = sum(1 for r in repos if (r.get("test_hits") or {}).get("falsification", 0) >= 1)
    scored = sum(1 for r in repos if r["dims"].get("D5"))
    doc = open(parity.DOC, encoding="utf-8").read()
    assert "有 %d 家的测试文本出现反证控制" % raw in doc, (
        "the page must print the raw count it measured (%d of %d), not a constant"
        % (raw, len(repos)))
    assert "其中 %d 家同时满足" % scored in doc, (
        "the page must also print how many cleared the assertion floor (%d)" % scored)
    assert raw >= scored, "the scored count cannot exceed the raw text count"


def test_the_document_does_not_call_an_unrun_search_a_measurement(parity):
    doc = open(parity.DOC, encoding="utf-8").read()
    assert not re.search(r"D5 对 \d+ 家一律记 0", doc), (
        "a constant written into the scorer is not a search; the page must not "
        "present it as one")
    assert "写死的 0" in doc, "the page should say plainly that D5 used to be a constant"
