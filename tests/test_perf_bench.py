"""The performance gate has to refuse more often than it accepts.

No test here needs the 10,000-case scale: the rules are pure functions of two
JSON documents, so they can be exercised on synthetic ones and still be the same
rules the tool runs.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import perf_bench as pb  # noqa: E402

ENV = {"python": "3.13.0", "platform": "test", "machine": "x86_64",
       "processor": "test-cpu", "cpus": 8, "implementation": "CPython"}


def _scale(p95=10.0, tp=100.0):
    return {"median": {"wall_s": 1.0, "p50_ms": p95 / 2, "p95_ms": p95,
                       "p99_ms": p95 * 1.2, "throughput_per_s": tp,
                       "peak_kib": 100.0},
            "runs": [], "spread_p95": 0.05}


def _doc(p95=10.0, tp=100.0, env=ENV, identical=True, mismatches=0):
    return {"measured_at": "2026-12-09", "env": dict(env), "repeats": 3,
            "scale": {"100": _scale(p95, tp)},
            "consistency": {"cases": 100, "passes": 3, "identical": identical,
                            "verdicts": {}},
            "concurrency": {"threads": 8, "n": 200, "wall_s": 1.0,
                            "throughput_per_s": tp, "mismatches": mismatches,
                            "mismatch_examples": [], "identical": not mismatches},
            "report": {"tool": "tools/failure_register.py", "wall_s": 0.5, "rc": 0},
            "storage": {"case_dir_bytes": 1, "case_dir_bytes_after_20_verifications": 1,
                        "bytes_written": 0},
            "not_measured": ["ORB", "AITB", "LGD-Eval", "UIBC-Bench"]}


def test_percentile_picks_the_right_element():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert pb.percentile(values, 50) == 5
    assert pb.percentile(values, 100) == 10
    assert pb.percentile([], 95) is None


def test_an_unchanged_run_passes():
    problems, _ = pb.compare(_doc(), _doc())
    assert problems == []


def test_a_slow_p95_is_caught():
    problems, _ = pb.compare(_doc(), _doc(p95=10.0 * pb.LATENCY_TOLERANCE + 0.1))
    assert any("p95" in p for p in problems)


def test_a_collapsed_throughput_is_caught():
    problems, _ = pb.compare(_doc(), _doc(tp=100.0 * pb.THROUGHPUT_FLOOR - 1))
    assert any("throughput" in p or "/s vs baseline" in p for p in problems)


def test_a_different_machine_is_not_compared_at_all():
    other = dict(ENV)
    other["processor"] = "another-cpu"
    problems, notes = pb.compare(_doc(), _doc(env=other))
    assert len(problems) == 1
    assert "may not be compared" in problems[0]


def test_verdicts_that_drift_between_passes_are_caught():
    problems, _ = pb.compare(_doc(), _doc(identical=False))
    assert any("different verdicts" in p for p in problems)


def test_threads_changing_a_verdict_is_caught():
    problems, _ = pb.compare(_doc(), _doc(mismatches=2))
    assert any("threads changed" in p for p in problems)


def test_a_scale_missing_from_the_new_run_is_caught():
    baseline = _doc()
    baseline["scale"]["1000"] = _scale()
    problems, _ = pb.compare(baseline, _doc())
    assert any("scale 1000 missing" in p for p in problems)


def test_the_page_says_what_was_not_measured():
    page = pb.render(_doc())
    for tool in ("ORB", "AITB", "LGD-Eval", "UIBC-Bench"):
        assert tool in page
    assert "换机器就不能比" in page
    assert "空着也不写 0" in page


def test_the_page_never_claims_leadership():
    page = pb.render(_doc())
    for word in ("领先", "最强", "全面超越", "faster than"):
        assert word not in page


def test_the_committed_page_is_the_render_of_the_committed_baseline():
    if not os.path.isfile(pb.BASELINE) or not os.path.isfile(pb.PAGE):
        import pytest
        pytest.skip("no baseline yet - --write has not run in this tree")
    with open(pb.BASELINE, encoding="utf-8") as fh:
        doc = json.load(fh)
    with open(pb.PAGE, encoding="utf-8") as fh:
        page = fh.read()
    assert page == pb.render(doc)


def test_a_smoke_run_produces_every_number_the_page_needs():
    doc = pb.measure(quick=True)
    for key in ("p50_ms", "p95_ms", "p99_ms", "throughput_per_s", "peak_kib"):
        assert doc["scale"]["100"]["median"][key] is not None
    assert doc["consistency"]["identical"] is True
    assert doc["concurrency"]["mismatches"] == 0
    assert doc["storage"]["bytes_written"] == 0