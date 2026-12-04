"""The contract in docs/THIRD-RUNNER-SPEC.md, checked against stand-ins."""

from __future__ import annotations

import pathlib
import shutil
import sys
import tempfile

import pytest

from uibc_core.foreign_runner import Contract, Vector, check, expected

VECTORS = [Vector("sum-ok", 2, 3, 5), Vector("sum-off-by-one", 2, 3, 6),
           Vector("sum-negative", -4, 1, -3), Vector("sum-unknown", 7, 7, None)]

GOOD = """\
import json, sys
req = json.load(open(sys.argv[1]))
a, b, e = req["a"], req["b"], req["expect"]
if e is None:
    out = {"verdict": "unknown", "reasons": ["sum-unknown"]}
elif a + b == e:
    out = {"verdict": "pass", "reasons": []}
else:
    out = {"verdict": "fail", "reasons": ["sum-mismatch"]}
print(json.dumps(out))
"""

FLIPS = GOOD.replace('else:\n    out = {"verdict": "fail"', 'else:\n    out = {"verdict": "pass"')

CRASHES = "import sys\nsys.exit(3)\n"

CHATTY = GOOD + 'print("trailing note")\n'

RANDOM = GOOD.replace('print(json.dumps(out))',
                      'import os\nout["nonce"] = os.urandom(2).hex()\nprint(json.dumps(out))')

WRONG_VERDICT = GOOD.replace('"verdict": "pass"', '"verdict": "ok"')


def _runner(source: str) -> Contract:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="standin-"))
    script = tmp / "runner.py"
    script.write_text(source, encoding="utf-8")
    return Contract((sys.executable, str(script), "{request}"))


def test_the_rule_is_derived_here_not_read_from_the_vector():
    assert expected(Vector("a", 1, 1, 2)) == ("pass", ())
    assert expected(Vector("b", 1, 1, 3)) == ("fail", ("sum-mismatch",))
    assert expected(Vector("c", 1, 1, None)) == ("unknown", ("sum-unknown",))


def test_a_conforming_stand_in_is_readiness_not_a_note():
    verdict, checks = check(_runner(GOOD), VECTORS)
    assert verdict == "ready", [c.reason for c in checks if c.verdict != "pass"]


def test_a_runner_that_flips_one_verdict_is_refused():
    verdict, checks = check(_runner(FLIPS), VECTORS)
    assert verdict == "blocked"
    bad = [c for c in checks if c.verdict == "fail"]
    assert bad, "a flipped verdict must produce a failure"
    assert all(c.name.startswith(("verdict:", "reasons:")) for c in bad)


def test_an_unknown_that_is_answered_as_fail_is_refused():
    """Three values are the point: collapsing unknown into fail is a defect."""
    verdict, checks = check(_runner(GOOD.replace('"verdict": "unknown", "reasons": ["sum-unknown"]',
                                               '"verdict": "fail", "reasons": ["sum-mismatch"]')), VECTORS)
    assert verdict == "blocked"
    assert any(c.name == "verdict:sum-unknown" and c.verdict == "fail" for c in checks)


def test_a_crashing_runner_is_unknown_not_a_pass():
    verdict, checks = check(_runner(CRASHES), VECTORS)
    assert verdict == "blocked"
    assert all(c.verdict == "unknown" for c in checks if c.name.startswith("exec:"))


def test_extra_output_is_refused():
    verdict, checks = check(_runner(CHATTY), VECTORS)
    assert verdict == "blocked"
    assert any(c.verdict == "unknown" and "one JSON line" in c.reason for c in checks)


def test_a_nondeterministic_runner_is_refused():
    verdict, checks = check(_runner(RANDOM), VECTORS)
    assert verdict == "blocked"
    assert any(c.name.startswith("deterministic:") and c.verdict == "fail" for c in checks)


def test_a_verdict_outside_the_three_values_is_refused():
    verdict, checks = check(_runner(WRONG_VERDICT), VECTORS)
    assert verdict == "blocked"
    assert any("is not one of" in c.reason for c in checks)


def test_a_command_that_does_not_exist_is_unknown():
    verdict, checks = check(Contract(("definitely-not-a-runner-xyz", "{request}")), VECTORS[:1])
    assert verdict == "blocked"
    assert any("cannot launch" in c.reason for c in checks)


def test_no_vectors_is_unknown_not_a_vacuous_pass():
    verdict, _ = check(_runner(GOOD), [])
    assert verdict == "blocked"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed here")
def test_a_second_language_stand_in_passes_the_same_contract():
    """The spec's whole point: a runner in another language, same answers."""
    node_src = """\
const fs = require('fs');
const req = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
let out;
if (req.expect === null) out = {verdict: 'unknown', reasons: ['sum-unknown']};
else if (req.a + req.b === req.expect) out = {verdict: 'pass', reasons: []};
else out = {verdict: 'fail', reasons: ['sum-mismatch']};
console.log(JSON.stringify(out));
"""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="standin-node-"))
    script = tmp / "runner.js"
    script.write_text(node_src, encoding="utf-8")
    verdict, checks = check(Contract((shutil.which("node"), str(script), "{request}")), VECTORS)
    assert verdict == "ready", [c.reason for c in checks if c.verdict != "pass"]
